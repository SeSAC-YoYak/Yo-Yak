"""약봉투 약 이름 ↔ 의약품 DB 대조 (services/drug_matching_service.py, drug_strength.py).

판정 규칙은 DB 없이 확인하고, 실제 품목 사례는 통합 테스트로 확인한다.
통합 테스트: SEARCH_TEST_DATABASE_URL에 drug 전체가 적재된 DB 주소를 넣으면 실행된다 (읽기만 한다).
"""

import os
from collections.abc import Iterator
from decimal import Decimal

import pytest
from psycopg_pool import ConnectionPool

from app.schemas.prescription import ExtractedMedication, NameStatus
from app.services.drug_matching_service import (
    Candidate,
    DrugMatchingService,
    StrengthCheck,
    check_strength,
    decide,
    envelope_strengths,
    trailing_number,
)
from app.services.drug_strength import (
    IngredientAmounts,
    Strength,
    base_name,
    name_strengths,
    read_material_blocks,
    read_strengths,
)

MATCH, MISMATCH = StrengthCheck.MATCH, StrengthCheck.MISMATCH
UNKNOWN, NOT_WRITTEN = StrengthCheck.UNKNOWN, StrengthCheck.NOT_WRITTEN


def mg(value: str) -> Strength:
    return Strength(Decimal(value).normalize(), "mg")


def medication(name: str | None, strength: str | None = None) -> ExtractedMedication:
    return ExtractedMedication(
        recognized_name=name,
        strength=strength,
        dose_amount=None,
        dose_unit=None,
        daily_frequency=None,
        total_days=None,
        timings=[],
        usage_text=None,
    )


# --- 함량 읽기 ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("노바스크정5mg", [mg("5")]),
        ("리피토정20밀리그램", [mg("20")]),
        ("명문니트로글리세린0.6밀리그램설하정", [mg("0.6")]),
        ("슈가메트서방정5/1000밀리그램", [mg("5"), mg("1000")]),
        # 단위를 통일한다
        ("알파칼시돌연질캡슐0.25마이크로그램", [mg("0.00025")]),
        ("250mcg", [mg("0.25")]),
        ("1g", [mg("1000")]),
        ("1,000밀리그램", [mg("1000")]),
        ("디맥정1000아이유", [Strength(Decimal(1000), "iu")]),
        ("10mL", [Strength(Decimal(10), "ml")]),
        # 함량이 아닌 숫자
        ("타이레놀8시간이알서방정", []),
        ("코대원정", []),
        (None, []),
    ],
)
def test_read_strengths(text: str | None, expected: list[Strength]) -> None:
    assert read_strengths(text) == expected


def test_name_strengths_skip_brackets() -> None:
    assert name_strengths("대한포도당주사액(5%)") == []
    assert name_strengths("리피토정20밀리그램(아토르바스타틴칼슘삼수화물)") == [
        mg("20")
    ]


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("명문니트로글리세린설하정0.6mg", "명문니트로글리세린0.6밀리그램설하정"),
        ("노바스크정5mg", "노바스크정5밀리그람(암로디핀베실산염)"),
        ("코자정50mg", "코자정(로사르탄칼륨)"),
        ("부루펜정400", "부루펜정400밀리그램(이부프로펜)"),
    ],
)
def test_base_name_compares_names_without_strength(left: str, right: str) -> None:
    assert base_name(left) == base_name(right)


def test_material_blocks_read_quantity_and_active_amount() -> None:
    # 가상의 원본 (실제 material_name과 같은 모양)
    text = (
        "총량 : 1정|성분명 : 가상칼륨|분량 : 50.0|단위 : 밀리그램|규격 : USP|"
        "성분정보 : 가상으로서 45.8 mg;"
        "총량 : 1정|성분명 : 다른성분|분량 : 250|단위 : 마이크로그램|규격 : KP|성분정보 : ;"
        "총량 : 1정|성분명 : 가상칼륨|분량 : 10|단위 : 밀리그램|규격 : USP|성분정보 : 가상으로써 9mg"
    )
    blocks = read_material_blocks(text)
    assert [set(b.values) for b in blocks] == [
        {mg("50"), mg("45.8"), mg("10"), mg("9")},  # 같은 성분은 하나로 합친다
        {mg("0.25")},
    ]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("부루펜정400", Decimal(400)),
        ("위고비프리필드펜0.5", Decimal("0.5")),
        ("리피토정10밀리그램", None),
        ("코자정", None),
        (None, None),
    ],
)
def test_trailing_number(name: str | None, expected: Decimal | None) -> None:
    assert trailing_number(name) == expected


