# REG-08

> 원본: 노션 'REG-08' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: INTERNAL
URL: recognition.recognize_box()
기능명: 약 상자 사진 인식 (대화로 등록)
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-08 |
| 기능 | 약 상자 사진 인식 |
| 호출 방식 | INTERNAL — AI 서버 내부 함수 `recognition.recognize_box()` |
| 호출 주체 | 상담 그래프 (CHT-06, 김규리) — 메시지에 사진이 있을 때 |
| 관련 요구사항 | REQ-032 / NFR-002 |
| 설명 | 상담에서 올린 일반의약품 약 상자 사진에서 제품명을 읽고, REG-01과 같은 이름 정규화·DB 대조(pg_trgm)로 품목을 찾는다. 결과는 "○○ 맞나요?" 확인에 쓰고, 사용자가 확인하기 전에는 등록하지 않는다. 사진은 메모리에서만 다루고 인식 후 버리며, 파일·S3·임시 폴더에 쓰지 않는다. 인식 결과는 저장 전에 마스킹을 다시 적용한다. 약봉투 인식(REG-01)과 같은 OpenAI 호출 모듈(`clients/`)과 Structured Outputs를 쓴다. |

### 입력

```python
recognize_box(
    image: bytes,        # JPG·PNG, 10MB 이하, 1장
    content_type: str
) -> BoxRecognitionResult
```

### 출력 (BoxRecognitionResult)

```json
{
  "recognizedName": "타이레놀정 500mg",
  "nameStatus": "MATCHED",
  "itemSeq": "200000004",
  "itemName": "타이레놀정500밀리그램(아세트아미노펜)",
  "etcOtc": "OTC",
  "candidates": [
    { "itemSeq": "200000004", "itemName": "타이레놀정500밀리그램(아세트아미노펜)", "similarity": 0.93 }
  ]
}
```

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| recognizedName | String | 사진에서 읽은 제품명. 못 읽으면 null |
| nameStatus | String | `MATCHED` / `CORRECTED` (비슷한 이름으로 찾음) / `NOT_FOUND` ('확인 필요', 등록 불가) |
| itemSeq / itemName | String | 대조 결과. NOT_FOUND면 null |
| etcOtc | String | `OTC` / `ETC` |
| candidates[] | Object[] | 비슷한 이름 후보 (최대 3개) |

### 상담에서의 처리

| 결과 | 상담 답변 |
| --- | --- |
| MATCHED / CORRECTED | "○○ 맞나요?" → 확인 후 안전 확인(SAF-01) → 첫 복용 → 기간 → 요약 카드(REGISTER_MEDICATION) |
| NOT_FOUND 또는 recognizedName null | "약 이름을 읽지 못했어요. 이름으로 검색해 주세요." (RECOGNITION_FAILED 문구) |
| 인식 실패·시간 초과 | CHT-06이 AI_UNAVAILABLE로 응답 |

### 확인 필요

- (12/9 결정) 사진이 있는 상담 메시지는 20초까지 허용한다 (NFR-007).
- 약봉투(REG-01)는 약 표 부분만 잘라 올리기로 정했다(12/9). 상담의 약 상자 사진에도 자르기·미리보기를 둘지는 정해지지 않았다.
