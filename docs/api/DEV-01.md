# DEV-01

> 원본: 노션 'DEV-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/devices
기능명: 기기 계정 생성
담당자: jongil J
분류: 온보딩
상태: 시작전
인증: 불필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DEV-01 |
| 기능 | 기기 계정 생성 |
| Method | POST |
| URL | `/api/v1/devices` |
| 서버 | 메인 서버 (Spring Boot) |
| 사용 화면 | SCR-002 동의·기본 정보 |
| 호출 시점 | [동의하고 시작하기]를 누른 때, 브라우저에 기기 토큰이 없으면 먼저 호출 |
| 인증 | 불필요 |
| 관련 요구사항 | REQ-001 |
| 설명 | 회원가입 없이 기기 계정(`device_user`)을 만들고 기기 토큰을 발급한다. 토큰 원문은 응답에서 한 번만 돌려주고 서버에는 SHA-256 해시만 저장한다. 온보딩 중간에 앱을 닫았다 다시 열면 기존 토큰을 그대로 쓰고 이 API를 다시 부르지 않는다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| 없음 | - | - | - |

### Path Variable / Query Parameter

없음

### Request Body

없음

### Response Body

```json
{
  "success": true,
  "message": "시작할게요.",
  "data": {
    "deviceToken": "b3f1c9e2-...",
    "onboardingStep": 0
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| deviceToken | String | Y | 기기 토큰 원문. 프론트는 localStorage에 저장하고 모든 요청의 `X-Device-Token` 헤더에 붙임 |
| onboardingStep | Integer | Y | 온보딩 단계 (0) |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 201 Created | 계정 생성 | - | - |
| 500 Internal Server Error | 서버 오류 | - | 잠시 후 다시 시도해 주세요. |

### 확인 필요

- 기기 토큰 헤더 이름을 `X-Device-Token`으로 적었다. 인증 필터 담당(정종일)이 확정하면 전체 명세를 맞춘다.
