"""SAF-01 연령·노인·임부 주의 (#149). 규칙은 실제 DUR 값이고 약 이름은 실제 품목명 모양이다."""

import asyncio
from datetime import date
from typing import Any

import pytest

from app.retrieval.dur_graph import ItemContraindicationResult
from app.retrieval.safety_data import (
    CautionRule,
    DurIngredient,
    ItemIngredient,
    SafetyDataReader,
    SafetyItem,
)
from app.schemas.safety_check import SafetyCheckRequest, SafetyCheckType
from app.services import safety_check_service
from app.services.dosage_form import DosageForm, may_cover, read_form
from app.services.personal_caution import find_cautions, matches_age
from app.services.safety_check_service import SafetyCheckService
from tests.test_safety_check import FakePool, FakeReader

TODAY = date(2026, 12, 30)
A = "900000001"
ER_FORMS = "서방정/서방성필름코팅정/서방성당의정/서방성다층정/서방성장용필름코팅정"

APAP = DurIngredient("D000147", "아세트아미노펜", None)
IBUPROFEN = DurIngredient("D000363", "이부프로펜", None)
CODEINE = DurIngredient("D000177", "코데인", None)
CAFFEINE = DurIngredient("D000852", "카페인", None)
PROPYPHENAZONE = DurIngredient("D000573", "이소프로필안티피린", None)
DICLOFENAC = DurIngredient("D000100", "디클로페낙", None)


def item(name: str, *durs: DurIngredient) -> SafetyItem:
    ingredients = tuple(
        ItemIngredient(f"M{d.code}", d.name, None, None, (d,)) for d in durs
    )
    return SafetyItem(A, name, "N02", "정상", ingredients)


def age_rule(
    value: int,
    condition: str = "LT",
    unit: str = "YEAR",
    code: str = APAP.code,
    form: str | None = None,
    mix: tuple[str, ...] = (),
    reason: str | None = "안전성 및 유효성 미확립",
    text: str = "기준 원문",
) -> CautionRule:
    return CautionRule(
        "AGE", code, mix, form, value, unit, condition, text, reason, None
    )


def find(
    target: SafetyItem, *rules: CautionRule, birth: date = date(2016, 1, 1)
) -> list[Any]:
    checks = [
        SafetyCheckType.AGE,
        SafetyCheckType.ELDERLY,
        SafetyCheckType.PREGNANCY,
    ]
    return find_cautions(target, rules, checks, birth, TODAY)


# --- 나이 ---
@pytest.mark.parametrize(
    ("birth", "value", "condition", "unit", "expected"),
    [
        # 만 12세가 되는 날부터 '12세 미만'이 아니다
        (date(2014, 12, 31), 12, "LT", "YEAR", True),
        (date(2014, 12, 30), 12, "LT", "YEAR", False),
        # '18세 이하'는 만 19세가 되기 전날까지다
        (date(2007, 12, 31), 18, "LTE", "YEAR", True),
        (date(2007, 12, 30), 18, "LTE", "YEAR", False),
        # '65세 초과'는 만 66세부터, '65세 이상'은 만 65세부터다
        (date(1961, 12, 30), 65, "GT", "YEAR", False),
        (date(1960, 12, 30), 65, "GT", "YEAR", True),
        (date(1961, 12, 30), 65, "GTE", "YEAR", True),
        (date(1961, 12, 31), 65, "GTE", "YEAR", False),
        (date(2024, 5, 31), 30, "LTE", "MONTH", True),
        (date(2024, 5, 30), 30, "LTE", "MONTH", False),
        (date(2026, 12, 3), 4, "LT", "WEEK", True),
        (date(2026, 12, 2), 4, "LT", "WEEK", False),
    ],
)
def test_age_boundary(
    birth: date, value: int, condition: str, unit: str, expected: bool
) -> None:
    assert matches_age(age_rule(value, condition, unit), birth, TODAY) is expected


