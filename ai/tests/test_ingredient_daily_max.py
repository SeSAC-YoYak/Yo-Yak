"""DRG-02 용량주의 원문 나누기와 이 약에 맞는 규칙 고르기. 원문은 실제 DUR 값이다."""

import pytest

from app.retrieval.drug_data import CapacityRule, IngredientRow
from app.services.dosage_form import DosageForm, read_form
from app.services.ingredient_daily_max import build_daily_max, parse_max_qty

APAP, TRAMADOL, METFORMIN, NAPROXEN = "D000147", "D000773", "D000718", "D000900"


def rule(
    code: str,
    text: str | None,
    form: str | None = "정제",
    mix: tuple[str, ...] = (),
    remark: str | None = None,
) -> CapacityRule:
    return CapacityRule(code, bool(mix), mix, form, text, remark)


def ingredient(name: str, dur_name: str, *codes: str) -> IngredientRow:
    return IngredientRow("M" + name, name, None, None, codes, (dur_name,))


APAP_COMMON = rule(
    APAP,
    "아세트아미노펜 4,000밀리그램",
    "고형제/반고형제/액제",
    remark="단일제·복합제 포함",
)
APAP_INGREDIENT = ingredient("아세트아미노펜", "아세트아미노펜", APAP)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("독세핀 6밀리그램", [("독세핀", 6, "mg", "DAY", None)]),
        ("설프로스톤 1,500마이크로그램", [("설프로스톤", 1.5, "mg", "DAY", None)]),
        ("450밀리그램", [("", 450, "mg", "DAY", None)]),
        (
            "페소테로딘푸마르산염 8mg밀리그램",
            [("페소테로딘푸마르산염", 8, "mg", "DAY", None)],
        ),
        (
            "코네스타트알파 8400아이.유",
            [("코네스타트알파", 8400, "아이유", "DAY", None)],
        ),
        (
            "둘라글루타이드 주1회 1.5밀리그램",
            [("둘라글루타이드", 1.5, "mg", "WEEK", None)],
        ),
        ("(고령자)멕사졸람 1.5밀리그램", [("멕사졸람", 1.5, "mg", "DAY", "고령자")]),
        (
            "플로르베타벤(18F) 360메가베크렐",
            [("플로르베타벤(18F)", 360, "메가베크렐", "DAY", None)],
        ),
        ("리오시구앗(미분화) 7.5밀리그램", [("리오시구앗", 7.5, "mg", "DAY", None)]),
        (
            "캅토프릴 100 밀리그램/히드로클로로티아지드 50밀리그램",
            [
                ("캅토프릴", 100, "mg", "DAY", None),
                ("히드로클로로티아지드", 50, "mg", "DAY", None),
            ],
        ),
    ],
)
def test_parse_max_qty(text: str, expected: list[tuple]) -> None:
    found = [
        (q.name, float(q.amount.value), q.amount.unit, q.period.value, q.condition)
        for q in parse_max_qty(text)
        if q.amount
    ]
    assert found == expected


@pytest.mark.parametrize(
    "text",
    [
        None,
        "(비고 참고)밀리그램",
        "톨밥탄 120 (비고참고)밀리그램",
        "680/38.4/21.2마이크로그램",
        "반코마이신 2(주사제의 경우 경구투여 시에 한함)그램",
        "'파파베린염산염/알프로스타딜/펜토라민메실산염' 해당 제형으로 1밀리리터",
    ],
)
def test_unreadable_quantity_has_no_amount(text: str | None) -> None:
    assert [q.amount for q in parse_max_qty(text)] == [None]


@pytest.mark.parametrize(
    ("name", "form"),
    [
        ("타이레놀정500밀리그람(아세트아미노펜)", DosageForm.TABLET),
        ("스로펜정(이부프로펜) 수출명:Korus Ibuprofen Tab.", DosageForm.TABLET),
        ("타이레놀8시간이알서방정(아세트아미노펜)", DosageForm.ER_TABLET),
        ("이글립틴아이알정50/850밀리그램", DosageForm.TABLET),
        ("리도펜연질캡슐(이부프로펜)", DosageForm.CAPSULE),
        ("래피탈질정(클로트리마졸)", DosageForm.VAGINAL),
        ("프라그민주10000IU/ml(달테파린나트륨)", DosageForm.INJECTION),
        ("코푸시럽", DosageForm.ORAL_LIQUID),
        ("엠빅스에스구강붕해필름50밀리그램", DosageForm.ORAL_FILM),
        ("뇌선", None),
    ],
)
def test_read_form(name: str, form: DosageForm | None) -> None:
    assert read_form(name) == form


