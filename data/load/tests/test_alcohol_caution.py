import csv

import pytest

import extract_alcohol_caution as extract
from alcohol_caution import (
    AVOID,
    AVOID_HEAVY,
    DAILY,
    DISEASE,
    DRINKER,
    EFFECT,
    KINDS,
    NO_EFFECT,
    NOT_DRINKING,
    SIDE_EFFECT,
    TITLE,
    classify,
    find_sentences,
    has_content,
    sentence_id,
    split_sentences,
)

DO_NOT_TAKE = "2. 다음과 같은 사람은 이 약을 복용하지 말 것"


# 문장은 모두 허가 주의사항·e약은요의 원문이다
@pytest.mark.parametrize(("sentence", "heading", "kind"), [
    ("3) 복용시에는 음주하지 말 것.", "", AVOID),
    ("그러나 이 약 투여 시 알코올의 섭취는 권고되지 않는다.", "", AVOID),
    ("4) 이 약을 복용하는 동안 알코올 음료를 마시지 말 것.", "", AVOID),
    ("음주 및 알코올이 포함되어 있는 약물의 복용을 피해야 한다.", "", AVOID),
    ("알코올 음료를 마시는 경우", "3. 이 약을 복용하는 동안 다음의 행위를 하지 말 것.", AVOID),
    ("따라서 이 약을 투여하는 동안 급성 또는 만성적인 알코올의 과량섭취는 피해야 한다.", "", AVOID_HEAVY),
    ("매일 세잔 이상 정기적 음주자가 이 약 또는 다른 해열진통제를 복용할 때는 의사 또는 약사와 상의하십시오.", "", DAILY),
    ("9) 알코올을 복용한 사람", DO_NOT_TAKE, DRINKER),
    ("(5) 간질환의 병력 또는 상당량의 알코올을 섭취하는 경우", "", DRINKER),
    ("6) 음주 환자", "3. 다음 환자에는 신중히 투여할 것", DRINKER),
    ("프레가발린은 에탄올 및 로라제팜의 효과를 증강시킬 수 있다.", "", EFFECT),
    ("알코올은 젖산 대사에 대해 메트포르민이 미치는 영향을 증대시킨다고 알려져 있다.", "", EFFECT),
    ("바르비탈계 약물, 삼환계 항우울제 및 알코올, 당뇨약, 스테로이드제 등 다른 약물을 투여 받고 있는 사람은 의사 또는 약사와 상의하십시오.", "", EFFECT),
    ("2) 항정신성 약물 복용시에는 이 약과 알코올성 음료 또는 알코올을 포함하는 약물과는 같이 복용하지 않는다.", "", AVOID),
    ("이 약을 투여받는 동안 알코올을 섭취하지 않아야 한다.", "", AVOID),
    ("라세미체(광학이성질체)가 알코올의 영향을 증가시키지 않을 것으로 보여지나(0.5 g/L 혈액 수준), 알코올 또는 기타 CNS 억제제를 병용 투여하면 경계심이 추가로 감소될 수 있다.", "", EFFECT),
])
def test_extracts_drinking_cautions(sentence, heading, kind):
    assert classify(sentence, heading) == (kind, "")


@pytest.mark.parametrize(("sentence", "reason"), [
    ("1) 알코올 중독자 또는 간질환의 병력이 있는 환자", DISEASE),
    ("- 알코올 남용", DISEASE),
    ("3) 간부전 : 아토르바스타틴의 혈장농도는 만성 알콜성간질환(Child-Pugh Class B) 환자의 경우 현저하게 증가하였다.", DISEASE),
    ("(3) 에탄올 (알코올): 10 mg 암로디핀의 단회 및 반복투여시 에탄올의 약동학에 유의적인 변화가 없었다.", NO_EFFECT),
    ("알코올과의 상호작용에 대한 자료는 없다.", NO_EFFECT),
    ("드물게: 낯선 느낌, 무기력, 알코올 불내성, 숙취효과", SIDE_EFFECT),
    ("이 약은 벤질알코올을 함유하고 있으므로 신생아에게 투여하지 않는다.", NOT_DRINKING),
    ("4) 접종 부위는 보통 상완외측으로 하고 에탄올 또는 요오드팅크로 소독한다.", NOT_DRINKING),
    ("2) 알코올 함량을 고려하여 처치할것", NOT_DRINKING),
    ("이 약과 아미반타맙 병용요법을 시작할 때, 피부 이상반응 위험을 줄이기 위해 무알콜 피부연화크림을 바른다.", NOT_DRINKING),
    ("경구투여 약물(항간질약 등), 알코올에는 잘 녹고, 물에는 상대적으로 용해도가 낮은 약과 함께 복용하지 마십시오.", NOT_DRINKING),
])
def test_leaves_out_other_alcohol_sentences(sentence, reason):
    assert classify(sentence) == (None, reason)


