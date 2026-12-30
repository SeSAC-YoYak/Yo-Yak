"""약 상자 사진 인식(REG-08). 실제 OpenAI를 부르지 않고 MockTransport가 대신 응답한다.

사진은 합성 이미지이고 약 이름·사람 이름은 가상이다 (실제 DB 테스트의 약 이름만 실제 품목).
실제 약 상자를 얼마나 잘 읽는지는 이 테스트로 확인할 수 없다.
"""

import base64
import io
import json
import logging
import os
from collections.abc import Callable, Iterator

import httpx
import psycopg
import pytest
from PIL import Image
from psycopg_pool import ConnectionPool

from app.clients import openai_client
from app.core.exceptions import AppException, DependencyUnavailableError, ErrorCode
from app.images.policy import BOX_IMAGE_POLICY
from app.schemas.box_recognition import BoxRecognitionResult, ExtractedBox
from app.schemas.prescription import DrugCandidate, ExtractedMedication, NameStatus
from app.services import recognition_service
from app.services.drug_matching_service import DrugMatch, DrugMatchingService
from app.services.recognition_service import BoxRecognitionService
from tests.conftest import make_settings
from tests.image_fixtures import SECRET_MARKERS, jpeg_with_metadata

PHOTO = jpeg_with_metadata()
CANDIDATE = DrugCandidate(
    item_seq="100000001", item_name="예시정500밀리그램", similarity=0.93
)
FOUND = DrugMatch(NameStatus.MATCHED, "100000001", "예시정500밀리그램", (CANDIDATE,))


class FakeMatcher:
    """DrugMatchingService 대신. 받은 약과 조회한 품목을 기록한다."""

    def __init__(
        self,
        match: DrugMatch = FOUND,
        etc_otc: str | None = "OTC",
        error: Exception | None = None,
    ) -> None:
        self.match = match
        self.etc_otc = etc_otc
        self.error = error
        self.medications: list[ExtractedMedication] = []
        self.etc_otc_calls: list[str] = []

    def match_all(self, medications: list[ExtractedMedication]) -> list[DrugMatch]:
        if self.error is not None:
            raise self.error
        self.medications.extend(medications)
        return [self.match for _ in medications]

    def etc_otc_of(self, item_seq: str) -> str | None:
        self.etc_otc_calls.append(item_seq)
        return self.etc_otc


@pytest.fixture
def mock_reply(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[httpx.Request]]:
    """OpenAI가 돌려줄 읽기 결과를 정하고, 보낸 요청 목록을 돌려준다."""

    def apply(
        recognized_name: str | None = "예시정500mg",
        strength: str | None = None,
        error_status: int | None = None,
    ) -> list[httpx.Request]:
        body = {"recognized_name": recognized_name, "strength": strength}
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


async def _recognize(
    matcher: FakeMatcher | None = None,
    image: bytes = PHOTO,
    content_type: str | None = "image/jpeg",
) -> BoxRecognitionResult:
    service = BoxRecognitionService(matcher or FakeMatcher())  # type: ignore[arg-type]
    return await service.recognize_box(image, content_type)


def _sent_image(request: httpx.Request) -> bytes:
    [image] = json.loads(request.content)["input"][0]["content"]
    prefix = "data:image/jpeg;base64,"
    assert image["image_url"].startswith(prefix)
    return base64.b64decode(image["image_url"][len(prefix) :])


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (255, 255, 255)).save(buffer, "PNG")
    return buffer.getvalue()


# ---------- 요청 ----------


@pytest.mark.asyncio
async def test_sends_box_prompt_and_strict_schema(mock_reply) -> None:
    requests = mock_reply()

    await _recognize()

    assert len(requests) == 1
    body = json.loads(requests[0].content)
    assert body["store"] is False
    assert body["instructions"] == recognition_service._load_box_prompt()
    output_format = body["text"]["format"]
    assert output_format["strict"] is True
    schema = output_format["schema"]
    # strict 모드 조건: 모든 칸이 필수이고 정하지 않은 칸은 받지 않는다
    assert set(schema["required"]) == set(schema["properties"])
    assert schema["additionalProperties"] is False


def test_box_schema_reads_only_name_and_strength() -> None:
    assert set(ExtractedBox.model_json_schema()["properties"]) == {
        "recognized_name",
        "strength",
    }


@pytest.mark.asyncio
async def test_sends_only_cleaned_image(mock_reply) -> None:
    requests = mock_reply()

    await _recognize()

    sent = _sent_image(requests[0])
    assert sent != PHOTO
    for marker in SECRET_MARKERS:
        assert marker not in sent
    with (
        Image.open(io.BytesIO(sent)) as sent_image,
        Image.open(io.BytesIO(PHOTO)) as original,
    ):
        assert sent_image.size == original.size


