import csv

import pytest

import extract_disease_caution as extract
from disease_caution import (
    AVOID,
    CONSULT,
    LACTATION,
    NO_ORDER,
    NOT_PATIENT,
    SIDE_EFFECT,
    find_cautions,
)

DO_NOT_TAKE = "2. 다음과 같은 사람은 이 약을 복용하지 말 것"
ASK_FIRST = "3. 다음과 같은 사람은 이 약을 복용하기 전에 의사, 치과의사, 약사와 상의할 것"
CAREFUL = "3. 다음 환자에는 신중히 투여할 것"


def kinds(text: str) -> dict[str, str]:
    return {f.code: f.kind for f in find_cautions(text) if f.kind}


# 문장은 모두 허가 주의사항·e약은요의 원문이다
@pytest.mark.parametrize(("heading", "sentence", "expected"), [
    (DO_NOT_TAKE, "3) 심한 간장애 환자", {"LIVER_DISEASE": AVOID}),
    (DO_NOT_TAKE, "5) 심한 신장(콩팥)장애 환자", {"KIDNEY_DISEASE": AVOID}),
    ("1. 다음과 같은 사람은 이 약을 복용(사용)하지 말 것", "2) 임부, 임신하고 있을 가능성이 있는 여성 및 수유부", {LACTATION: AVOID}),
    (ASK_FIRST, "8) 고혈압 등 심혈관계 질환 환자", {"HYPERTENSION": CONSULT, "HEART_DISEASE": CONSULT}),
    (ASK_FIRST, "10) 임부 또는 수유부", {LACTATION: CONSULT}),
    (CAREFUL, "3) 간장애, 신장애, 갑상샘질환, 당뇨병 등이 있는 사람, 허약자 또는 고열이 있는 사람",
     {"LIVER_DISEASE": CONSULT, "KIDNEY_DISEASE": CONSULT, "THYROID_DISEASE": CONSULT, "DIABETES": CONSULT}),
    ("5. 일반적 주의", "간장애 환자에게 이 약의 투여를 권장하지 않는다.", {"LIVER_DISEASE": CONSULT}),
    ("5. 일반적 주의", "중증의 간장애 환자는 이 약의 사용을 권장하지 않는다.", {"LIVER_DISEASE": CONSULT}),
    ("1. 경고", "이 약은 뇌병증의 위험이 있으므로, 중증의 간장애 환자에게 사용하여서는 안 된다.", {"LIVER_DISEASE": AVOID}),
    ("4. 일반적 주의", ("● 출혈 경향(예: 최근의 외상, 최근의 수술, 응고장애, 위장관 출혈이 현재 있거나 최근 있었던 경우)이 있는 환자, 외상 위험이 높은 환자, "
     "병리학적 출혈이 있는 환자, 두개내 출혈의 병력이 있는 환자 및 중증의 간장애가 있는 환자에서 이 약 투여는 금기이다."),
     {"CEREBROVASCULAR": AVOID, "LIVER_DISEASE": AVOID, "BLOOD_DISORDER": AVOID}),
    ("7. 임부 및 수유부에 대한 투여", "그러므로 수유부에게는 이 약을 사용하지 않도록 한다.", {LACTATION: AVOID}),
    ("5. 일반적 주의", "크레아티닌 청소율이 30ml/min 미만인 환자의 경우 이 약의 투약간격을 12시간 마다 2정을 초과하여 투약하지 않도록 한다.",
     {"KIDNEY_DISEASE": CONSULT}),
    ("4. 이상반응", "티카그렐러는 천식 또는 COPD 병력이 있는 환자에 투여시 주의하여야 한다.", {"ASTHMA": CONSULT}),
    ("4. 일반적 주의", "4) 이 약 복용 후 간질이 악화될 수 있으므로 간질환자 및 경련의 위험성이 있는 환자의 경우 주의해야 한다.", {"EPILEPSY": CONSULT}),
    ("3. 다음과 같은 사람은 복용 전에 의사, 약사와 상의할 것.", "5) 혈압이 높은 환자 또는 고령자(노인)", {"HYPERTENSION": CONSULT}),
    ("2.&nbsp;다음&nbsp;환자에는&nbsp;투여하지&nbsp;말&nbsp;것", "3) 중증의 간장애 환자", {"LIVER_DISEASE": AVOID}),
    ("6. 상호작용", "기존에 신기능 저하가 있던 환자는 급성 신부전을 일으킬 가능성이 있다.", {"KIDNEY_DISEASE": CONSULT}),
    ("4. 일반적 주의", "임상적 유의성은 불확실하나 간기능부전 징후가 있는 환자의 경우 주의하여 사용하여야 한다.", {"LIVER_DISEASE": CONSULT}),
])
def test_extracts_cautions_with_kind(heading, sentence, expected):
    assert kinds(f"{heading}\n{sentence}") == expected