@pytest.mark.parametrize(
    ("birth", "expected"),
    [
        (date(2009, 12, 30), True),  # 만 17세가 된 날
        (date(2008, 12, 30), True),  # 만 18세가 된 날
        (date(2007, 12, 31), True),  # 만 19세 하루 전
        (date(2007, 12, 30), False),  # 만 19세가 된 날
    ],
)
def test_reversed_age_rule_boundary(birth: date, expected: bool) -> None:
    rule = age_rule(18, "GTE", reason="18세 이하 소아 및 청소년에서 안전성 미확립")
    assert matches_age(rule, birth, TODAY) is expected


def test_reversed_age_rule_follows_its_reason() -> None:
    # 날트렉손·부프로피온: 기준은 '18세 이상'인데 사유는 18세 이하에 대한 것이다
    rule = age_rule(
        18, "GTE", reason="18세 이하 소아 및 청소년에서 안전성 및 유효성 미확립."
    )
    assert not matches_age(rule, date(1990, 1, 1), TODAY)
    assert matches_age(rule, date(2010, 1, 1), TODAY)
    assert (
        "만 18세 이하"
        in find(item("가정", APAP), rule, birth=date(2010, 1, 1))[0].message
    )


def test_age_warning_uses_widest_base_and_keeps_every_reason() -> None:
    warnings = find(
        item("가나정", APAP, IBUPROFEN),
        age_rule(2, text="2세 미만", reason="-"),
        age_rule(12, code=IBUPROFEN.code, text="12세 미만"),
        birth=date(2025, 6, 1),
    )
    assert len(warnings) == 1
    assert (
        warnings[0].message == "만 12세 미만 주의 성분이 있어요. 약사에게 확인하세요."
    )
    assert warnings[0].ingredient_names == ["아세트아미노펜", "이부프로펜"]
    assert warnings[0].evidence.text == (
        "아세트아미노펜: 2세 미만\n이부프로펜: 12세 미만 / 안전성 및 유효성 미확립"
    )


# --- 규칙이 이 약에 맞는지 ---
@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("타이레놀8시간이알서방정(아세트아미노펜)", True),
        ("타이레놀정500밀리그람(아세트아미노펜)", False),
        ("어린이타이레놀현탁액(아세트아미노펜)", False),
        ("뇌선", True),  # 제형을 읽지 못하면 경고한다
    ],
)
def test_age_rule_applies_to_its_dosage_form(name: str, expected: bool) -> None:
    assert bool(find(item(name, APAP), age_rule(12, form=ER_FORMS))) is expected


def test_mix_rule_needs_every_ingredient() -> None:
    rule = age_rule(12, "LTE", code=CODEINE.code, form="정제", mix=(APAP.code,))
    assert find(item("가정", CODEINE), rule) == []
    assert find(item("가정", CODEINE, APAP), rule)


@pytest.mark.parametrize(
    ("durs", "expected"), [((CAFFEINE,), True), ((), False)], ids=["카페인", "없음"]
)
def test_mix_rule_matches_anhydrous_caffeine(
    durs: tuple[DurIngredient, ...], expected: bool
) -> None:
    # 규칙의 조건은 카페인무수물(D001266), 약의 카페인무수물은 카페인(D000852)으로 이어진다
    rule = CautionRule(
        "PREGNANCY",
        PROPYPHENAZONE.code,
        mix_codes=(APAP.code, "D001266"),
        form_name="정제",
    )
    target = item("게보린정(수출명:돌로린정)", APAP, PROPYPHENAZONE, *durs)
    warnings = find(target, rule)
    assert bool(warnings) is expected
    if expected:
        assert warnings[0].warning_type == "PREGNANCY"
        assert warnings[0].ingredient_names == ["이소프로필안티피린"]