@pytest.mark.asyncio
async def test_uses_box_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    received: dict[str, object] = {}

    async def fake_parse(**arguments: object) -> ExtractedBox:
        received.update(arguments)
        return ExtractedBox(recognized_name="예시정", strength=None)

    monkeypatch.setattr(recognition_service, "parse_structured", fake_parse)

    await _recognize()

    assert received["timeout"] == 15.0
    assert received["schema"] is ExtractedBox


# ---------- 사진 검증 (OpenAI를 부르기 전) ----------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("image", "content_type"),
    [
        (b"", "image/jpeg"),
        (b"not an image", "image/jpeg"),
        (PHOTO, "image/png"),  # 신고한 형식과 내용이 다름
        (PHOTO, "image/gif"),
        (b"GIF89a" + b"\x00" * 20, None),
    ],
)
async def test_invalid_image_stops_before_openai(
    mock_reply, image: bytes, content_type: str | None
) -> None:
    requests = mock_reply()

    with pytest.raises(AppException) as error:
        await _recognize(image=image, content_type=content_type)

    assert error.value.error_code is ErrorCode.INVALID_IMAGE
    assert requests == []


@pytest.mark.asyncio
async def test_too_large_image_stops_before_openai(mock_reply) -> None:
    requests = mock_reply()
    too_large = PHOTO + b"\x00" * (BOX_IMAGE_POLICY.max_file_bytes - len(PHOTO) + 1)

    with pytest.raises(AppException) as error:
        await _recognize(image=too_large)

    assert error.value.error_code is ErrorCode.INVALID_IMAGE
    assert requests == []


@pytest.mark.asyncio
async def test_png_is_accepted(mock_reply) -> None:
    requests = mock_reply()

    await _recognize(image=_png_bytes(), content_type="image/png")

    [image] = json.loads(requests[0].content)["input"][0]["content"]
    assert image["image_url"].startswith("data:image/png;base64,")


# ---------- 대조 ----------


@pytest.mark.asyncio
async def test_matched_box_returns_item_and_etc_otc(mock_reply) -> None:
    mock_reply(recognized_name="예시정500mg", strength="500mg")
    matcher = FakeMatcher()

    result = await _recognize(matcher)

    [medication] = matcher.medications
    assert medication.recognized_name == "예시정500mg"
    assert medication.strength == "500mg"
    assert matcher.etc_otc_calls == ["100000001"]
    assert result == BoxRecognitionResult(
        recognized_name="예시정500mg",
        name_status=NameStatus.MATCHED,
        item_seq="100000001",
        item_name="예시정500밀리그램",
        etc_otc="OTC",
        candidates=[CANDIDATE],
    )


@pytest.mark.asyncio
async def test_not_found_keeps_candidates_without_item(mock_reply) -> None:
    mock_reply()
    matcher = FakeMatcher(
        match=DrugMatch(NameStatus.NOT_FOUND, candidates=(CANDIDATE,))
    )

    result = await _recognize(matcher)

    assert result.name_status is NameStatus.NOT_FOUND
    assert result.recognized_name == "예시정500mg"
    assert (result.item_seq, result.item_name, result.etc_otc) == (None, None, None)
    assert result.candidates == [CANDIDATE]
    assert matcher.etc_otc_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("name", [None, "  ", "홍길동님"])
async def test_unreadable_name_is_not_found_without_db(mock_reply, name) -> None:
    mock_reply(recognized_name=name)
    matcher = FakeMatcher()

    result = await _recognize(matcher)

    assert result == BoxRecognitionResult(
        recognized_name=None,
        name_status=NameStatus.NOT_FOUND,
        item_seq=None,
        item_name=None,
        etc_otc=None,
        candidates=[],
    )
    assert matcher.medications == []


# ---------- 실패 ----------


@pytest.mark.asyncio
async def test_openai_failure_is_unavailable(mock_reply) -> None:
    mock_reply(error_status=500)
    matcher = FakeMatcher()

    with pytest.raises(DependencyUnavailableError):
        await _recognize(matcher)

    assert matcher.medications == []


@pytest.mark.asyncio
async def test_timeout_is_unavailable(
    mock_reply, monkeypatch: pytest.MonkeyPatch
) -> None:
    mock_reply()
    monkeypatch.setattr(recognition_service, "BOX_RECOGNITION_TIMEOUT_SECONDS", 0)

    with pytest.raises(DependencyUnavailableError):
        await _recognize()


@pytest.mark.asyncio
async def test_db_failure_is_unavailable(mock_reply) -> None:
    mock_reply()

    with pytest.raises(DependencyUnavailableError):
        await _recognize(FakeMatcher(error=DependencyUnavailableError("database")))


