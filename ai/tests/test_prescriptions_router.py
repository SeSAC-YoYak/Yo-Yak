"""REG-09 POST /ai/v1/prescriptions/recognize. 사진 수신 → 추출 → DB 대조 → 응답을 이어서 확인한다.

실제 OpenAI는 부르지 않는다 (MockTransport). DB 대조는 가짜로 바꾸고, 판정 규칙은
test_drug_matching_service.py에서 확인한다. 약 이름·사람 이름은 가상이고 사진은 합성이다.
"""

import base64
import io
import json
import logging
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.routers.prescriptions import get_drug_matcher
from app.schemas.prescription import (
    DrugCandidate,
    ExtractedMedication,
    ExtractedPrescription,
    NameStatus,
)
from app.services.drug_matching_service import NO_NAME, DrugMatch
from app.services.prescription_response import (
    ALLOWED_OFFSET_MINUTES,
    to_recognition_data,
    to_timings,
)
from tests import test_recognition_service as recognition_tests
from tests.conftest import TEST_INTERNAL_KEY, make_settings
from tests.image_fixtures import (
    SECRET_MARKERS,
    jpeg_with_metadata,
    photo_like_image,
    two_color_image,
)
from tests.test_recognition_service import NAMED, _medication, _timing

# 추출 테스트의 가짜 OpenAI fixture를 함께 쓴다
mock_reply = recognition_tests.mock_reply

URL = "/ai/v1/prescriptions/recognize"
HEADERS = {"X-Internal-Api-Key": TEST_INTERNAL_KEY}


def _jpeg() -> bytes:
    buffer = io.BytesIO()
    two_color_image().save(buffer, format="JPEG")
    return buffer.getvalue()


EXAMPLE_MATCH = DrugMatch(
    NameStatus.MATCHED,
    "200000001",
    "예시정5밀리그램(예시염)",
    (
        DrugCandidate(
            item_seq="200000001", item_name="예시정5밀리그램(예시염)", similarity=1.0
        ),
    ),
)


class FakeMatcher:
    """이름이 있는 약은 EXAMPLE_MATCH, 없는 약은 NO_NAME으로 판정하고 받은 약을 남긴다."""

    def __init__(self) -> None:
        self.received: list[ExtractedMedication] = []

    def match_all(self, medications: list[ExtractedMedication]) -> list[DrugMatch]:
        self.received.extend(medications)
        return [EXAMPLE_MATCH if m.recognized_name else NO_NAME for m in medications]


@pytest.fixture
def matcher() -> FakeMatcher:
    return FakeMatcher()


def _app(matcher: FakeMatcher | None):
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_INTERNAL_KEY
    )
    if matcher is not None:
        app.dependency_overrides[get_drug_matcher] = lambda: matcher
    return app


@pytest.fixture
def client(matcher: FakeMatcher) -> Iterator[TestClient]:
    with TestClient(_app(matcher)) as test_client:
        yield test_client


def _post(client: TestClient, image: bytes | None = None, **kwargs):
    files = {"image": ("envelope.jpg", image or _jpeg(), "image/jpeg")}
    return client.post(URL, files=files, headers=HEADERS, **kwargs)


# ---------- 정상 ----------


def test_photo_is_read_and_returned_in_spec_shape(client, mock_reply) -> None:
    requests = mock_reply(
        _medication(
            recognized_name="예시정5mg",
            dose_amount=0.5,
            dose_unit="정",
            daily_frequency=1,
            total_days=30,
            timings=[_timing("BREAKFAST", "AFTER_MEAL", 30)],
            usage_text="아침 식후 30분",
        ),
        _medication(dose_amount=1.0),  # 이름을 못 읽은 약도 남는다
        dispensed_date="2026-12-10",
    )

    response = _post(client)

    assert response.status_code == 200
    matched = {
        "nameStatus": "MATCHED",
        "itemSeq": "200000001",
        "itemName": "예시정5밀리그램(예시염)",
        "candidates": [
            {
                "itemSeq": "200000001",
                "itemName": "예시정5밀리그램(예시염)",
                "similarity": 1.0,
            }
        ],
    }
    not_matched = {
        "nameStatus": "NOT_FOUND",
        "itemSeq": None,
        "itemName": None,
        "candidates": [],
    }
    assert response.json() == {
        "success": True,
        "message": "약 정보를 읽었어요.",
        "data": {
            "dispensedDate": "2026-12-10",
            "medications": [
                {
                    "tempId": "temp-1",
                    "recognizedName": "예시정5mg",
                    **matched,
                    "doseAmount": 0.5,
                    "doseUnit": "정",
                    "dailyFrequency": 1,
                    "totalDays": 30,
                    "timings": [
                        {
                            "timingType": "AFTER_MEAL",
                            "slotType": "BREAKFAST",
                            "offsetMinutes": 30,
                        }
                    ],
                },
                {
                    "tempId": "temp-2",
                    "recognizedName": None,
                    **not_matched,
                    "doseAmount": 1.0,
                    "doseUnit": None,
                    "dailyFrequency": None,
                    "totalDays": None,
                    "timings": [],
                },
            ],
        },
    }
    assert len(requests) == 1


