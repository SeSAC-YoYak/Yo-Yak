"""상담 도구의 입출력 형식: 모델에 보낼 형식, 입력 확인, 확인하지 못한 약 안내"""

import json
import logging

import pytest
from openai import pydantic_function_tool

from app.graph.adapters.base import SafetyCheckOutcome
from app.graph.messages import UNCHECKED_CHECK_LABELS, UNKNOWN_DRUG_NAME
from app.graph.routing import is_intent_allowed
from app.graph.state import Evidence
from app.graph.tools import (
    TOOL_INPUTS,
    TOOL_INTENTS,
    CheckCombination,
    GuideKind,
    ProposeAction,
    ReplyGuide,
    SaidDrug,
    ToolName,
    ToolResult,
    ToolStatus,
    find_intent,
    parse_tool_input,
    to_model_output,
    to_notices,
)
from app.schemas.chat import ActionType, Intent, ResponseType, Topic
from app.schemas.safety_check import (
    NoticeType,
    SafetyCheckType,
    SafetyNotice,
    UncheckedItem,
    UncheckedReason,
)

CURRENT_SEQ = "200000001"
NEW_SEQ = "200000004"
ITEM_NAMES = {CURRENT_SEQ: "○○정", NEW_SEQ: "◇◇콜드시럽"}
EVIDENCE = Evidence(f"SAF:DUPLICATE_INGREDIENT:{NEW_SEQ}:0", "같은 성분이 있어요.")


def unchecked(item_seq: str) -> UncheckedItem:
    return UncheckedItem(item_seq=item_seq, reason=UncheckedReason.NO_INGREDIENT_DATA)


# ---------------------------------------------------------------- 도구 입력


@pytest.mark.parametrize("name", ToolName)
def test_definition_is_strict_and_has_description(name: ToolName) -> None:
    function = pydantic_function_tool(TOOL_INPUTS[name], name=name.value)["function"]

    assert function["name"] == name.value
    assert function["description"]
    parameters = function["parameters"]
    assert parameters["additionalProperties"] is False
    assert parameters["required"] == list(parameters["properties"])
    assert all(p.get("description") for p in parameters["properties"].values())


@pytest.mark.parametrize("name", ToolName)
def test_model_cannot_fill_codes(name: ToolName) -> None:
    schema = json.dumps(TOOL_INPUTS[name].model_json_schema()).lower()

    for code in ("item_seq", "itemseq", "medication_id", "medicationid"):
        assert code not in schema


def test_parse_reads_valid_input() -> None:
    arguments = '{"drugs": [{"name": "감기약", "is_product_name": false}]}'

    assert parse_tool_input("check_combination", arguments) == CheckCombination(
        drugs=[SaidDrug(name="감기약", is_product_name=False)]
    )


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("delete_medication", "{}"),
        ("check_combination", "{}"),
        ("check_combination", '{"drugs": ["비밀약"]}'),
        ("check_combination", '{"drugs": [], "item_seq": "비밀약"}'),
        ("check_combination", "비밀약"),
    ],
)
def test_parse_rejects_wrong_input_without_logging_it(
    name: str, arguments: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        assert parse_tool_input(name, arguments) is None

    assert "도구 입력 형식 오류" in caplog.text
    assert "비밀약" not in caplog.text


def test_every_tool_has_intent() -> None:
    decided_by_value = {ProposeAction, ReplyGuide}
    assert set(TOOL_INTENTS) == set(TOOL_INPUTS.values()) - decided_by_value

    for action in ActionType:
        proposed = ProposeAction(action_type=action, drugs=[])
        assert find_intent(proposed) == Intent(action.value)
    for kind in GuideKind:
        assert find_intent(ReplyGuide(kind=kind)) == Intent(kind.value)


def test_off_topic_can_be_found_from_tool() -> None:
    """정책정의서 4번 (12/28 유지 확인): 고른 주제와 다른 질문이면 맞는 주제로 안내한다"""
    record = find_intent(ProposeAction(action_type=ActionType.RECORD_DOSE, drugs=[]))

    assert is_intent_allowed(Topic.RECORD_DOSE, record)
    assert not is_intent_allowed(Topic.COMBINATION, record)


# ---------------------------------------------------------------- 도구 출력


def test_from_evidence_decides_status() -> None:
    assert ToolResult.from_evidence([EVIDENCE]).status == ToolStatus.FOUND
    empty = ToolResult.from_evidence([], notices=["안내"])
    assert empty.status == ToolStatus.NO_EVIDENCE
    assert empty.notices == ("안내",)
    assert empty.response_type is None


@pytest.mark.parametrize(
    ("status", "response_type"),
    [
        (ToolStatus.ASK_USER, ResponseType.ANSWER),
        (ToolStatus.GUIDED, ResponseType.ANSWER),
        (ToolStatus.REFUSED, ResponseType.REFUSAL),
        (ToolStatus.PROPOSED, ResponseType.ACTION_CARD),
    ],
)
def test_finished_status_needs_reply(
    status: ToolStatus, response_type: ResponseType
) -> None:
    assert ToolResult(status, reply="안내").response_type == response_type
    with pytest.raises(ValueError):
        ToolResult(status)


def test_unfinished_status_cannot_have_reply() -> None:
    with pytest.raises(ValueError):
        ToolResult(ToolStatus.FOUND, (EVIDENCE,), reply="안내")


def test_model_sees_evidence_but_not_notice_text() -> None:
    result = ToolResult.from_evidence([EVIDENCE], notices=["수유 중 주의 안내"])

    assert to_model_output(result) == (
        "[상태] FOUND\n"
        "[따로 붙는 안내] 있음\n"
        f'<근거 id="{EVIDENCE.evidence_id}">같은 성분이 있어요.</근거>'
    )


# ---------------------------------------------------------------- 확인하지 못한 약·항목


def test_every_check_has_label() -> None:
    assert set(UNCHECKED_CHECK_LABELS) == set(SafetyCheckType)


def test_all_checked_has_no_notice() -> None:
    assert to_notices(SafetyCheckOutcome(), ITEM_NAMES) == ()


def test_unchecked_drugs_and_checks_are_told() -> None:
    """먹는 약을 확인하지 못한 것도 알린다. SAF-01 notices는 고치지 않고 그대로 쓴다"""
    partial = SafetyNotice(
        notice_type=NoticeType.PARTIALLY_CHECKED,
        message="일부 성분(△△)은 함께 먹으면 안 되는 약이 있는지 확인하지 못했어요.",
    ).model_dump(by_alias=True)
    outcome = SafetyCheckOutcome(
        unchecked_items=(unchecked(NEW_SEQ), unchecked(CURRENT_SEQ)),
        notices=(partial, partial),
        unchecked_checks=("DISEASE", "LACTATION"),
    )

    assert to_notices(outcome, ITEM_NAMES) == (
        "안전 확인을 하지 못한 약이 있어요: ◇◇콜드시럽, ○○정. 약사에게 확인하세요.",
        partial["message"],
        "확인하지 못한 항목이 있어요: 질환 주의, 수유 중 주의. 약사에게 확인하세요.",
    )


def test_unknown_drug_does_not_show_code() -> None:
    outcome = SafetyCheckOutcome(unchecked_items=(unchecked("299999999"),))

    (notice,) = to_notices(outcome, ITEM_NAMES)

    assert UNKNOWN_DRUG_NAME in notice
    assert "299999999" not in notice
