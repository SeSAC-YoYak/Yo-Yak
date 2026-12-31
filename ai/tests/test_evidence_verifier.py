"""GRD-02 문장별 근거 검증 (LlmVerifier). OpenAI 대신 가짜 parse_structured를 쓴다.

근거·약 이름은 시연용 가상 데이터다 (실제 처방 정보 아님).
"""

from typing import Any

import pytest
from langgraph.runtime import Runtime

from app.core.config import DEFAULT_JUDGE_MODEL
from app.core.exceptions import DependencyUnavailableError
from app.graph.adapters import evidence_verifier
from app.graph.adapters.evidence_verifier import (
    VERIFY_TIMEOUT_SECONDS,
    LlmVerifier,
    SentenceVerdict,
)
from app.graph.adapters.llm import load_prompt
from app.graph.deps import ChatDeps
from app.graph.nodes.answer import verify_evidence
from app.graph.state import ChatState, Evidence
from app.schemas.chat import Intent, ResponseType, Source, Topic
from tests.chat_fake import make_deps, make_request

DOSAGE = Evidence(
    "SRC:102",
    "1회 1~2정씩 1일 3~4회 필요시 복용합니다. 1일 최대 8정을 초과하여 복용하지 마십시오.",
    Source(
        item_seq="202106092", item_name="타이레놀정500밀리그람", source_name="e약은요"
    ),
)
SIDE_EFFECT = Evidence(
    "SRC:202",
    "두통, 부종(붓기), 졸음이 나타날 수 있습니다.",
    Source(
        item_seq="200610660", item_name="노바스크정5밀리그람", source_name="e약은요"
    ),
)
RECORD = Evidence("REC:501", "오늘 타이레놀정500밀리그람 2정 복용 기록이 있어요.")


class ScriptedLlm:
    """문장마다 정해 둔 판단을 돌려주는 가짜 parse_structured. 넘긴 인자를 남긴다.

    값이 예외면 그 문장 호출에서 예외를 낸다.
    """

    def __init__(self, verdicts: dict[str, SentenceVerdict | Exception]) -> None:
        self.verdicts = verdicts
        self.calls: list[dict[str, Any]] = []

    async def parse_structured(self, **kwargs: Any) -> SentenceVerdict:
        self.calls.append(kwargs)
        sentence = kwargs["user_input"].removeprefix("[답변 문장]\n")
        verdict = self.verdicts[sentence]
        if isinstance(verdict, Exception):
            raise verdict
        return verdict


def supported(*ids: str) -> SentenceVerdict:
    return SentenceVerdict(reason="근거에 있음", supported=True, evidence_ids=list(ids))


def unsupported() -> SentenceVerdict:
    return SentenceVerdict(reason="근거에 없음", supported=False, evidence_ids=[])


@pytest.fixture
def use_llm(monkeypatch: pytest.MonkeyPatch):
    def install(verdicts: dict[str, SentenceVerdict | Exception]) -> ScriptedLlm:
        fake = ScriptedLlm(verdicts)
        monkeypatch.setattr(
            evidence_verifier, "parse_structured", fake.parse_structured
        )
        return fake

    return install


@pytest.mark.asyncio
async def test_keeps_paraphrased_sentence_and_removes_unsupported(use_llm) -> None:
    keep = "한 번에 1~2정씩 하루 3~4번 드시는 약이에요."
    drop = "하루 최대 10정까지 드실 수 있어요."
    use_llm({keep: supported("SRC:102"), drop: unsupported()})

    result = await LlmVerifier().verify(f"{keep} {drop}", [DOSAGE, SIDE_EFFECT], None)

    assert result.has_evidence is True
    assert result.verified_answer == keep
    assert result.evidence_ids == ("SRC:102",)
    assert result.removed_sentences == (drop,)
    assert result.blocked_phrases == ()


@pytest.mark.asyncio
async def test_asks_each_sentence_separately_with_drug_names_in_context(
    use_llm,
) -> None:
    first = "한 번에 1~2정씩 드시는 약이에요."
    second = "오늘 타이레놀정 2정을 드셨어요."
    fake = use_llm({first: supported("SRC:102"), second: supported("REC:501")})

    result = await LlmVerifier().verify(f"{first} {second}", [DOSAGE, RECORD], None)

    assert result.evidence_ids == ("SRC:102", "REC:501")
    assert [c["user_input"] for c in fake.calls] == [
        f"[답변 문장]\n{first}",
        f"[답변 문장]\n{second}",
    ]
    call = fake.calls[0]
    assert call["instructions"] == load_prompt("verify_evidence")
    assert call["schema"] is SentenceVerdict
    assert call["timeout"] == VERIFY_TIMEOUT_SECONDS
    assert call["temperature"] == 0
    # gpt-6-luna는 reasoning effort가 none일 때만 temperature=0을 받는다
    assert call["reasoning_effort"] == "none"
    assert call["model"] == DEFAULT_JUDGE_MODEL == "gpt-6-luna"
    # 근거 원문에 약 이름이 없어도 다른 약 내용을 가려낼 수 있게 출처의 약 이름을 붙인다. 내 기록은 출처가 없다
    assert call["context"] == (
        "[근거]\n"
        f"- [SRC:102] (약: 타이레놀정500밀리그람) {DOSAGE.text}\n"
        f"- [REC:501] {RECORD.text}"
    )