def test_envelope_strength_prefers_separate_field() -> None:
    assert envelope_strengths(medication("예시정", "5mg")) == [mg("5")]
    assert envelope_strengths(medication("예시정10mg")) == [mg("10")]
    assert envelope_strengths(medication("예시정")) == []
    assert envelope_strengths(medication("예시정", "5")) is None  # 단위를 알 수 없음
    assert envelope_strengths(medication("예시정400")) is None
    assert (
        envelope_strengths(medication("예시8시간정")) == []
    )  # 이름 중간의 숫자는 함량이 아니다


# --- 함량 비교 ---


def one(*values: Strength) -> list[IngredientAmounts]:
    return [IngredientAmounts(frozenset(values))]


@pytest.mark.parametrize(
    ("wanted", "in_name", "ingredients", "expected"),
    [
        # 네 필드 중 하나만 맞아도 된다 (염 기준 코자정 50, 유효성분 기준 리피토 20)
        ([mg("50")], [], one(mg("50"), mg("45.8")), MATCH),
        ([mg("20")], [mg("20")], one(mg("21.7")), MATCH),
        ([mg("20")], [], one(mg("21.7"), mg("20")), MATCH),
        ([mg("40")], [mg("20")], one(mg("21.7"), mg("20")), MISMATCH),
        # 비교할 필드가 없거나 단위를 환산할 수 없으면 확인 불가
        ([mg("5")], [], [], UNKNOWN),
        ([mg("5")], [], one(Strength(Decimal(5), "iu")), UNKNOWN),
        (None, [mg("5")], one(mg("5")), UNKNOWN),
        ([], [mg("5")], one(mg("5")), NOT_WRITTEN),
        # 성분이 여럿이면 적힌 함량마다 서로 다른 성분과 맞아야 한다
        ([mg("5"), mg("1000")], [mg("5"), mg("1000")], [], MATCH),
        ([mg("40"), mg("5")], [], one(mg("40")) + one(mg("6.94"), mg("5")), MATCH),
        ([mg("40"), mg("10")], [], one(mg("40")) + one(mg("6.94"), mg("5")), MISMATCH),
        ([mg("40"), mg("40")], [], one(mg("40")) + one(mg("5")), MISMATCH),
        ([mg("5")], [], one(mg("5")) + one(mg("50")), UNKNOWN),
        ([mg("5"), mg("50")], [], one(mg("5")) + one(), UNKNOWN),
    ],
)
def test_check_strength(
    wanted: list[Strength] | None,
    in_name: list[Strength],
    ingredients: list[IngredientAmounts],
    expected: StrengthCheck,
) -> None:
    assert check_strength(wanted, in_name, ingredients) is expected


# --- 판정 ---


def cand(
    seq: str,
    base: str,
    similarity: float,
    strength: StrengthCheck = MATCH,
    *,
    demoted: bool = False,
    in_name: tuple[Strength, ...] = (),
) -> Candidate:
    return Candidate(seq, f"{base}{seq}", base, similarity, strength, demoted, in_name)


def test_single_matching_candidate_is_matched() -> None:
    result = decide(
        "코자정", [cand("1", "코자정", 1.0), cand("2", "코자정", 1.0, MISMATCH)]
    )
    assert (result.name_status, result.item_seq) == (NameStatus.MATCHED, "1")
    # 함량이 맞는 후보가 앞이다
    assert [c.item_seq for c in result.candidates] == ["1", "2"]


def test_two_matching_candidates_need_user() -> None:
    result = decide("예시정", [cand("1", "예시정", 1.0), cand("2", "예시정", 0.95)])
    assert (result.name_status, result.item_seq) == (NameStatus.NOT_FOUND, None)
    assert len(result.candidates) == 2