def test_only_cleaned_photo_is_sent_to_openai(client, mock_reply) -> None:
    requests = mock_reply(NAMED)

    assert _post(client, jpeg_with_metadata(two_color_image())).status_code == 200

    body = json.loads(requests[0].content)
    image_url = next(
        part["image_url"]
        for item in body["input"]
        for part in item["content"]
        if part["type"] == "input_image"
    )
    sent = base64.b64decode(image_url.split(",", 1)[1])
    assert sent.startswith(b"\xff\xd8\xff")
    assert not [marker for marker in SECRET_MARKERS if marker in sent]


def test_large_photo_is_not_written_to_disk(client, mock_reply, monkeypatch) -> None:
    mock_reply(NAMED)
    buffer = io.BytesIO()
    photo_like_image((1600, 1200)).save(buffer, format="PNG")
    assert buffer.tell() > 1024 * 1024  # UploadFile이라면 임시 파일로 넘어가는 크기

    def fail(*args, **kwargs):
        raise AssertionError("임시 파일을 만들면 안 된다")

    for name in ("TemporaryFile", "NamedTemporaryFile", "mkstemp"):
        monkeypatch.setattr(tempfile, name, fail)
    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", fail)

    files = {"image": ("envelope.png", buffer.getvalue(), "image/png")}
    assert client.post(URL, files=files, headers=HEADERS).status_code == 200


# ---------- 의약품 DB 대조 ----------


def test_matcher_gets_extracted_medications_in_order(
    client, mock_reply, matcher, caplog
) -> None:
    mock_reply(
        _medication(recognized_name="예시정5mg", strength="5mg"),
        _medication(recognized_name="가상캡슐"),
    )
    with caplog.at_level(logging.INFO, logger="app"):
        _post(client)
    assert [m.recognized_name for m in matcher.received] == ["예시정5mg", "가상캡슐"]
    assert matcher.received[0].strength == "5mg"
    assert "예시정" not in caplog.text and "가상캡슐" not in caplog.text


def test_without_db_fails_before_calling_openai(mock_reply) -> None:
    # conftest가 DATABASE_URL을 비워 둔다. 대조할 수 없으면 사진을 읽기 전에 끝낸다
    requests = mock_reply(NAMED)
    with TestClient(_app(None)) as client:
        response = _post(client)
    assert response.status_code == 503
    assert response.json()["errorCode"] == "AI_UNAVAILABLE"
    assert requests == []


def test_openapi_explains_statuses(client) -> None:
    operation = client.get("/openapi.json").json()["paths"][URL]["post"]
    assert "하나로 정하지 못했다" in operation["description"]
    assert "multipart/form-data" in operation["requestBody"]["content"]


# ---------- 복용 시점: 저장할 수 있는 값만 담는다 ----------

MORNING = _timing("BREAKFAST", "AFTER_MEAL", 30)
BEDTIME_ZERO = ("BEDTIME", "BEDTIME", 0)


