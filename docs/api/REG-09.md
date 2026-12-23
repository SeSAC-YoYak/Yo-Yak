# REG-09

> 원본: 노션 'REG-09' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /ai/v1/prescriptions/recognize
기능명: 약봉투 사진 인식 (서버 간)
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-09 |
| 기능 | 약봉투 사진 인식 (서버 간) |
| Method | POST |
| URL | /ai/v1/prescriptions/recognize |
| 인증 | 서버 간 내부 인증 키 |
| 호출 주체 | Spring Boot (REG-01) |
| 처리 주체 | FastAPI (유지수) |
| 관련 요구사항 | 약봉투 인식 / NFR-001 / NFR-002 / NFR-008 |
| 설명 | Spring Boot에서 전달받은 약봉투 사진에서 약품명, 1회 복용량, 하루 복용 횟수, 복용 기간, 복용 시점 등을 추출한다. 이름 정규화 및 DB 대조(pg_trgm)를 통해 품목을 찾고 결과를 반환한다. 사진은 메모리에서만 처리하고 인식 후 버린다. OpenAI 호출 모듈(clients/)과 Structured Outputs를 사용한다. 임시 저장 및 draftId 생성은 Spring Boot(REG-01)에서 담당한다. |

### 입력

Content-Type: multipart/form-data

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| image | File | Y | 약 표 부분을 자르고 개인정보 가리기를 완료한 이미지. JPG·PNG, 10MB 이하, 1장 |

### 출력

```
{
  "dispensedDate": "2026-12-10",
  "medications": [
    {
      "tempId": "temp-1",
      "recognizedName": "아질렉트정",
      "nameStatus": "MATCHED",
      "itemSeq": "201309347",
      "itemName": "아질렉트정",
      "candidates": [],
      "doseAmount": 1,
      "doseUnit": "정",
      "dailyFrequency": 1,
      "totalDays": 30,
      "timings": []
    }
  ]
}
```

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| dispensedDate | String | 조제일(YYYY-MM-DD). 인식하지 못하면 null |
| medications[] | Object[] | 인식된 약품 목록 |
| tempId | String | 임시 약품 식별자 |
| recognizedName | String | 사진에서 읽은 약품명. 인식하지 못하면 null |
| nameStatus | String | MATCHED / CORRECTED / NOT_FOUND |
| itemSeq / itemName | String | DB 대조 결과. 제품을 확정하지 못하면 null |
| candidates[] | Object[] | 약품명 매칭 후보 목록 |
| doseAmount | Number | 1회 복용량. 인식하지 못하면 null |
| doseUnit | String | 복용량 단위. 인식하지 못하면 null |
| dailyFrequency | Integer | 하루 복용 횟수. 인식하지 못하면 null |
| totalDays | Integer | 총 복용 기간(일). 인식하지 못하면 null |
| timings[] | Object[] | 복용 시점 목록. 확인되지 않으면 빈 배열 |

※ candidates 및 timings의 하위 구조는 REG-01과 동일하게 적용한다.

### 인식 결과 처리

| 결과 | 처리 방식 |
| --- | --- |
| MATCHED | DB에서 일치하는 제품 확인 |
| CORRECTED | 이름 보정 후 제품 확인. 사용자 확인 필요 |
| NOT_FOUND | 제품 미확정. 후보 제공 또는 이름 검색 안내 |
| 일부 항목 인식 실패 | 인식된 정보 반환. 미인식 항목은 사용자가 수정 |
| 약품명 전체 인식 실패 | RECOGNITION_FAILED |
| AI 호출 실패·시간 초과 | AI_UNAVAILABLE |

### 상태 코드

| HTTP | errorCode | 설명 |
| --- | --- | --- |
| 200 | - | 전체 또는 일부 인식 성공 |
| 400 | INVALID_IMAGE | 이미지 형식·용량 오류 |
| 400 | RECOGNITION_FAILED | 약품명을 하나도 인식하지 못함 |
| 401 | INTERNAL_KEY_INVALID | 서버 간 인증 실패 |
| 503 | AI_UNAVAILABLE | AI 호출 실패·시간 초과 |

### 처리 시 유의사항

- 외부 AI 호출 전 개인정보 마스킹을 확인한다.
- 사진은 파일·S3·임시 폴더·로그에 저장하지 않는다.
- 인식 결과는 반환 전 마스킹을 다시 적용한다.
- 인식하지 못한 용량·횟수·기간·복용 시점을 임의로 생성하지 않는다.
- 약품명이나 함량이 불명확하면 품목을 임의로 확정하지 않는다.
- 약 상자 인식(REG-08)과 이름 정규화·DB 대조 로직을 공통으로 사용한다.

### 확인 필요

- REG-01과 응답 필드 및 하위 객체 구조 통일.
- OpenAI 호출 제한 시간은 20초다. 메인 서버(REG-01)는 AI 서버 호출 제한 시간을 25초로 둔다 (12/23, 실제 약봉투 사진 18장 측정에서 한 번 호출에 7.6~18.2초).
- 서버 간 인증 헤더명은 공통 인증 규칙에 따름.