def test_strength_mismatch_is_never_filled_in() -> None:
    result = decide("예시정", [cand("1", "예시정", 1.0, MISMATCH)])
    assert (result.name_status, result.item_seq) == (NameStatus.NOT_FOUND, None)
    assert [c.item_seq for c in result.candidates] == ["1"]


def test_no_strength_on_envelope_with_other_strengths_needs_user() -> None:
    # 아피토정: 이름에 함량이 없는 10mg 제품과 20mg 제품
    candidates = [
        cand("1", "아피토정", 1.0, NOT_WRITTEN),
        cand("2", "아피토정", 1.0, NOT_WRITTEN, in_name=(mg("20"),)),
    ]
    assert decide("아피토정", candidates).name_status is NameStatus.NOT_FOUND


def test_no_strength_on_envelope_with_only_one_product_is_matched() -> None:
    # 수출용은 같은 이름이어도 따지지 않는다
    candidates = [
        cand("1", "코대원정", 1.0, NOT_WRITTEN),
        cand("2", "코대원정", 1.0, NOT_WRITTEN, demoted=True, in_name=(mg("5"),)),
    ]
    assert decide("코대원정", candidates).item_seq == "1"


def test_export_duplicate_does_not_block_auto_match() -> None:
    candidates = [
        cand("1", "판피린큐액", 1.0),
        cand("2", "판피린큐액", 1.0, demoted=True),
    ]
    result = decide("판피린큐액", candidates)
    assert (result.name_status, result.item_seq) == (NameStatus.MATCHED, "1")


def test_only_ended_permit_drug_is_corrected_not_matched() -> None:
    result = decide("씨프로바이정", [cand("1", "씨프로바이정", 1.0, demoted=True)])
    assert (result.name_status, result.item_seq) == (NameStatus.CORRECTED, "1")


def test_unknown_strength_is_corrected_for_user_to_confirm() -> None:
    result = decide("예시정", [cand("1", "예시정", 1.0, UNKNOWN)])
    assert (result.name_status, result.item_seq) == (NameStatus.CORRECTED, "1")


def test_different_name_is_corrected() -> None:
    result = decide("예시졍", [cand("1", "예시정", 0.7)])
    assert (result.name_status, result.item_seq) == (NameStatus.CORRECTED, "1")


@pytest.mark.parametrize(
    "candidates",
    [
        [cand("1", "예시정", 0.55)],  # 0.6 미만
        [
            cand("1", "예시정", 0.8),
            cand("2", "예시캡슐", 0.75, UNKNOWN),
        ],  # 2위와 0.1 미만
    ],
)
def test_not_close_enough_needs_user(candidates: list[Candidate]) -> None:
    assert decide("예시정", candidates).name_status is NameStatus.NOT_FOUND


def test_far_candidates_are_not_shown() -> None:
    result = decide("예시정", [cand("1", "전혀다른약", 0.2)])
    assert (result.name_status, result.candidates) == (NameStatus.NOT_FOUND, ())


def test_at_most_three_candidates() -> None:
    candidates = [cand(str(i), "예시정", 1.0) for i in range(5)]
    assert len(decide("예시정", candidates).candidates) == 3


# --- 통합 테스트 (실제 DB) ---