def values(item_name: str, ingredients: list, rules: list) -> list[tuple]:
    return [
        (i.ingredient_name, i.max_amount, i.basis.value)
        for i in build_daily_max(item_name, ingredients, rules)
    ]


def test_only_rule_of_same_form() -> None:
    flecainide = ingredient("플레카이니드아세트산염", "플레카이니드", "D1")
    rules = [
        rule("D1", "플레카이니드아세트산염 400밀리그램", "정제"),
        rule("D1", "플레카이니드아세트산염 600밀리그램", "용액주사제/유화주사제"),
    ]
    name = "플레카이니드아세트산염"
    assert values("탐보코정", [flecainide], rules) == [(name, 400, "SALT")]
    assert values("탐보코주사", [flecainide], rules) == [(name, 600, "SALT")]
    # 제형을 모르면 값을 쓰지 않는다
    assert {v[1] for v in values("탐보코", [flecainide], rules)} == {None}


def test_extended_release_prefers_own_rule() -> None:
    metformin = ingredient("메트포르민염산염", "메트포르민", METFORMIN)
    rules = [
        rule(METFORMIN, "메트포르민염산염 2,550밀리그램", "나정/필름코팅정"),
        rule(METFORMIN, "메트포르민염산염 2,000밀리그램", "서방정/서방성필름코팅정"),
    ]
    assert values("가서방정", [metformin], rules)[0][1] == 2000
    assert values("가정", [metformin], rules)[0][1] == 2550
    # '나정'은 서방정을 포함하지 않지만 '정제'는 포함한다
    assert values("가서방정", [metformin], rules[:1]) == []
    generic = rule(METFORMIN, "메트포르민염산염 2,000밀리그램", "정제")
    assert values("가서방정", [metformin], [generic])[0][1] == 2000


def test_salt_names_choose_rule() -> None:
    rules = [
        rule(NAPROXEN, "나프록센나트륨 1350밀리그램"),
        rule(NAPROXEN, "나프록센 1250밀리그램"),
    ]
    base = ingredient("나프록센", "나프록센", NAPROXEN)
    sodium = ingredient("나프록센나트륨", "나프록센", NAPROXEN)
    assert values("가정", [base], rules) == [("나프록센", 1250, "ACTIVE")]
    assert values("가정", [sodium], rules) == [("나프록센나트륨", 1350, "SALT")]


def test_rule_for_other_salt_has_no_amount() -> None:
    other = ingredient("솔리페나신푸마르산염", "솔리페나신", "D1")
    rules = [rule("D1", "솔리페나신숙신산염 10밀리그램")]
    assert values("가정", [other], rules)[0][1] is None


def test_conflicting_values_have_no_amount() -> None:
    liraglutide = ingredient("리라글루티드", "리라글루티드", "D1")
    rules = [
        rule("D1", "리라글루티드 3밀리그램", "용액주사제"),
        rule("D1", "리라글루티드 1.8밀리그램", "용액주사제"),
    ]
    assert {v[1] for v in values("가주", [liraglutide], rules)} == {None}


# 이지롱내복액에 맞는 시럽 규칙 두 개. 디멘히드리네이트 값만 서로 다르다
EASYLONG = [
    ingredient("디멘히드리네이트", "디멘히드리네이트", "D001262"),
    ingredient("카페인무수물", "카페인", "D000852"),
    ingredient("피리독신염산염", "피리독신", "D000413"),
]
EASYLONG_RULES = [
    rule(
        "D001262",
        "디멘히드리네이트 150밀리그램/카페인무수물 60밀리그램/피리독신염산염 15밀리그램",
        "시럽/경구용액제",
        mix=("D001266", "D000413"),
    ),
    rule(
        "D001262",
        "디멘히드리네이트 120밀리그램",
        "시럽",
        mix=("D001266", "D000413"),
    ),
]


def test_conflicting_values_have_no_source_text() -> None:
    found = build_daily_max("이지롱내복액", EASYLONG, EASYLONG_RULES)
    text = EASYLONG_RULES[0].max_daily_qty
    assert [(i.ingredient_name, i.max_amount, i.max_daily_qty) for i in found] == [
        ("디멘히드리네이트", None, None),
        ("카페인무수물", 60, text),
        ("피리독신염산염", 15, text),
    ]


