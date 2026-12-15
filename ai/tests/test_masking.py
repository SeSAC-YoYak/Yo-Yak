"""개인정보 마스킹 (정책정의서 2·4번). 이름·번호·병원명은 모두 지어낸 값이다."""

import unicodedata

import pytest

from app.clients.masking import (
    PiiSpan,
    PiiType,
    RegexDetector,
    RegexMasker,
    mask_text,
    mask_types,
)
from app.graph.adapters.base import Masker

MUST_MASK = [
    # 주민번호
    ("900101-1234567", "[주민번호]"),
    ("주민번호 9001011234567 입니다", "주민번호 [주민번호] 입니다"),
    ("900101 - 2345678", "[주민번호]"),
    ("900101-1******", "[주민번호]"),
    # 연락처
    ("010-1234-5678 머리 아파", "[연락처] 머리 아파"),
    ("01012345678로 연락 주세요", "[연락처]로 연락 주세요"),
    ("010 1234 5678", "[연락처]"),
    ("010.1234.5678", "[연락처]"),
    ("０１０－１２３４－５６７８", "[연락처]"),
    ("+82 10-1234-5678", "[연락처]"),
    ("02-123-4567", "[연락처]"),
    ("(031) 123-4567", "[연락처]"),
    ("0212345678", "[연락처]"),
    ("070-1234-5678", "[연락처]"),
    ("1588-1234", "[연락처]"),
    ("전화번호는 123-4567이에요", "전화번호는 [연락처]이에요"),
    ("test.user@example.com으로 보내줘", "[연락처]으로 보내줘"),
    # 이름
    ("환자명: 홍길동", "환자명: [이름]"),
    ("환자명：홍길동", "환자명：[이름]"),
    ("성명:김솔", "성명:[이름]"),
    ("환자명 홍길동 조제일자 2026-12-15", "환자명 [이름] 조제일자 2026-12-15"),
    ("보호자: 홍길순", "보호자: [이름]"),
    ("이름: 홍길동", "이름: [이름]"),
    ("제 이름은 홍길동이에요", "제 이름은 [이름]이에요"),
    ("제 이름은 이가은이에요", "제 이름은 [이름]이에요"),
    ("저는 홍길동이라고 합니다", "저는 [이름]이라고 합니다"),
    ("홍길동님 약이에요", "[이름]님 약이에요"),
    ("남궁길동님", "[이름]님"),
    ("홍길순 씨가 먹는 약", "[이름] 씨가 먹는 약"),
    ("홍길동 원장님이 처방했어요", "[이름] 원장님이 처방했어요"),
    ("홍길동(남/62세)", "[이름](남/62세)"),
    ("홍길동 (M/62)", "[이름] (M/62)"),
    ("홍길동(62세)", "[이름](62세)"),
    # 병원
    ("행복한내과에서 받은 약", "[병원]에서 받은 약"),
    ("가나다의원", "[병원]"),
    ("가나다내과약이랑", "[병원]약이랑"),
    ("튼튼이비인후과 처방", "[병원] 처방"),
    ("가나대학교 병원에서", "[병원]에서"),
    ("새봄내과", "[병원]"),
    ("우리들병원", "[병원]"),
    ("가병원에서", "[병원]에서"),
    ("365의원", "[병원]"),
    ("가나다내과의원", "[병원]"),
    ("홍내과의원", "[병원]"),
    # 여러 유형이 함께 있거나 붙어 있는 경우
    (
        "홍길동님, 010-1234-5678, 가나다의원에서 받은 약이 어지러워요",
        "[이름]님, [연락처], [병원]에서 받은 약이 어지러워요",
    ),
    ("홍길동010-1234-5678", "[이름][연락처]"),
    ("환자명:홍길동900101-1234567", "환자명:[이름][주민번호]"),
    ("홍길동님010-1234-5678가나다의원", "[이름]님[연락처][병원]"),
    # 유형이 겹치면 구간 전체를 하나로 가린다
    ("홍길동내과에서 받았어요", "[병원]에서 받았어요"),
]

MUST_KEEP = [
    # 약 이름·용량·복용법 (성씨로 시작하는 약 이름 포함)
    "타이레놀정500mg",
    "타이레놀 500밀리그람 1일 3회 3일분",
    "아세트아미노펜 650mg 2정",
    "이름은 우루사예요",
    "이름이 이가탄이에요",
    "우루사라고 하는데 먹어도 돼?",
    "용각산이랑 인사돌 먹었어",
    "이 약 이름은 노바스크야",
    "제품 이름: 오메가3",
    "1500-2000mg",
    "1600-1800mg 먹어도 돼?",
    "1800-2000kcal",
    "헤파린 1800-1855단위",
    "1600-1899㎎",
    "홍화씨 먹어도 돼?",
    "호박씨",
    # 날짜·숫자
    "2026-12-15 13:20",
    "2026.12.15",
    "20261215",
    "2026년 12월 15일",
    "2026-12-21T13:20:00+09:00",
    "901301-1234567",
    "품목기준코드 200000001",
    "제조번호 1234-5678",
    "혈압 120-80이에요",
    "119에 전화",
    # 사람을 가리키는 일반 표현
    "의사 선생님이 먹으래요",
    "우리 선생님이",
    "주치의 선생님이",
    "정신과 선생님이",
    "유명한 원장님이",
    "약사님이 그랬어요",
    "부모님이 드세요",
    "이모님 약",
    "장모님이 드세요",
    "고객님",
    "환자: 본인",
    "성함 모름",
    "이름이 길어요",
    "이름 고침",
    "이름이 기억 안 나",
    "엄마 이름으로 처방",
    # 건강 상태 (지우면 안전 확인이 틀어진다)
    "저는 임산부예요",
    "저는 고혈압입니다",
    "저는 당뇨예요",
    "임산부(32세)",
    "고혈압(62세)",
    "섭취에 주의 (2) 복용 시",
    "불안과 불면이 있어요",
    "교감신경과 부교감신경",
    "병원성 세균",
    # 특정 병원을 가리키지 않는 말
    "병원에 가야 할까요?",
    "동네 병원에서 받은 약",
    "엄마병원",
    "단골병원",
    "다른병원 약이랑 같이",
    "타병원 약",
    "대학병원 가야 하나요",
    "소화기내과 다녀요",
    "내과의원에서 받았어요",
    "정신건강의학과 약이랑",
    "보건소에서 받은 약",
    "요양병원에 계세요",
    "치과 치료 받아요",
    "",
]