TEST_DB = os.environ.get("SEARCH_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_DB, reason="SEARCH_TEST_DATABASE_URL 없음")


@pytest.fixture(scope="module")
def matcher() -> Iterator[DrugMatchingService]:
    with ConnectionPool(TEST_DB or "", min_size=1, max_size=1) as pool:
        yield DrugMatchingService(pool)


@needs_db
@pytest.mark.parametrize(
    ("name", "status", "item_name"),
    [
        ("노바스크정5mg", NameStatus.MATCHED, "노바스크정5밀리그람"),
        ("리피토정20mg", NameStatus.MATCHED, "리피토정20밀리그램"),  # 유효성분 기준
        (
            "코자정50mg",
            NameStatus.MATCHED,
            "코자정(로사르탄칼륨)",
        ),  # 염 기준, 이름에 함량 없음
        ("명문니트로글리세린설하정0.6mg", NameStatus.MATCHED, "명문니트로글리세린0.6"),
        (
            "자낙스정0.25mg",
            NameStatus.MATCHED,
            "자낙스정0.25",
        ),  # 성분표가 비어 원본 분량으로
        ("슈가메트서방정5/1000mg", NameStatus.MATCHED, "슈가메트서방정5/1000"),
        (
            "무코스타정",
            NameStatus.MATCHED,
            "무코스타정(레바미피드)",
        ),  # 수출용 100mg은 따지지 않음
        ("씨프로바이정250mg", NameStatus.CORRECTED, "씨프로바이정250"),  # 허가 취하
        # 정규화가 이름 끝의 숫자를 mg로 읽어 허가명과 완전히 같다 (data/load/normalize.py)
        ("부루펜정400", NameStatus.MATCHED, "부루펜정400밀리그램"),
        ("부루펜정400아이유", NameStatus.NOT_FOUND, None),  # 단위가 다른 같은 이름
        (
            "마도파확산정125",
            NameStatus.MATCHED,
            "마도파확산정125",
        ),  # 품목명과 완전히 같음
        ("아피토정", NameStatus.NOT_FOUND, None),  # 10·20·40mg
        ("메치론정", NameStatus.NOT_FOUND, None),
        ("브롱코박솜캡슐", NameStatus.NOT_FOUND, None),  # 소아용·성인용
        ("코자정75mg", NameStatus.NOT_FOUND, None),  # 그런 함량은 없음
    ],
)
def test_real_db_cases(
    matcher: DrugMatchingService,
    name: str,
    status: NameStatus,
    item_name: str | None,
) -> None:
    (result,) = matcher.match_all([medication(name)])
    assert result.name_status is status
    if item_name is None:
        assert result.item_seq is None
        assert result.candidates
    else:
        assert result.item_name is not None
        assert result.item_name.startswith(item_name)


@needs_db
@pytest.mark.parametrize(
    ("name", "strength", "status", "item_name"),
    [
        # 함량이 이름과 따로 적혀 있으면 그 함량으로 판단한다 (#74 리뷰)
        ("리피토정10밀리그램", "20", NameStatus.NOT_FOUND, None),
        ("노바스크정5밀리그램", "10", NameStatus.NOT_FOUND, None),
        ("지미아이시럽", "30%", NameStatus.NOT_FOUND, None),
        # 단위가 없어 확인할 수 없으면 자동 확정하지 않고 사용자가 [맞아요]로 확인한다
        ("무코스타정", "999", NameStatus.CORRECTED, "무코스타정(레바미피드)"),
        ("리피토정", "20mg", NameStatus.MATCHED, "리피토정20밀리그램"),
        # 함량이 이름 중간에 있는 같은 이름 약도 후보에 넣는다 (#74 리뷰)
        ("글루코파지엑스알서방정", None, NameStatus.NOT_FOUND, None),
        ("구멘틴정", None, NameStatus.NOT_FOUND, None),
        ("디페렐린피알주", None, NameStatus.NOT_FOUND, None),
        # 같은 이름의 다른 함량이 후보에 와도 맞는 함량은 그대로 확정한다
        ("크라몬정625밀리그램", None, NameStatus.MATCHED, "크라몬정625밀리그램"),
        ("위고비프리필드펜0.5", None, NameStatus.MATCHED, "위고비프리필드펜0.5"),
        ("타박신주4.5그램", None, NameStatus.MATCHED, "타박신주4.5그램"),
    ],
)
def test_real_db_review_cases(
    matcher: DrugMatchingService,
    name: str,
    strength: str | None,
    status: NameStatus,
    item_name: str | None,
) -> None:
    (result,) = matcher.match_all([medication(name, strength)])
    assert result.name_status is status
    if item_name is None:
        assert result.item_seq is None
    else:
        assert result.item_name is not None
        assert result.item_name.startswith(item_name)


@needs_db
def test_real_db_same_name_candidates_are_shown(matcher: DrugMatchingService) -> None:
    (result,) = matcher.match_all([medication("글루코파지엑스알서방정")])
    names = [c.item_name for c in result.candidates]
    assert any(n.startswith("글루코파지엑스알1000밀리그램서방정") for n in names)


@needs_db
def test_real_db_unreadable_name(matcher: DrugMatchingService) -> None:
    assert matcher.match_all([medication(None)])[0].name_status is NameStatus.NOT_FOUND
