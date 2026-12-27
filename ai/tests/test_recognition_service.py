"""약봉투 정보 추출(REG-09). 실제 OpenAI를 부르지 않고 MockTransport가 대신 응답한다.

약 이름·사람 이름은 모두 가상이고, 사진도 실제 사진이 아니다.
실제 약봉투를 얼마나 잘 읽는지는 이 테스트로 확인할 수 없다.
"""

import base64
import json
import logging
from collections.abc import Callable

import httpx
import pytest

from app.clients import openai_client
from app.core.exceptions import AppException, DependencyUnavailableError, ErrorCode
from app.schemas.prescription import (
    ExtractedPrescription,
    PrescriptionRecognitionData,
)
from app.services import recognition_service
from app.services.recognition_service import extract_prescription
from tests.conftest import make_settings

FAKE_IMAGE = b"fake-image-bytes"
EMPTY_MEDICATION: dict[str, object] = {
    "recognized_name": None,
    "strength": None,
    "dose_amount": None,
    "dose_unit": None,
    "daily_frequency": None,
    "total_days": None,
    "timings": [],
    "usage_text": None,
}


def _medication(**values: object) -> dict[str, object]:
    return EMPTY_MEDICATION | values


def _timing(
    slot: str | None, timing: str | None, offset: int | None
) -> dict[str, object]:
    return {"slot_type": slot, "timing_type": timing, "offset_minutes": offset}


NAMED = _medication(recognized_name="예시정5mg")


@pytest.fixture
def mock_reply(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[httpx.Request]]:
    """OpenAI가 돌려줄 추출 결과를 정하고, 보낸 요청 목록을 돌려준다."""

    def apply(
        *medications: dict[str, object],
        dispensed_date: str | None = None,
        error_status: int | None = None,
    ) -> list[httpx.Request]:
        body = {"dispensed_date": dispensed_date, "medications": list(medications)}
        content = {
            "type": "output_text",
            "text": json.dumps(body, ensure_ascii=False),
            "annotations": [],
        }
        requests: list[httpx.Request] = []

        def handle(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            if error_status is not None:
                return httpx.Response(error_status, json={"error": {"message": "x"}})
            message = {
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [content],
            }
            return httpx.Response(
                200,
                json={"id": "resp_test", "status": "completed", "output": [message]},
            )

        settings = make_settings(
            openai_api_key="sk-test-fake-key", openai_model="test-model"
        )
        monkeypatch.setattr(openai_client, "get_settings", lambda: settings)
        client = openai_client.get_openai_client().with_options(
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle))
        )
        monkeypatch.setattr(openai_client, "get_openai_client", lambda: client)
        return requests

    return apply


async def _extract() -> ExtractedPrescription:
    return await extract_prescription(FAKE_IMAGE, "image/jpeg")


# ---------- 요청 ----------


@pytest.mark.asyncio
async def test_sends_image_prompt_and_strict_schema(mock_reply) -> None:
    requests = mock_reply(NAMED)

    await _extract()

    assert len(requests) == 1
    body = json.loads(requests[0].content)
    assert body["store"] is False
    assert body["instructions"] == recognition_service._load_prompt()
    [image] = body["input"][0]["content"]
    encoded = base64.b64encode(FAKE_IMAGE).decode()
    assert image["image_url"] == f"data:image/jpeg;base64,{encoded}"

    output_format = body["text"]["format"]
    assert output_format["strict"] is True
    definitions = output_format["schema"]["$defs"]
    for definition in (
        output_format["schema"],
        definitions["ExtractedMedication"],
        definitions["ExtractedTiming"],
    ):
        # strict 모드 조건: 모든 칸이 필수이고 정하지 않은 칸은 받지 않는다
        assert set(definition["required"]) == set(definition["properties"])
        assert definition["additionalProperties"] is False


@pytest.mark.asyncio
async def test_uses_temporary_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    received: dict[str, object] = {}

    async def fake_parse(**arguments: object) -> ExtractedPrescription:
        received.update(arguments)
        return ExtractedPrescription.model_validate(
            {"dispensed_date": None, "medications": [NAMED]}
        )

    monkeypatch.setattr(recognition_service, "parse_structured", fake_parse)

    await _extract()

    assert received["timeout"] == 20.0


def test_extraction_schema_has_no_personal_info_fields() -> None:
    schema = ExtractedPrescription.model_json_schema()
    fields = {
        name
        for definition in (schema, *schema["$defs"].values())
        for name in definition.get("properties", {})
    }

    assert fields == {
        "dispensed_date",
        "medications",
        "timings",
        *EMPTY_MEDICATION,
        *_timing(None, None, None),
    }


# ---------- 적힌 정보만 유지 ----------