@pytest.mark.asyncio
async def test_forbidden_phrase_is_removed_without_asking_llm(use_llm) -> None:
    keep = "한 번에 1~2정씩 드시는 약이에요."
    fake = use_llm({keep: supported("SRC:102")})

    result = await LlmVerifier().verify(f"{keep} 같이 먹어도 돼요.", [DOSAGE], None)

    assert result.verified_answer == keep
    assert result.blocked_phrases == ("먹어도 돼요",)
    assert result.removed_sentences == ("같이 먹어도 돼요.",)
    assert len(fake.calls) == 1


@pytest.mark.asyncio
async def test_unknown_evidence_id_counts_as_unsupported(use_llm) -> None:
    sentence = "한 번에 1~2정씩 드시는 약이에요."
    use_llm({sentence: supported("SRC:999")})

    result = await LlmVerifier().verify(sentence, [DOSAGE], None)

    assert result.has_evidence is False
    assert result.verified_answer == ""
    assert result.removed_sentences == (sentence,)


@pytest.mark.asyncio
async def test_exact_sentence_is_kept_without_asking_llm(use_llm) -> None:
    # 근거에 글자 그대로 있는 문장은 LLM이 뺄 수 있어서 묻지 않고 남긴다 (#114 리뷰)
    exact = "1일 최대 8정을 초과하여 복용하지 마십시오."
    judged = "두통이 나타날 수 있어요."
    fake = use_llm({exact: unsupported(), judged: supported("SRC:202")})

    result = await LlmVerifier().verify(
        f"{exact} {judged}", [DOSAGE, SIDE_EFFECT], None
    )

    assert result.verified_answer == f"{exact} {judged}"
    assert result.evidence_ids == ("SRC:102", "SRC:202")
    assert [c["user_input"] for c in fake.calls] == [f"[답변 문장]\n{judged}"]


@pytest.mark.asyncio
async def test_failed_sentence_is_removed_unless_exact(use_llm) -> None:
    # OpenAI가 실패한 문장은 빼고, 다른 문장은 LLM 판단을 쓴다
    paraphrased = "하루 8정을 넘기지 마세요."
    judged = "두통이 나타날 수 있어요."
    use_llm(
        {
            paraphrased: DependencyUnavailableError("openai"),
            judged: supported("SRC:202"),
        }
    )

    result = await LlmVerifier().verify(
        f"{paraphrased} {judged}", [DOSAGE, SIDE_EFFECT], None
    )

    assert result.verified_answer == judged
    assert result.evidence_ids == ("SRC:202",)
    assert result.removed_sentences == (paraphrased,)


@pytest.mark.asyncio
async def test_unexpected_error_is_not_hidden(use_llm) -> None:
    sentence = "한 번에 1~2정씩 드시는 약이에요."
    use_llm({sentence: RuntimeError("bug")})

    with pytest.raises(RuntimeError):
        await LlmVerifier().verify(sentence, [DOSAGE], None)


@pytest.mark.asyncio
async def test_no_evidence_removes_everything_without_asking_llm(use_llm) -> None:
    fake = use_llm({})

    result = await LlmVerifier().verify("두통에 쓰는 약이에요.", [], None)

    assert result.has_evidence is False
    assert result.removed_sentences == ("두통에 쓰는 약이에요.",)
    assert fake.calls == []


def test_default_deps_use_llm_verifier() -> None:
    assert isinstance(ChatDeps().verifier, LlmVerifier)


@pytest.mark.asyncio
async def test_graph_answers_no_evidence_when_every_sentence_is_removed(
    use_llm,
) -> None:
    sentence = "타이레놀정은 임신 중에도 안전해요."
    use_llm({sentence: unsupported()})
    state: ChatState = {
        "request": make_request(Topic.SYMPTOM, "임신 중에 먹어도 돼?"),
        "intent": Intent.SYMPTOM_INQUIRY,
        "evidence": [DOSAGE],
        "draft_answer": sentence,
    }

    result = await verify_evidence(
        state, Runtime(context=make_deps(verifier=LlmVerifier()))
    )

    assert result["response_type"] == ResponseType.NO_EVIDENCE
    assert sentence not in result["content"]


@pytest.mark.asyncio
async def test_reads_judge_model_and_temperature_from_settings(
    use_llm, monkeypatch: pytest.MonkeyPatch
) -> None:
    # OPENAI_JUDGE_* 설정을 바꾸면 위험 판정과 같은 값으로 바뀐다.
    # temperature·reasoning effort를 비우면(None) 공통 모듈이 보내지 않는다
    from tests.conftest import make_settings

    sentence = "한 번에 1~2정씩 드시는 약이에요."
    fake = use_llm({sentence: supported("SRC:102")})
    monkeypatch.setattr(
        evidence_verifier,
        "get_settings",
        lambda: make_settings(
            openai_judge_model="judge-test-model",
            openai_judge_temperature=None,
            openai_judge_reasoning_effort=None,
        ),
    )

    await LlmVerifier().verify(sentence, [DOSAGE], None)

    assert fake.calls[0]["model"] == "judge-test-model"
    assert fake.calls[0]["temperature"] is None
    assert fake.calls[0]["reasoning_effort"] is None