# 정규식만으로 찾지 못하는 사례. 마스킹 방식 비교 실험의 입력으로도 쓴다.
# 새 탐지기가 찾게 되면 strict xfail이 실패하므로 MUST_MASK로 옮긴다.
KNOWN_MISSES = [
    ("저는 홍길동입니다", "저는 [이름]입니다"),
    ("홍길동이라고 합니다", "[이름]이라고 합니다"),
    ("홍길동이 약 먹었어", "[이름]이 약 먹었어"),
    ("우리 남편 홍길동 약이야", "우리 남편 [이름] 약이야"),
    ("길동이가 열이 나", "[이름]이가 열이 나"),
    ("존 스미스님", "[이름]님"),
    ("HONG GILDONG", "[이름]"),
    ("홍 길 동님", "[이름]님"),
    ("세브란스에서 받은 약", "[병원]에서 받은 약"),
    ("사랑 이비인후과", "[병원]"),
    ("서울대 병원", "[병원]"),
    ("서울 아산병원", "[병원]"),
    ("공일공 일이삼사 오육칠팔", "[연락처]"),
    ("1234-5678로 전화 주세요", "[연락처]로 전화 주세요"),
    ("900101-1", "[주민번호]"),
]

# 정규식만으로 피하지 못하는 오탐
KNOWN_FALSE_POSITIVES = [
    "이름: 우루사",
    "8801051234567",  # 바코드. 유출을 막는 쪽을 택한다
]


@pytest.mark.parametrize(("text", "expected"), MUST_MASK)
def test_masks_pii(text: str, expected: str) -> None:
    assert mask_text(text) == expected


@pytest.mark.parametrize("text", MUST_KEEP)
def test_keeps_other_text(text: str) -> None:
    assert mask_text(text) == text


@pytest.mark.parametrize(("text", "expected"), KNOWN_MISSES)
@pytest.mark.xfail(strict=True, reason="정규식만으로는 찾지 못함")
def test_known_misses(text: str, expected: str) -> None:
    assert mask_text(text) == expected


@pytest.mark.parametrize("text", KNOWN_FALSE_POSITIVES)
@pytest.mark.xfail(strict=True, reason="정규식만으로는 구분하지 못함")
def test_known_false_positives(text: str) -> None:
    assert mask_text(text) == text


@pytest.mark.parametrize(("text", "expected"), MUST_MASK)
def test_masking_twice_gives_same_result(text: str, expected: str) -> None:
    assert mask_text(mask_text(text)) == expected


def test_decomposed_hangul_is_masked() -> None:
    text = unicodedata.normalize("NFD", "환자명: 홍길동")

    assert mask_text(text) == "환자명: [이름]"


def test_span_position_points_to_original_text() -> None:
    text = "환자명: 홍길동"

    assert RegexDetector().detect(text) == [PiiSpan(5, 8, PiiType.NAME)]


class _FixedDetector:
    def __init__(self, *spans: PiiSpan) -> None:
        self.spans = list(spans)

    def detect(self, text: str) -> list[PiiSpan]:
        return self.spans


def test_detector_can_be_added_without_changing_callers() -> None:
    extra = _FixedDetector(PiiSpan(0, 4, PiiType.HOSPITAL))

    result = mask_text("세브란스 010-1234-5678", (RegexDetector(), extra))

    assert result == "[병원] [연락처]"


def test_partial_overlap_is_masked_as_one_span() -> None:
    first = _FixedDetector(PiiSpan(0, 3, PiiType.NAME))
    second = _FixedDetector(PiiSpan(2, 5, PiiType.CONTACT))

    assert mask_text("가나다라마바", (first, second)) == "[연락처]바"


@pytest.mark.asyncio
async def test_regex_masker_matches_graph_protocol() -> None:
    masker: Masker = RegexMasker()

    assert await masker.mask("010-1234-5678 머리 아파") == "[연락처] 머리 아파"


def test_mask_types_masks_only_chosen_types_and_counts() -> None:
    text = "홍길동님 010-1234-5678, 02-123-4567, 900101-1234567"

    masked, counts = mask_types(text, {PiiType.CONTACT})

    assert masked == "홍길동님 [연락처], [연락처], 900101-1234567"
    assert counts == {PiiType.CONTACT: 2}


def test_mask_types_without_match_returns_empty_counts() -> None:
    assert mask_types("타이레놀정500mg", PiiType) == ("타이레놀정500mg", {})