def test_elderly_ignores_dosage_form() -> None:
    rule = CautionRule("ELDERLY", DICLOFENAC.code, form_name="정제/용액주사제")
    warning = find(item("디페낙겔1%(디클로페낙디에틸암모늄)", DICLOFENAC), rule)[0]
    assert warning.message == (
        "어르신은 주의가 필요한 성분(디클로페낙)이 있어요. 약사에게 확인하세요."
    )
    assert warning.evidence.text is None


@pytest.mark.parametrize(
    ("form_name", "item_name", "expected"),
    [
        ("정제", "도네페질정10밀리그램(도네페질염산염수화물)", True),
        ("정제", "아리셉트구강용해필름10밀리그램(도네페질염산염)", True),
        ("현탁액", "스타빅현탁액(디옥타헤드랄스멕타이트)", True),
        ("피부액제", "프레드나액0.25%(프레드니카르베이트)", True),
        ("좌제/정제", "가좌제", True),
        # 품목명만으로 알기 어려운 약 (#159). 앞은 실제 DUR 규칙의 제형이다
        ("일반액상분무제/정량액상분무제", "메타리빈액0.1%(자일로메타졸린염산염)", True),
        ("관장제", "렉크린액(인산나트륨에네마)", True),
        ("항문용좌제, 수용성/관장제/장용정", "퍼슨비사코딜액", True),
        ("흡입제, 미분류", "슈프레인액(데스플루란)", True),
        ("흡입제, 미분류", "프로보콜린산100밀리그램(메타콜린염화물)", True),
        ("용액주사제", "리피오돌울트라액(아이오다이즈드오일)", True),
        ("일반액상분무제", "탄툼베르데네뷸라이저(벤지다민염산염)", True),
        # 귀약·가글액에 주사제 규칙을, 먹는 액제에 정제 규칙을 적용하지 않는다
        ("용액주사제", "에펙신이용액(오플록사신)", False),
        ("정제/캡슐", "렉크린액(인산나트륨에네마)", False),
        # 바르는 액에도 붙지만, 8개 중 6개가 DUR 품목정보 연령 목록에 있다
        ("일반분말분무제", "포비딘액(포비돈요오드)(수출용)", True),
        # 다른 투여 경로의 규칙은 적용하지 않는다 (PR #160 리뷰)
        ("정제/유화주사제/좌제", "락티손에이취씨현탁액1%(히드로코르티손)", False),
        ("정제/캡슐/좌제", "판피린타임이부코프시럽", False),
        ("정제/일반액상분무제/흡입제", "이소바이드액(이소소르비드액)", False),
        ("가글제", "더모메디큐액", False),
        (
            "일반현탁분무제/정량현탁분무제/일반액상분무제",
            "에너제어흡입용캡슐150/50/160마이크로그램",
            False,
        ),
        ("정제", "케노펜플라스타(케토프로펜)", False),
        ("용액주사제", "토브라점안액(토브라마이신)", False),
        (None, "토브라점안액(토브라마이신)", True),
    ],
)
def test_may_cover(form_name: str | None, item_name: str, expected: bool) -> None:
    assert may_cover(form_name, item_name) is expected


@pytest.mark.parametrize(
    ("name", "form"),
    [
        ("유나잘탄정5/160밀리그램", DosageForm.TABLET),
        ("모아비액티브정", DosageForm.TABLET),
        ("나잘렌시럽(케토티펜푸마르산염)", DosageForm.ORAL_LIQUID),
        ("시네프린나잘액0.5%(페닐레프린염산염)", DosageForm.SPRAY),
        ("나리스타에스점비액", DosageForm.SPRAY),
        ("와이에스알파정1마이크로그램(알파칼시돌)", DosageForm.TABLET),
        ("에스알파플러스정", DosageForm.TABLET),
        ("알엠에스알기닌액(L-아스파르트산-L-아르기닌수화물)", DosageForm.ORAL_LIQUID),
        ("리포에스알정(티옥트산)", DosageForm.ER_TABLET),
        (
            "가모텍에스알서방정15밀리그램(모사프리드시트르산염수화물)",
            DosageForm.ER_TABLET,
        ),
        ("디트로딘에스알캡슐4밀리그램(톨터로딘-L-타르타르산염)", DosageForm.ER_CAPSULE),
    ],
)
def test_form_words_inside_brand_names(name: str, form: DosageForm) -> None:
    assert read_form(name) is form


