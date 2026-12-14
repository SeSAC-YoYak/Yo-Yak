# SYS-01

> 원본: 노션 'SYS-01' 페이지 · 2026-12-11 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /ai/v1/health
기능명: AI 서버 상태 확인
담당자: 유지수
분류: 시스템
상태: 작성완료
인증: 불필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | SYS-01 |
| 기능 | AI 서버 상태 확인 (헬스 체크) |
| Method | GET |
| URL | `/ai/v1/health` |
| 서버 | AI 서버 (FastAPI) |
| 호출 주체 | 메인 서버 연결 확인, Docker Compose healthcheck, 개발 환경 체크리스트 |
| 인증 | 불필요 (내부 네트워크에서만 열림) |
| 관련 요구사항 | NFR-014 |
| 설명 | AI 서버가 떠 있는지와 PostgreSQL·Neo4j 연결 상태를 돌려준다. OpenAI는 비용이 들어 호출하지 않고 키 설정 여부만 확인한다. 메인 서버는 Spring Actuator 기본 경로(`/actuator/health`)를 쓴다. |

### Request

없음

### Response Body

```json
{
  "success": true,
  "message": "정상이에요.",
  "data": {
    "status": "UP",
    "components": {
      "postgres": "UP",
      "neo4j": "UP",
      "openaiKey": "CONFIGURED"
    },
    "version": "0.1.0"
  }
}
```

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| status | String | `UP` / `DOWN` (하나라도 DOWN이면 DOWN) |
| components.postgres / neo4j | String | `UP` / `DOWN` |
| components.openaiKey | String | `CONFIGURED` / `MISSING` (키 값은 돌려주지 않음) |
| version | String | 배포 버전 |

### Status Code

| 상태 코드 | 상황 |
| --- | --- |
| 200 OK | status UP |
| 503 Service Unavailable | status DOWN (같은 본문에 어떤 구성요소가 DOWN인지 표시) |