def test_unreadable_value_keeps_source_text() -> None:
    # 충돌이 아니라 숫자로 읽지 못한 것이면 원문은 그대로 준다
    tolvaptan = ingredient("톨밥탄", "톨밥탄", "D1")
    text = "톨밥탄 120 (비고참고)밀리그램"
    (found,) = build_daily_max("가정", [tolvaptan], [rule("D1", text)])
    assert (found.max_amount, found.max_daily_qty) == (None, text)


def test_combination_rule_is_split_by_ingredient_and_goes_first() -> None:
    tramadol = ingredient("트라마돌염산염", "트라마돌", TRAMADOL)
    mix = rule(
        APAP,
        "아세트아미노펜 2,600밀리그램/트라마돌염산염 300밀리그램",
        mix=(TRAMADOL,),
    )
    found = values("울트라셋정", [APAP_INGREDIENT, tramadol], [APAP_COMMON, mix])
    assert found == [
        ("아세트아미노펜", 2600, "ACTIVE"),
        ("트라마돌염산염", 300, "SALT"),
    ]


def test_misspelled_name_is_paired_when_only_one_is_left() -> None:
    amlodipine = ingredient("암로디핀베실산염", "암로디핀", "D1")
    olmesartan = ingredient("올메사르탄메독소밀", "올메사르탄메독소밀", "D2")
    mix = rule("D1", "암로디핀 10밀리그램/올메사탄메독소밀 40밀리그램", mix=("D2",))
    found = values("세비카정", [amlodipine, olmesartan], [mix])
    assert [v[1] for v in found] == [10, 40]


def test_single_rule_applies_to_combination_only_when_remark_says_so() -> None:
    caffeine = ingredient("카페인무수물", "카페인", "D9")
    single = rule("D9", "카페인 100밀리그램")
    found = values("게보린정", [APAP_INGREDIENT, caffeine], [APAP_COMMON, single])
    assert found == [("아세트아미노펜", 4000, "ACTIVE")]


def test_combination_rule_matches_anhydrous_caffeine() -> None:
    # 디멘정. 규칙의 카페인무수물은 D001266, 약의 카페인무수물은 카페인(D000852)으로 이어진다
    dimenhydrinate = ingredient("디멘히드리네이트", "디멘히드리네이트", "D001262")
    caffeine = ingredient("카페인무수물", "카페인", "D000852")
    mix = rule(
        "D001262",
        "디멘히드리네이트 75밀리그램/카페인무수물 90밀리그램",
        "필름코팅정",
        mix=("D001266",),
    )
    assert values("디멘정", [dimenhydrinate, caffeine], [mix]) == [
        ("디멘히드리네이트", 75, "ACTIVE"),
        ("카페인무수물", 90, "SALT"),
    ]
    assert values("디멘정", [dimenhydrinate], [mix]) == []


def test_bare_number_in_combination_is_not_assigned() -> None:
    a = ingredient("트리프롤리딘염산염", "트리프롤리딘", "D1")
    b = ingredient("슈도에페드린염산염", "슈도에페드린", "D2")
    found = values("가정", [a, b], [rule("D1", "10밀리그램", mix=("D2",))])
    assert found == [("트리프롤리딘염산염", None, "UNKNOWN")]


def test_combination_rule_needs_same_ingredients() -> None:
    unlinked = IngredientRow("M9", "모르는성분", None, None)
    mix = rule(
        APAP, "아세트아미노펜 2,600밀리그램/트라마돌염산염 300밀리그램", mix=(TRAMADOL,)
    )
    tramadol = ingredient("트라마돌염산염", "트라마돌", TRAMADOL)
    assert values("가정", [APAP_INGREDIENT, tramadol, unlinked], [mix]) == []


def test_text_with_more_ingredients_than_codes_is_ignored() -> None:
    levodopa = ingredient("레보도파", "레보도파", "D1")
    carbidopa = ingredient("카르비도파", "카르비도파", "D2")
    text = "레보도파 1,500밀리그램/카르비도파 375밀리그램/엔타카폰 2,000밀리그램"
    assert (
        values("퍼킨정", [levodopa, carbidopa], [rule("D1", text, mix=("D2",))]) == []
    )
