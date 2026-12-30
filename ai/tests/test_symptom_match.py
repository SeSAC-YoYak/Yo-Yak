"""증상 표현 → 허가 효능 용어. 실제 매핑표(symptom_efficacy.csv)로 본다."""

import pytest

from app.graph.symptom_match import find_efficacy_terms, find_symptoms
from app.retrieval.query_expansion import load_symptom_map
from app.services.drug_name_normalizer import MAPPING_DIR


def first_terms(text: str) -> list[str]:
    return [symptom[0] for symptom in find_symptoms(text)]


def test_every_expression_in_table_finds_its_own_symptom() -> None:
    symptom_map = load_symptom_map(MAPPING_DIR / "symptom_efficacy.csv")

    missed = [e for e, terms in symptom_map.items() if terms not in find_symptoms(e)]

    assert missed == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # 어미·조사·사이에 낀 말이 표와 달라도 찾는다
        ("머리가 너무 아픈데 어떡해?", ["두통"]),
        ("머리가 좀 지끈지끈해", ["두통"]),
        ("무릎이 걸을 때만 좀 아파", ["관절통"]),
        ("며칠째 잠이 잘 안 와요", ["불면"]),
        ("팔에 조금 가려움 생겼는데", ["가려움"]),
        ("머리가 무겁고 띵해", ["두통"]),
        ("벌레한테 물렸어", ["벌레물린"]),
        # 증상이 여럿이면 말한 순서대로
        ("머리가 아픈데 열도 조금 있는 것 같아", ["두통", "발열"]),
        ("머리가 가렵고 목이 아파", ["가려움", "인후통"]),
        # 더 긴 표현 하나로 본다
        ("생리 때 배가 아파", ["월경통"]),
        ("손발이 저려", ["수족저림"]),
        # 먹고 있는 약 이름은 증상이 아니다
        ("감기약 먹는 중인데 두통약 뭐 있어?", ["두통"]),
        # '안 나'(기침은 안 나)와 달리 낫지 않는다는 말은 증상이 있는 것이다
        ("두통이 안 나아", ["두통"]),
        ("기침이 안 나았어요", ["기침"]),
        ("감기가 안 나으면 어떡해", ["감기"]),
        ("두통이 없어지지 않아", ["두통"]),
    ],
)
def test_finds_symptoms_in_spoken_sentences(text: str, expected: list[str]) -> None:
    assert first_terms(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "손목이 뻐근한데",  # 매핑표에 없는 증상
        "머리는 안 아파",
        "두통은 없는데",
        "기침은 안 나",
        "약 먹으면 잠이 와",  # '잠이 안 와'의 반대
        "이 약 때문에 아파",  # '이(치아) 아파'가 아니다
        "구멍 난 봉투에 있던 약",  # '멍'이 아니다
        "머리가 멍해",
        "콧물은 안 나와",
        "두통은 없어졌어",
    ],
)
def test_does_not_find_symptom(text: str) -> None:
    assert find_symptoms(text) == []


def test_negated_symptom_is_skipped_but_the_other_is_kept() -> None:
    assert first_terms("머리는 안 아픈데 배가 아파") == ["위통"]


def test_efficacy_terms_ignore_spacing_and_do_not_mix_similar_terms() -> None:
    assert find_efficacy_terms("코 막힘, 콧물에 사용합니다.") == {"코막힘", "콧물"}
    # 안약의 '눈의 가려움'은 피부 '가려움'이 아니고, '편두통'만 적힌 약은 '두통'이 아니다
    assert find_efficacy_terms("눈의 가려움에 사용합니다.") == {"눈의 가려움"}
    assert find_efficacy_terms("편두통에 사용합니다.") == {"편두통"}
    # 관절에 쓰는 진통제를 위장 증상에 쓰는 약으로 보지 않는다
    assert find_efficacy_terms("견관절주위염, 요통에 사용합니다.") == {"요통"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # 다른 병 때문에 생긴 증상에만 쓰는 약은 그 증상에 쓰는 약으로 보지 않는다
        ("멀미에 의한 어지러움·구토·두통의 예방 및 완화", {"멀미"}),
        ("변비, 변비에 따른 복부팽만, 장내이상발효, 치질의 완화", {"변비"}),
        (
            "코감기, 알레르기성 비염 또는 부비동염에 의한 코막힘, 인후통, 머리무거움의 완화",
            {"코막힘", "알레르기성 비염"},
        ),
        ("피임, 이 약을 복용할 수 있는 여성의 중등도의 여드름 치료", set()),
        # 원인 표현 앞이나 다음 항목에 따로 적힌 증상은 남긴다
        ("두통, 치통, 멀미에 의한 구토", {"두통", "치통", "멀미"}),
        ("멀미에 의한 구역·구토 2) 구토", {"멀미", "구토"}),
        ("멀미에 의한 구역·구토", {"멀미"}),
        ("1. 멀미에 의한 구역·구토 2. 수술 후 구토", {"멀미"}),
        # 멀미가 다른 원인과 나열된 문장 (보나링에이정, 파비스염산메클리진정)
        ("1) 멀미·메니에르증후군·방사선숙취에 의한 구역·구토·어지러움", {"멀미"}),
        (
            "멀미·메니에르증후군·방사선숙취에 의한 구역·구토 2) 수술후 구역·구토",
            {"멀미"},
        ),
        ("멀미·방사선숙취에 의한 구역, 수술후 구역·구토에 사용합니다", {"멀미"}),
        # 수술후 바로 뒤에 적힌 구역·구토만 뺀다
        ("수술후 구역·구토, 두통", {"두통"}),
        ("수술 후 통증, 두통, 구토", {"두통", "구토"}),
        ("멀미에 의한 구역, 수술 후 통증, 두통", {"멀미", "두통"}),
        ("오심, 구토 증상의 완화", {"구토"}),
        ("멀미 또는 미로염, 메니에르증후군, 방사선 숙취에 의한 구역, 구토", {"멀미"}),
        ("미로염·메니에르증후군·방사선 숙취에 따르는 구역, 구토", set()),
        # 멀미가 원인이 아니라 따로 적힌 효능이면 그대로 둔다
        ("멀미, 두통, 감기로 인한 발열, 구토", {"멀미", "두통", "발열", "구토"}),
        ("멀미에 의한 두통에 사용합니다. 두통에도 사용합니다.", {"멀미", "두통"}),
        ("멀미에 의한 구역.구토.두통의 예방", {"멀미"}),
        # 물어본 증상에 써도 되는 표현은 그대로 둔다
        ("여드름 치료에 사용합니다.", {"여드름"}),
        ("치질에 사용합니다.", {"치질"}),
    ],
)
def test_efficacy_terms_skip_symptoms_of_another_cause(
    text: str, expected: set[str]
) -> None:
    excluded = {"두통", "구토", "복부팽만", "장내 이상발효", "치질", "인후통"}
    excluded |= {"머리무거움", "여드름"}
    found = find_efficacy_terms(text)
    assert expected <= found
    assert not found & (excluded - expected)
