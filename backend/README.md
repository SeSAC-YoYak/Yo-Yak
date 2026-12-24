# Yo-약 메인 서버 (Spring Boot)

사용자·약·알림·보호자 API를 맡는 서버입니다. 프론트는 이 서버(`/api/v1`)만 부르고, AI 서버(`/ai/v1`)는 이 서버가 부릅니다.

버전과 환경변수의 원본은 [`docs/dev-environment.md`](../docs/dev-environment.md), 응답·오류 규칙은 [`docs/git-convention.md`](../docs/git-convention.md) 6.2·8.1입니다. 이 문서와 다르면 원본을 따르고 이 문서를 고쳐 주세요.

## 필요한 것

| 프로그램 | 버전 | 확인 |
| --- | --- | --- |
| Java | 21 | `java -version` |
| Docker Desktop | - | `docker version` |

Gradle은 설치하지 않습니다. 저장소에 들어 있는 `gradlew.bat`(Gradle 8.14.3)을 씁니다.

## 실행

```powershell
# 1) 📂 저장소 루트: DB 켜기 (처음이면 스키마·시드가 자동으로 들어감)
docker compose up -d postgres
docker compose ps                     # yoyak-postgres (healthy)

# 2) 📂 backend: .env 만들기 (처음 한 번)
cd backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env                          # DB_USERNAME, DB_PASSWORD (로컬 기본 yoyak / yoyak)

# 3) 📂 backend: 서버 켜기
.\gradlew.bat bootRun --args='--spring.profiles.active=local'
```

`Started YoyakApplication`이 나오면 켜진 것입니다. 끌 때는 `Ctrl + C`.

## 확인

| 주소 | 기대 결과 |
| --- | --- |
| http://localhost:8080/actuator/health | `{"status":"UP"}` |
| http://localhost:8080/swagger-ui.html | Swagger UI |
| http://localhost:8080/api/v1/xxx | 404 `{"success":false,"data":null,"message":"잠시 후 다시 시도해 주세요."}` |

## 환경변수 (`backend/.env`)

| 이름 | 필수 | 기본값 | 설명 |
| --- | --- | --- | --- |
| `DB_USERNAME` | ✅ | - | 루트 `.env`의 `POSTGRES_USER`와 같게 |
| `DB_PASSWORD` | ✅ | - | 루트 `.env`의 `POSTGRES_PASSWORD`와 같게 |
| `INTERNAL_API_KEY` | AI 호출 시 | (빈 값) | AI 서버와 같은 값. 팀장에게 따로 받음 |
| `DB_URL` | | `jdbc:postgresql://localhost:5432/yoyak` | |
| `AI_SERVER_URL` | | `http://localhost:8000` | |
| `CORS_ALLOWED_ORIGINS` | | `http://localhost:3000` | API를 부를 수 있는 프론트 주소. 여러 개면 쉼표. `http://127.0.0.1:3000`이나 휴대폰에서 PC IP(`http://PC_IP:3000`)로 접속하면 403이 나므로 그 주소도 추가 |
| `DDL_AUTO` | | `update` | 배포는 `validate` |
| `SPRING_PROFILES_ACTIVE` | | `local` | |

기본값이 있는 값은 `.env`에 `KEY=`처럼 빈 칸으로 적지 마세요. 빈 값이 기본값을 덮습니다.

## 테스트

```powershell
# 📂 backend (PostgreSQL이 켜져 있어야 함)
.\gradlew.bat test
```

## 알아 둘 로그

| 로그 | 뜻 |
| --- | --- |
| `AI 서버 호출 실패` / `AI 서버 연결 안 됨` | AI 서버가 꺼져 있음. 메인 서버는 정상으로 켜짐 |
| `Using generated security password` | Spring Security 기본 로그. 쓰이지 않음 (12/16 기기 토큰 필터 때 정리) |
| 한글이 `?쒕쾭`처럼 깨짐 | PowerShell 글자 방식 문제. 켜기 전에 `chcp 65001` |

## 폴더 구조

```
src/main/java/com/yoyak/
├─ YoyakApplication.java
├─ config/              보안 설정, app.* 설정 값
└─ common/
   ├─ response/         공통 응답 ApiResponse
   ├─ exception/        ErrorCode, BusinessException, 공통 오류 처리
   └─ client/           AI 서버 호출 (AiServerClient)
```

기능 코드는 도메인별 패키지(`device` `medication` `alarm` `guardian` `record` `health`)에 둡니다.