def test_splits_diseases_listed_in_easy_drug_sentences():
    text = "신장애, 설사 환자는 이 약을 복용하지 마십시오.\n이 약을 복용하기 전에 신장애, 소화성궤양, 임부, 수유부, 고령자는 의사 또는 약사와 상의하십시오."
    assert [(f.code, f.kind) for f in find_cautions(text)] == [
        ("KIDNEY_DISEASE", AVOID), ("KIDNEY_DISEASE", CONSULT), ("GASTRITIS_ULCER", CONSULT), (LACTATION, CONSULT),
    ]


def test_listed_sentence_ending_with_do_not_take_is_avoid():
    found = find_cautions(
        "이 약 또는 다른 살리실산 제제에 과민증 환자, 소화성 궤양, 아스피린 천식 또는 경험자, 혈우병, 심한 간장애, 심한 신장애, 심한 심기능부전, 출혈경향, "
        "일주일 동안 메토트렉세이트 15밀리그람(15 mg/주) 이상의 용량을 병용 투여하는 환자, 임신 3기에 해당하는 임부는 복용하지 마십시오."
    )
    assert {f.code for f in found} == {"HEART_DISEASE", "KIDNEY_DISEASE", "LIVER_DISEASE", "GASTRITIS_ULCER", "ASTHMA", "BLOOD_DISORDER"}
    assert {f.kind for f in found} == {AVOID}


@pytest.mark.parametrize(("sentence", "kind"), [
    ("영아에 대한 모유수유의 유익성과 산모에 대한 치료의 유익성을 고려하여 모유수유를 중단할지 또는 프레가발린 투여를 중단할지 결정해야 한다.", CONSULT),
    ("수유의 이점과 이 약 투여의 이점에 대해 고려하여 수유를 중단하거나 이 약 투여를 중단해야 한다.", AVOID),
])
def test_choosing_between_breastfeeding_and_the_drug_is_consult(sentence, kind):
    assert kinds(f"7. 임부 및 수유부에 대한 투여\n{sentence}") == {LACTATION: kind}


@pytest.mark.parametrize(("heading", "sentence", "code", "reason"), [
    ("5. 일반적 주의", "간손상을 일으킬 수 있습니다.", "LIVER_DISEASE", NOT_PATIENT),
    ("5. 일반적 주의", "3) 이 약의 복용과 관련하여 간손상 징후(황달, 짙은 색 소변, 심한 상복부 통증, 식욕감퇴)가 나타나는 경우 즉시 복용을 중지한다.",
     "LIVER_DISEASE", NOT_PATIENT),
    ("9. 고령자에 대한 투여", "고령 환자의 경우 신기능이 저하되어 있을 수 있으므로 용량 감소가 필요한지 검토하여야 한다.", "KIDNEY_DISEASE", NOT_PATIENT),
    ("10. 특정 환자에서의 사용", "신기능 손상 환자에서 용량 조정은 필요하지 않다.", "KIDNEY_DISEASE", NO_ORDER),
    ("7. 임부 및 수유부에 대한 투여", "이 약이 인체의 모유로 분비되는 지에 대해서는 알려진 바 없다.", LACTATION, NO_ORDER),
    ("3. 이상반응", "2) 간장 : 간기능 이상", "LIVER_DISEASE", SIDE_EFFECT),
])
def test_leaves_out_sentences_that_are_not_cautions(heading, sentence, code, reason):
    assert [(f.kind, f.reason) for f in find_cautions(f"{heading}\n{sentence}") if f.code == code] == [(None, reason)]