# --- 서비스 전체 ---
PREGNANCY = CautionRule(
    "PREGNANCY",
    IBUPROFEN.code,
    form_name="정제",
    prohibit_content="임부에 대한 안전성 미확립.",
    remark="경구",
)
ELDERLY = CautionRule("ELDERLY", IBUPROFEN.code)


@pytest.fixture
def check(monkeypatch: pytest.MonkeyPatch) -> Any:
    async def fake_graph(driver: Any, seqs: list[str]) -> ItemContraindicationResult:
        return ItemContraindicationResult()

    monkeypatch.setattr(
        safety_check_service, "find_contraindications_by_items", fake_graph
    )

    def run(profile: dict[str, Any], **body: Any) -> dict[str, Any]:
        reader = FakeReader(
            item("부루정200밀리그램(이부프로펜)", IBUPROFEN),
            cautions=(PREGNANCY, ELDERLY, age_rule(80, "GTE", code=IBUPROFEN.code)),
        )
        request = SafetyCheckRequest.model_validate(
            {"profile": profile, "candidateItemSeqs": [A], **body}
        )
        service = SafetyCheckService(reader, None)  # type: ignore[arg-type]
        data = asyncio.run(service.check(request))
        return data.model_dump(by_alias=True, mode="json")

    return run


def warning_types(data: dict[str, Any]) -> list[str]:
    return [w["warningType"] for w in data["results"][0]["warnings"]]


@pytest.mark.parametrize(
    ("profile", "body", "expected"),
    [
        ({"birthDate": "1990-01-01"}, {}, []),
        ({"birthDate": "1990-01-01", "isPregnant": True}, {}, ["PREGNANCY"]),
        ({"birthDate": "1954-03-02"}, {}, ["ELDERLY"]),
        ({"birthDate": "1940-03-02"}, {}, ["AGE", "ELDERLY"]),
        ({"birthDate": "1940-03-02"}, {"checks": ["CONTRAINDICATION"]}, []),
        ({}, {}, []),
    ],
)
def test_service_checks_only_what_applies(
    check: Any, profile: dict[str, Any], body: dict[str, Any], expected: list[str]
) -> None:
    data = check(profile, **body)
    assert warning_types(data) == expected
    assert data["hasWarning"] is bool(expected)


def test_pregnancy_response(check: Any) -> None:
    data = check({"birthDate": "1990-01-01", "isPregnant": True})
    assert data["results"][0]["warnings"] == [
        {
            "warningType": "PREGNANCY",
            "title": "임신 중 주의할 성분이 있어요",
            "message": "임신 중 주의가 필요한 성분이 있어요. 약사에게 꼭 확인하세요.",
            "relatedItemSeq": None,
            "relatedItemName": None,
            "ingredientNames": ["이부프로펜"],
            "evidence": {
                "sourceType": "DUR_INGREDIENT",
                "sourceName": "식약처 DUR 성분정보",
                "text": "이부프로펜: 임부에 대한 안전성 미확립. / 경구",
            },
        }
    ]
    assert data["uncheckedChecks"] == []


def test_load_cautions_maps_columns() -> None:
    row = ("AGE", "D1", ["D2"], "정제", 12, "YEAR", "LT", "12세 미만", "사유", None)
    rules = SafetyDataReader(FakePool([row])).load_cautions(["D1"])  # type: ignore[arg-type]
    assert (rules[0].mix_codes, rules[0].age_value) == (["D2"], 12)
    assert (rules[0].age_base_text, rules[0].prohibit_content) == ("12세 미만", "사유")