@pytest.mark.parametrize("text", [
    "필요한 경우 외과적 절제술을 시행하여야 한다.", "부종(입술, 혀)이 나타날 수 있다.", "정맥주사한다.", "다음주기 투여를 계속해서는 안 된다.",
])
def test_ignores_words_that_only_look_alike(text):
    assert find_sentences(text) == []


def test_keeps_original_sentence_and_heading():
    text = f"{DO_NOT_TAKE}\n1) 이 약에 과민증 환자\n9) 알코올을 복용한 사람\n\n3. 다음과 같은 사람은 상의할 것"
    [found] = find_sentences(text)
    assert (found.sentence, found.heading, found.kind) == ("9) 알코올을 복용한 사람", DO_NOT_TAKE, DRINKER)


def test_leaves_out_title_but_keeps_its_explanation():
    text = "5. 일반적 주의\n10) 알코올 섭취\n알코올은 젖산 대사에 대해 메트포르민이 미치는 영향을 증대시킨다고 알려져 있다."
    title, explanation = find_sentences(text)
    assert (title.kind, title.reason) == (None, TITLE)
    assert (explanation.kind, explanation.heading) == (EFFECT, "5. 일반적 주의 > 10) 알코올 섭취")


def test_does_not_split_inside_parentheses():
    line = "10) 간 기능장애(투여를 피해야 한다.), 과도한 알코올 섭취자, 탈수증 환자"
    assert split_sentences(line) == [line]
    assert split_sentences("음주하지 말 것. 이러한 사람은 상의한다.") == ["음주하지 말 것.", "이러한 사람은 상의한다."]


def test_same_sentence_ignores_numbering_but_list_items_keep_heading():
    assert sentence_id("3) 복용시에는 음주하지 말 것.") == sentence_id("4) 복용 시에는 음주하지 말 것")
    assert sentence_id("9) 알코올을 복용한 사람", DO_NOT_TAKE) != sentence_id("9) 알코올을 복용한 사람", "3. 의사와 상의할 것")


@pytest.mark.parametrize("text", [None, "", "없음", "<삭제>\n※ 제출된 임상시험 결과가 유효성을 입증하지 못함", "★ 사용상의 주의사항 중 “경고”항에 다음 사항을 신설 또는 추가할 것."])
def test_text_without_cautions_is_not_checked(text):
    assert not has_content(text)


@pytest.mark.parametrize("text", [
    "1. 다음 환자에는 투여하지 말 것.\n이 약에 과민증 환자", "1. 본품 자체를 주사하지 마십시오.\n□ 변경지시 대상품목 : 앰플주사제 전품목",
])
def test_text_without_alcohol_is_still_checked(text):
    assert has_content(text)


def drug(item_seq: str, text: str, is_otc: bool = True) -> extract.DrugResult:
    return extract.DrugResult(item_seq, f"약{item_seq}", is_otc, True, [("NB_DOC", f) for f in find_sentences(text)])


def test_rows_group_drugs_and_put_demo_first():
    drugs = [drug("1", "3) 복용시에는 음주하지 말 것."), drug("2", "4) 복용 시에는 음주하지 말 것.", False), drug("3", f"{DO_NOT_TAKE}\n9) 알코올을 복용한 사람")]
    rows = extract.make_rows(extract.group_sentences(drugs), {}, demo={"3"})
    assert [r["drug_count"] for r in rows] == [1, 2]
    assert rows[0]["demo_items"] == "약3(3)"
    assert (rows[1]["otc_count"], rows[1]["sentence"], rows[1]["source_fields"]) == (1, "3) 복용시에는 음주하지 말 것.", "NB_DOC 2")
    assert {r["review_status"] for r in rows} == {extract.PENDING}


def test_review_result_survives_rerun(tmp_path):
    groups = extract.group_sentences([drug("1", "복용시에는 음주하지 말 것.")])
    key = next(iter(groups))
    path = tmp_path / "review.csv"
    extract.write_csv(path, extract.make_rows(groups, {key: (extract.APPROVED, "확인")}, set()))
    assert extract.read_reviews(path) == {key: (extract.APPROVED, "확인")}


def test_unknown_review_status_is_an_error(tmp_path):
    path = tmp_path / "review.csv"
    extract.write_csv(path, [dict.fromkeys(extract.FIELDS, "") | {"review_status": "approved"}])
    with pytest.raises(ValueError, match="review_status"):
        extract.read_reviews(path)


def test_committed_table_matches_rules():
    """검수표의 문장이 지금 규칙으로도 뽑히고 sentence_id가 같은지 본다."""
    with extract.CSV_PATH.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows
    assert [r["sentence_id"] for r in rows if sentence_id(r["sentence"], r["heading"]) != r["sentence_id"]] == []
    assert {r["kind"] for r in rows} <= set(KINDS)
    assert [r["sentence_id"] for r in rows if classify(r["sentence"], r["heading"])[0] != r["kind"]] == []