@pytest.mark.parametrize("text", [
    "2) 정신질환 환자", "3) 전신장애 환자", "4) 항고혈압약을 복용하는 환자", "5) 폐동맥 고혈압 환자", "13) 부갑상선기능항진증 환자", "이 약을 복용하지 마십시오.", None,
])
def test_words_that_only_look_like_diseases_are_not_found(text):
    assert find_cautions(text) == []


def test_ignores_disease_without_history_but_keeps_the_other():
    text = "5. 일반적 주의\n7) 신부전 유무와 상관없이 심부전 환자에서 중증의 저혈압이나 신부전(주로 급성)을 일으킬 우려가 있으므로 주의한다."
    assert kinds(text) == {"HEART_DISEASE": CONSULT}


def test_joins_a_sentence_broken_by_line_wrap():
    found = [f for f in find_cautions(
        "5. 일반적 주의\n또한 이 약은 대부분 신장으로 배설되므로 중등도 이상의 신장애 환자에게 투여할 때에는\n용량을 줄이고 신중히 투여한다."
    ) if f.kind]
    assert [(f.code, f.kind, f.is_joined) for f in found] == [("KIDNEY_DISEASE", CONSULT, True)]


def drug(item_seq: str, text: str, efficacy: str = "") -> extract.DrugResult:
    return extract.DrugResult(item_seq, f"약{item_seq}", efficacy, True, [("NB_DOC", f) for f in find_cautions(text)])


def test_same_sentence_is_one_row_per_disease_and_keeps_its_review():
    text = f"{ASK_FIRST}\n8) 고혈압 등 심혈관계 질환 환자"
    groups = extract.group_cautions([drug("1", text, "고혈압"), drug("2", text.replace("8)", "9)"))])
    key = next(k for k in groups if k[1] == "HYPERTENSION")
    rows = extract.make_rows(groups, {key: ("APPROVED", "확인")}, demo={"2"})
    assert [(r["disease_code"], r["review_status"], r["review_note"], r["drug_count"], r["is_in_efficacy"]) for r in rows] == [
        ("HYPERTENSION", "APPROVED", "확인", 2, "Y"), ("HEART_DISEASE", "PENDING", "", 2, ""),
    ]


def test_lactation_has_no_disease_code():
    rows = extract.make_rows(extract.group_cautions([drug("1", f"{DO_NOT_TAKE}\n11) 수유부")]), {}, set())
    assert [(r["caution_type"], r["disease_code"], r["kind"]) for r in rows] == [("LACTATION", "", AVOID)]


def run_main(monkeypatch, path, text):
    monkeypatch.setattr(extract, "CSV_PATH", path)
    monkeypatch.setattr(extract, "demo_item_seqs", lambda: {"1"})
    monkeypatch.setattr(extract, "envelope_item_seqs", set)
    monkeypatch.setattr(extract, "read_drugs", lambda _: [drug("1", text)])
    monkeypatch.setattr("sys.argv", ["extract_disease_caution.py"])
    extract.main()


def test_does_not_save_when_a_reviewed_row_disappears(monkeypatch, tmp_path):
    path = tmp_path / "reviewed.csv"
    run_main(monkeypatch, path, f"{DO_NOT_TAKE}\n3) 심한 간장애 환자")
    path.write_text(path.read_text(encoding="utf-8").replace("PENDING", "APPROVED"), encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="1줄"):
        run_main(monkeypatch, path, f"{DO_NOT_TAKE}\n4) 녹내장 환자")
    assert path.read_text(encoding="utf-8") == before
    run_main(monkeypatch, path, f"{DO_NOT_TAKE}\n3) 심한 간장애 환자")
    assert path.read_text(encoding="utf-8") == before


def test_rejects_unknown_review_status(tmp_path):
    path = tmp_path / "reviewed.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, extract.FIELDS)
        writer.writeheader()
        writer.writerow({"sentence_id": "a", "review_status": "승인"})
    with pytest.raises(ValueError, match="review_status"):
        extract.read_reviews(path)
