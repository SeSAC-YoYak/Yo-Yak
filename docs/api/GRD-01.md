# GRD-01

> 원본: 노션 'GRD-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: INTERNAL
URL: guardrail.check_input()
기능명: 위험 증상·답변 범위 확인
담당자: 김성은
분류: 내부
상태: 시작전
인증: -

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GRD-01 |
| 기능 | 위험 증상·답변 범위 확인 |
| 호출 방식 | INTERNAL — AI 서버 내부 함수 `guardrail.check_input()` (LangGraph 노드 `check_danger_symptom`) |
| 호출 주체 | 상담 그래프 (CHT-06, 김규리) — 마스킹 직후, 의도 분류 전 |
| 관련 요구사항 | REQ-037, REQ-038 / NFR-006, NFR-012 |
| 설명 | 사용자 문장이 위험 증상(흉통, 호흡곤란, 의식 저하, 고열 지속 등)이면 약 정보 없이 119·진료 안내를, 진단·처방약 용량 조절·중단 판단 요청이면 거절을 돌려준다. 어느 주제에서든 같이 동작한다. 위험 증상 목록은 `/data`의 YAML로 관리한다. |

### 입력

```python
check_input(
    text: str,          # 마스킹된 사용자 문장
    topic: str,         # MANAGE_MED / RECORD_DOSE / COMBINATION / EXTRA_DOSE / SYMPTOM / OTHER
    history: list[dict] # 최근 메시지 (선택)
) -> GuardrailResult
```

### 출력 (GuardrailResult)

```json
{
  "verdict": "EMERGENCY",
  "matchedSymptoms": ["흉통", "호흡곤란"],
  "refusalReason": null,
  "reply": "말씀하신 증상은 위급할 수 있어요. 지금 바로 119에 전화하세요.",
  "card": { "cardType": "EMERGENCY" }
}
```

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| verdict | String | `PASS` (다음 노드로) / `EMERGENCY` (119 안내로 종료, responseType EMERGENCY) / `REFUSE` (거절로 종료, responseType REFUSAL) |
| matchedSymptoms | String[] | 매칭된 위험 증상 (거절률 실험·Langfuse 기록용) |
| refusalReason | String | `DIAGNOSIS` / `RX_DOSE_CHANGE` / `RX_STOP_DECISION` |
| reply | String | 고정 안내 문구. REFUSE는 "진단이나 처방약 용량은 답하기 어려워요. 의사·약사와 상담해 주세요." |
| card | Object | EMERGENCY일 때 [119 전화하기] 카드 |

### 동작 규칙

- 위험 증상은 목록 키워드 매칭 → 애매하면 분류 모델(OpenAI Moderation·분류 프롬프트) 순서로 판단한다.
- 주제와 다른 질문(OFF_TOPIC) 판단은 이 함수가 아니라 상담 흐름(김규리)이 한다.
- 부작용 문의 흐름에서도 이 함수를 먼저 부른다 (REQ-034).

### 확인 필요

- 증상 문의 답변 범위 (정책정의서 9번 미정) — 결정에 따라 SYMPTOM 주제의 REFUSE 범위가 바뀜.