def test_etc_otc_db_error_is_unavailable() -> None:
    class BrokenPool:
        def connection(self) -> None:
            raise psycopg.OperationalError("down")

    matcher = DrugMatchingService(BrokenPool())  # type: ignore[arg-type]

    with pytest.raises(DependencyUnavailableError):
        matcher.etc_otc_of("100000001")


# ---------- 개인정보 ----------


@pytest.mark.asyncio
async def test_masks_text_and_never_logs_content(mock_reply, caplog) -> None:
    mock_reply(recognized_name="예시정 010-1234-5678", strength="500mg 홍길동님")
    matcher = FakeMatcher()

    with caplog.at_level(logging.DEBUG):
        result = await _recognize(matcher)

    sent = matcher.medications[0].model_dump_json() + result.model_dump_json()
    for secret in ("010-1234-5678", "홍길동"):
        assert secret not in sent
        assert secret not in caplog.text
    assert "예시정" not in caplog.text
    assert "nameStatus=MATCHED, candidateCount=1" in caplog.text


# ---------- 응답 스키마 ----------


def test_result_schema_matches_spec_example() -> None:
    # docs/api/REG-08.md 출력 예시
    example = {
        "recognizedName": "타이레놀정 500mg",
        "nameStatus": "MATCHED",
        "itemSeq": "200000004",
        "itemName": "타이레놀정500밀리그램(아세트아미노펜)",
        "etcOtc": "OTC",
        "candidates": [
            {
                "itemSeq": "200000004",
                "itemName": "타이레놀정500밀리그램(아세트아미노펜)",
                "similarity": 0.93,
            }
        ],
    }

    result = BoxRecognitionResult.model_validate(example)

    assert result.model_dump(mode="json", by_alias=True) == example


# ---------- 통합 테스트 (실제 DB, OpenAI는 가짜) ----------

TEST_DB = os.environ.get("SEARCH_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_DB, reason="SEARCH_TEST_DATABASE_URL 없음")


@pytest.fixture(scope="module")
def real_matcher() -> Iterator[DrugMatchingService]:
    with ConnectionPool(TEST_DB or "", min_size=1, max_size=1) as pool:
        yield DrugMatchingService(pool)


@needs_db
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("box_name", "strength", "status", "etc_otc"),
    [
        ("타이레놀정500밀리그램", None, NameStatus.MATCHED, "OTC"),
        ("타이레놀정", "500mg", NameStatus.MATCHED, "OTC"),
        ("노바스크정5mg", None, NameStatus.MATCHED, "ETC"),
        ("부루펜정", "200mg", NameStatus.MATCHED, "OTC"),
        ("없는약이름정", None, NameStatus.NOT_FOUND, None),
    ],
)
async def test_real_db_box_names(
    monkeypatch: pytest.MonkeyPatch,
    real_matcher: DrugMatchingService,
    box_name: str,
    strength: str | None,
    status: NameStatus,
    etc_otc: str | None,
) -> None:
    async def fake_parse(**_: object) -> ExtractedBox:
        return ExtractedBox(recognized_name=box_name, strength=strength)

    monkeypatch.setattr(recognition_service, "parse_structured", fake_parse)

    result = await BoxRecognitionService(real_matcher).recognize_box(
        PHOTO, "image/jpeg"
    )

    assert result.name_status is status
    assert result.etc_otc == etc_otc
    assert (result.item_seq is None) == (status is NameStatus.NOT_FOUND)


@needs_db
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("box_name", "strength", "expected_candidates"),
    [
        # 함량이 다른 같은 이름 약이 있으면 함량 없이 정하지 않는다
        (
            "부루펜정",
            None,
            {"부루펜정200밀리그램(이부프로펜)", "부루펜정400밀리그램(이부프로펜)"},
        ),
        # 브랜드 이름만 읽으면 정하지 않고 후보만 보여 준다
        ("게보린", None, {"게보린정(수출명:돌로린정)"}),
        # 비슷한 후보도 없으면 후보 없이 NOT_FOUND
        ("판콜", None, set()),
    ],
)
async def test_real_db_box_names_left_to_user(
    monkeypatch: pytest.MonkeyPatch,
    real_matcher: DrugMatchingService,
    box_name: str,
    strength: str | None,
    expected_candidates: set[str],
) -> None:
    async def fake_parse(**_: object) -> ExtractedBox:
        return ExtractedBox(recognized_name=box_name, strength=strength)

    monkeypatch.setattr(recognition_service, "parse_structured", fake_parse)

    result = await BoxRecognitionService(real_matcher).recognize_box(
        PHOTO, "image/jpeg"
    )

    assert result.name_status is NameStatus.NOT_FOUND
    assert result.recognized_name == box_name
    assert (result.item_seq, result.item_name, result.etc_otc) == (None, None, None)
    assert expected_candidates <= {item.item_name for item in result.candidates}
    assert bool(result.candidates) == bool(expected_candidates)