@pytest.mark.asyncio
async def test_returns_written_values_per_medication(mock_reply) -> None:
    first = _medication(
        recognized_name="예시정5mg",
        dose_amount=1,
        dose_unit="정",
        daily_frequency=2,
        total_days=7,
        timings=[
            _timing("BREAKFAST", "AFTER_MEAL", 30),
            _timing("DINNER", "AFTER_MEAL", 30),
        ],
        usage_text="1일 2회 아침·저녁 식후 30분",
    )
    second = _medication(
        recognized_name="가상캡슐",
        strength="10mg",
        dose_amount=0.5,
        dose_unit="포",
        timings=[_timing("BEDTIME", "BEDTIME", None)],
        usage_text="취침 전",
    )
    mock_reply(first, second, dispensed_date="2026-12-10")

    result = await _extract()

    assert result.model_dump(mode="json") == {
        "dispensed_date": "2026-12-10",
        "medications": [first, second],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("frequency", "timings", "usage_text"),
    [
        (3, [_timing(None, "AFTER_MEAL", 30)], "1일 3회 식후 30분"),
        (1, [_timing("BREAKFAST", "AFTER_MEAL", None)], "아침 식후"),
        (
            2,
            [_timing("BREAKFAST", None, None), _timing("DINNER", None, None)],
            "아침, 저녁",
        ),
        (2, [], "1일 2회"),
        (3, [], "식간"),
        (None, [], "통증이 있을 때 필요시 복용"),
    ],
)
async def test_does_not_fill_what_is_not_written(
    mock_reply, frequency: int | None, timings: list, usage_text: str
) -> None:
    mock_reply(
        NAMED
        | {"daily_frequency": frequency, "timings": timings, "usage_text": usage_text}
    )

    [medication] = (await _extract()).medications

    assert medication.daily_frequency == frequency
    assert [t.model_dump(mode="json") for t in medication.timings] == timings
    assert medication.usage_text == usage_text


# ---------- 일부·전체 실패 ----------


@pytest.mark.asyncio
async def test_unnamed_medication_keeps_other_values(mock_reply) -> None:
    unnamed = _medication(dose_amount=1, dose_unit="정", total_days=3)
    mock_reply(NAMED, unnamed)

    result = await _extract()

    assert [m.model_dump(mode="json") for m in result.medications] == [NAMED, unnamed]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "medications",
    [
        [],
        [EMPTY_MEDICATION],
        [_medication(recognized_name="  ", total_days=3)],
        [_medication(recognized_name="홍길동님", total_days=3)],
    ],
)
async def test_no_readable_name_is_recognition_failed(
    mock_reply, medications: list[dict[str, object]]
) -> None:
    mock_reply(*medications)

    with pytest.raises(AppException) as error:
        await _extract()

    assert error.value.error_code is ErrorCode.RECOGNITION_FAILED


def test_recognition_failed_follows_spec() -> None:
    assert ErrorCode.RECOGNITION_FAILED.status_code == 400
    assert (
        ErrorCode.RECOGNITION_FAILED.message
        == "약 이름을 읽지 못했어요. 이름으로 검색해 주세요."
    )


@pytest.mark.asyncio
async def test_drops_only_invalid_values(mock_reply) -> None:
    mock_reply(
        NAMED
        | {
            "dose_amount": 0,
            "dose_unit": " ",
            "daily_frequency": -1,
            "total_days": 7,
            "timings": [
                _timing("LUNCH", "AFTER_MEAL", -30),
                _timing(None, None, None),
                _timing("LUNCH", "AFTER_MEAL", None),
            ],
        },
        EMPTY_MEDICATION,
        dispensed_date="2026-13-45",
    )

    result = await _extract()

    assert result.dispensed_date is None
    [medication] = result.medications
    assert medication.model_dump(mode="json") == NAMED | {
        "total_days": 7,
        "timings": [_timing("LUNCH", "AFTER_MEAL", None)],
    }


@pytest.mark.asyncio
async def test_openai_failure_is_unavailable(mock_reply) -> None:
    requests = mock_reply(error_status=500)

    with pytest.raises(DependencyUnavailableError):
        await _extract()

    assert len(requests) == 1


@pytest.mark.asyncio
async def test_timeout_is_unavailable(
    mock_reply, monkeypatch: pytest.MonkeyPatch
) -> None:
    mock_reply(NAMED)
    monkeypatch.setattr(recognition_service, "RECOGNITION_TIMEOUT_SECONDS", 0)

    with pytest.raises(DependencyUnavailableError):
        await _extract()


# ---------- 개인정보 ----------


@pytest.mark.asyncio
async def test_masks_text_and_never_logs_content(mock_reply, caplog) -> None:
    mock_reply(
        NAMED
        | {
            "strength": "5mg 010-1234-5678",
            "dose_unit": "정 홍길동님",
            "usage_text": "홍길동님 식간 복용, 가나다의원 010-1234-5678",
        }
    )

    with caplog.at_level(logging.DEBUG):
        result = await _extract()

    dumped = result.model_dump_json()
    for secret in ("홍길동", "010-1234-5678", "가나다의원"):
        assert secret not in dumped
        assert secret not in caplog.text
    assert "식간 복용" in result.medications[0].usage_text
    assert "예시정5mg" not in caplog.text
    assert "medicationCount=1, unnamedCount=0" in caplog.text


# ---------- 응답 스키마 ----------


def test_response_schema_matches_spec_example() -> None:
    # docs/api/REG-09.md 출력 예시
    example = {
        "dispensedDate": "2026-12-10",
        "medications": [
            {
                "tempId": "temp-1",
                "recognizedName": "아질렉트정",
                "nameStatus": "MATCHED",
                "itemSeq": "201309347",
                "itemName": "아질렉트정",
                "candidates": [],
                "doseAmount": 1,
                "doseUnit": "정",
                "dailyFrequency": 1,
                "totalDays": 30,
                "timings": [],
            }
        ],
    }

    data = PrescriptionRecognitionData.model_validate(example)

    assert data.model_dump(mode="json", by_alias=True) == example