@pytest.mark.parametrize(
    ("timings", "expected"),
    [
        # 취침 전은 간격이 없어도 담는다
        ([_timing("BEDTIME", "BEDTIME", None)], [BEDTIME_ZERO]),
        ([_timing("BEDTIME", "BEDTIME", 30)], [("BEDTIME", "BEDTIME", 30)]),
        (
            [MORNING, _timing("BEDTIME", "BEDTIME", None)],
            [("AFTER_MEAL", "BREAKFAST", 30), BEDTIME_ZERO],
        ),
        # 직후·직전은 0분이다
        (
            [
                _timing("BREAKFAST", "AFTER_MEAL", 0),
                _timing("DINNER", "BEFORE_MEAL", 60),
            ],
            [("AFTER_MEAL", "BREAKFAST", 0), ("BEFORE_MEAL", "DINNER", 60)],
        ),
        ([], []),  # 식간·필요시는 usage_text에만 있다
        # 아래는 담을 수 없어 비운다
        ([_timing(None, "AFTER_MEAL", 30)], None),  # 식후 30분
        ([_timing("BREAKFAST", "AFTER_MEAL", None)], None),  # 아침 식후
        ([_timing("BREAKFAST", None, None)], None),  # 아침
        ([_timing("BREAKFAST", "AFTER_MEAL", 10)], None),  # DB는 0·30·60분만 받는다
        ([_timing("BEDTIME", "AFTER_MEAL", 30)], None),  # 취침 시간대 + 식후
        ([_timing("BREAKFAST", "BEDTIME", None)], None),
        # 한 약에 같은 시간대는 한 번만 저장된다
        ([MORNING, _timing("BREAKFAST", "BEFORE_MEAL", 30)], None),
        # 일부만 보내면 아침에만 먹는 약으로 보인다
        ([MORNING, _timing("DINNER", "AFTER_MEAL", 10)], None),
    ],
)
def test_only_storable_timings_are_sent(
    timings: list[dict[str, object]], expected: list[tuple[str, str, int]] | None
) -> None:
    extracted = ExtractedPrescription.model_validate(
        {
            "dispensed_date": None,
            "medications": [
                _medication(
                    recognized_name="예시정", timings=timings, usage_text="원문"
                )
            ],
        }
    )
    before = extracted.model_copy(deep=True)

    data = to_recognition_data(extracted, [NO_NAME])

    sent = [
        (item.timing_type.value, item.slot_type.value, item.offset_minutes)
        for item in data.medications[0].timings
    ]
    assert sent == (expected or [])
    assert (to_timings(extracted.medications[0]) is None) is (expected is None)
    # 적힌 복용 시점과 원문은 내부 추출 결과에 그대로 있다
    assert extracted == before


def test_allowed_offsets_match_the_schema() -> None:
    schema = (Path(__file__).parents[2] / "data/schema/schema.sql").read_text("utf-8")
    assert f"CHECK (offset_minutes IN {ALLOWED_OFFSET_MINUTES})" in schema
    assert "UNIQUE (medication_id, slot_type)" in schema


# ---------- 실패 ----------


def test_internal_key_is_checked_before_reading_photo(client, mock_reply) -> None:
    requests = mock_reply(NAMED)
    response = client.post(URL, files={"image": ("a.jpg", _jpeg(), "image/jpeg")})
    assert response.status_code == 401
    assert response.json()["errorCode"] == "INTERNAL_KEY_INVALID"
    assert requests == []


@pytest.mark.parametrize(
    ("files", "data", "error_code"),
    [
        ({"image": ("a.jpg", b"not-an-image", "image/jpeg")}, None, "INVALID_IMAGE"),
        (
            [
                ("image", ("a.jpg", _jpeg(), "image/jpeg")),
                ("image", ("b.jpg", _jpeg(), "image/jpeg")),
            ],
            None,
            "INVALID_IMAGE",
        ),
        (
            {"image": ("a.jpg", b"\xff\xd8\xff" + b"0" * 10_485_760, "image/jpeg")},
            None,
            "INVALID_IMAGE",
        ),
        ({"photo": ("a.jpg", _jpeg(), "image/jpeg")}, None, "INVALID_INPUT"),
        # targetUserId는 메인 서버만 쓴다 (REG-01). AI 서버로 넘기지 않는다
        (
            {"image": ("a.jpg", _jpeg(), "image/jpeg")},
            {"targetUserId": "3"},
            "INVALID_INPUT",
        ),
    ],
)
def test_bad_upload_never_reaches_openai(
    client,
    mock_reply,
    files,
    data,
    error_code: str,
) -> None:
    requests = mock_reply(NAMED)
    response = client.post(URL, files=files, data=data, headers=HEADERS)
    assert response.status_code == 400
    assert response.json()["errorCode"] == error_code
    assert requests == []


def test_no_readable_name_is_recognition_failed(client, mock_reply) -> None:
    mock_reply(_medication(dose_amount=1.0))
    response = _post(client)
    assert response.status_code == 400
    assert response.json()["errorCode"] == "RECOGNITION_FAILED"


def test_openai_failure_is_503(client, mock_reply) -> None:
    mock_reply(error_status=500)
    response = _post(client)
    assert response.status_code == 503
    assert response.json()["errorCode"] == "AI_UNAVAILABLE"
