# GRD-02

> 원본: 노션 'GRD-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: INTERNAL
URL: verifier.verify_evidence()
기능명: 답변 문장별 근거 검증
담당자: 김성은
분류: 내부
상태: 시작전
인증: -

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GRD-02 |
| 기능 | 답변 문장별 근거 검증 |
| 호출 방식 | INTERNAL — AI 서버 내부 함수 `verifier.verify_evidence()` (LangGraph 노드 `verify_evidence`) |
| 호출 주체 | 상담 그래프 (CHT-06, 김규리) — 답변 생성 직후 |
| 관련 요구사항 | NFR-005, NFR-006, NFR-011 |
| 설명 | 답변을 문장으로 나눠 각 문장이 검색·그래프 결과(근거) 안에 있는지 확인하고, 근거가 없는 문장은 뺀다. 남는 문장이 없으면 "확인된 정보가 없어요. 약사에게 확인해 주세요"(NO_EVIDENCE)를 돌려준다. 금지 표현("먹어도 돼요", "이 약 드세요")도 여기서 걸러낸다. |

### 입력

```python
verify_evidence(
    answer: str,                 # 생성된 답변
    evidence: list[Evidence],    # SRC-01 results(chunkId, content) + SAF-01/03 결과(evidence.text)
    user_context: dict | None    # 내 복약 기록 문장 근거 (오늘 복용량 등)
) -> VerifyResult
```

### 출력 (VerifyResult)

```json
{
  "hasEvidence": true,
  "verifiedAnswer": "지금 드시는 ○○정과 △△콜드정에는 같은 성분이 들어 있어요. 참고 정보이니 약사에게 확인하세요.",
  "sentences": [
    { "sentence": "지금 드시는 ○○정과 △△콜드정에는 같은 성분이 들어 있어요.", "supported": true, "evidenceIds": ["SAF:DUPLICATE_INGREDIENT:200000001"] }
  ],
  "removedSentences": [],
  "blockedPhrases": []
}
```

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| hasEvidence | Boolean | false면 상담은 NO_EVIDENCE로 답함 |
| verifiedAnswer | String | 근거 없는 문장을 뺀 답변. "약사 확인" 안내 문장은 고정 문구라 검증 제외 |
| sentences[] | Object[] | 문장별 근거 여부와 근거 ID (chunkId 또는 확인 결과 ID) |
| removedSentences | String[] | 빠진 문장 (RAGAS·Langfuse 기록용) |
| blockedPhrases | String[] | 걸러낸 금지 표현 |

### 확인 필요

- 문장 지원 판단 방식 (LLM 판정 vs 임베딩 유사도)과 기준값 — RAGAS 결과로 조정.
- 응답 시간 10초(NFR-007) 안에 들어가는지 김규리와 측정.
