---
name: yoyak-conventions
description: Yo-약(복약 관리) repo에서 코드를 쓰거나 고칠 때, 브랜치·커밋·PR을 만들 때, 코드 리뷰할 때 반드시 따르는 팀 규칙. backend(Spring)·ai(FastAPI)·frontend(Next.js)·data 어느 폴더든 작업 전에 읽는다.
---

# Yo-약 팀 규칙

노션 'Git 규칙 / 코드 컨벤션'(12/9 기준) 요약이다. 정책정의서·요구사항 정의서와 다르게 동작하는 코드를 만들지 않는다.

기획 문서 사본은 `/docs`에 있다 (API 명세 `docs/api/`, 정책 `docs/policy.md`, 요구사항 `docs/requirements.md`, 화면 `docs/screens.md`, 테이블 `docs/table-definition.md`). 구현할 API·화면의 사본을 먼저 읽는다. 사본은 노션의 복사본이라 노션이 원본이고, 사본만 고치지 않는다. DDL은 `/data/schema/schema.sql`. 문서와 다르게 해야 할 것 같으면 코드를 고치기 전에 사용자에게 먼저 묻는다.

## 1. 저장소와 담당 영역

단일 repo. 프론트는 메인 서버(`/api/v1`)만 부르고, AI 서버(`/ai/v1`)는 메인 서버가 부른다.

| 폴더 | 내용 | 담당 |
| --- | --- | --- |
| `/backend` | Spring Boot 메인 서버 | 정종일 (보호자 API: 김성은) |
| `/ai` | FastAPI AI 서버 | 유지수(구조·서버 간 API·인식·마스킹), 김규리(상담 흐름), 한수민(검색·그래프·확인 API), 김성은(검증·평가) |
| `/frontend` | Next.js 웹앱 | 정종일·유지수·김규리·김성은 (화면별) |
| `/data` | 적재 스크립트·매핑표·시드 | 한수민 |
| `/docs` | 출처표·API 명세 사본·실험 결과 | 전원 |

공통 파일은 담당자와 협의 후 고친다. 고쳐야 하면 작업을 멈추고 사용자에게 알린다.

| 공통 영역 | 담당 |
| --- | --- |
| 프론트 공통 틀(탭바·카드·버튼·전체 화면 알림·전역 CSS), 기기 토큰 인증, DB 스키마, `ApiResponse`, Docker Compose·CI·환경변수 목록 | 정종일 |
| 서버 간 API 명세(`/ai`), OpenAI 호출 모듈·마스킹 | 유지수 |
| 확인 API 입출력 형식 (등록 전 확인, 약 서랍 경고) | 한수민 |
| 위험 증상 목록·답변 범위 기준 | 김성은 |

API 요청·응답 형식, DB 구조, 상태값(Enum)은 임의로 바꾸지 않는다.

## 2. 브랜치·커밋·PR

- 흐름: `feat/*` 등 → PR → `dev` → (통합 테스트) → PR → `main`. `main`·`dev`에 직접 커밋·push하지 않는다. 기능 브랜치는 최신 `dev`에서 만든다.
- 브랜치 이름: `종류/영역-기능`. 종류 `feat` `fix` `docs` `refactor` `test` `chore` `exp` `hotfix`, 영역 `be` `ai` `fe` `data` `infra`. 예: `feat/ai-hybrid-search`
- 커밋: `type(영역): 작업 내용`, 한국어. type은 `feat` `fix` `refactor` `style` `docs` `test` `chore` `data`. 예: `feat(be): 복용 알림 재알림 스케줄러 구현`
- 커밋 하나에 논리적 변경 하나. `git add .` 대신 경로를 지정한다. 커밋 전 `git status`·`git diff` 확인.
- PR 제목은 커밋 형식. 본문은 `.github/pull_request_template.md`를 채운다: 관련 REQ·SCR ID, 변경 사항, 테스트 결과, API/DB/Enum 변경 여부, 프롬프트 변경 여부.
- 기능 PR은 Squash and merge, `dev → main`은 Merge commit.
- 이슈: 작업 전에 템플릿(Feature·Improvement·Bug)으로 만든다. 제목은 `[영역] 작업 내용`(종류는 라벨로 구분, `feat` 등은 쓰지 않음), Daily WBS 작업 1개 = 이슈 1개, PR 본문에 `closes #번호` (12/14 추가).
- 금지: `git push --force`, `git reset --hard`, `git clean -fd` (팀 합의 없이), 공유 브랜치 이력 변경.

## 3. 커밋하면 안 되는 것

`.env`(키 이름만 적은 `.env.example`만 커밋), API 키(OpenAI·공공데이터포털·식품안전나라·AWS), 실제 약봉투 사진·처방 정보, 개인정보, 재배포 제한 원본 데이터(`/data/raw/`). 시드 데이터는 시연용 가상 인물만.

## 4. 네이밍

| 대상 | 규칙 | 예 |
| --- | --- | --- |
| 클래스, React 컴포넌트, Enum 타입 | PascalCase | `MedicationService`, `DoseAlarmOverlay`, `DoseStatus` |
| Java·JS 변수·메서드 | camelCase | `doseSlotId`, `snoozeAlarm()` |
| Python 변수·함수·모듈 | snake_case | `normalize_drug_name()` |
| 상수, Enum 값 | UPPER_SNAKE_CASE | `MAX_REMIND_COUNT`, `MISSED` |
| DB 테이블(단수형)·컬럼 | snake_case | `dose_record`, `device_user_id` |
| API 경로 | 소문자·kebab-case·복수형 | `/api/v1/me/meal-times` |
| JSON 필드 | camelCase (Python 서버 응답도) | `itemSeq` |

- 같은 개념은 같은 이름: 품목기준코드는 항상 `itemSeq` / `item_seq`.
- Boolean은 `is` `has` `can`. 변수는 명사, 메서드는 동사.
- 용어는 기획서·정책정의서와 같게 (복용 알림, 미복용, 처방 이름, 보호자).

## 5. 응답 형식과 오류

메인 서버·AI 서버 공통:

```json
{ "success": true, "data": { }, "message": "약을 등록했어요." }
{ "success": false, "data": null, "message": "초대 코드를 다시 확인해 주세요.", "errorCode": "INVITE_CODE_INVALID" }
```

`message`는 정책정의서 8번 문구를 그대로 쓰고 내부 오류 내용은 노출하지 않는다.

| 상황 | HTTP | errorCode |
| --- | --- | --- |
| 기기 토큰 없음·불일치 | 401 | `DEVICE_TOKEN_INVALID` |
| 연결되지 않은 보호자 | 403 | `GUARDIAN_NOT_CONNECTED` |
| 잘못된 초대 코드 | 400 | `INVITE_CODE_INVALID` |
| 허가 용법 초과 | 400 | `DOSAGE_LIMIT_EXCEEDED` |
| 사진에서 약을 못 읽음 | 400 | `RECOGNITION_FAILED` |
| AI·OpenAI 실패·지연 | 503 | `AI_UNAVAILABLE` |
| 이미 기록된 복용 다시 체크 | 409 | — |
| 입력 값 오류 (메인·AI 공통) | 400 | `INVALID_INPUT` |
| 사진 형식·용량·장수 오류 | 400 | `INVALID_IMAGE` |
| 온보딩 앞 단계 안 끝남 | 409 | `ONBOARDING_STEP_INVALID` |
| 서버 간 호출 키 없음·불일치 (AI 서버) | 401 | `INTERNAL_KEY_INVALID` |

서버 간 호출(backend → ai)은 헤더 `X-Internal-Api-Key`에 환경변수 `INTERNAL_API_KEY` 값을 넣는다.

위 표는 자주 쓰는 것만 적었다. 전체는 backend `ErrorCode.java`, ai `app/core/exceptions.py`에 있다.
새 errorCode가 필요하면 API 명세서에 있는지 먼저 확인하고, 없으면 사용자에게 알린다.

상태값은 정책정의서 값 그대로: `DoseStatus` = `SCHEDULED` `REMINDING` `TAKEN` `MISSED` `NOT_TAKEN`, `GuardianLinkStatus` = `CONNECTED` `DISCONNECTED`. 바꾸려면 정책정의서가 먼저 바뀌어야 한다.

## 6. 폴더별 규칙

### backend (Java 21, Spring Boot)
- 4칸 들여쓰기, 생성자 주입, 도메인별 패키지(`device` `medication` `alarm` `guardian` `record` `health`).
- Controller는 검증·응답만, 로직은 Service. Controller는 DTO를 `ApiResponse`로 감싸 반환하고 Entity를 응답에 노출하지 않는다.
- 기기 토큰으로 사용자 찾기는 공통 필터에서만. 보호자 요청은 Service에서 `CONNECTED` 확인.
- 조회 전용은 `@Transactional(readOnly = true)`. 알림 상태 변경은 상태와 시각을 한 트랜잭션에서 저장.
- Enum은 `EnumType.STRING`. 시각은 서버 기준(KST)으로 계산.
- 엔티티는 `data/schema/schema.sql`(DB 설계)과 테이블·컬럼 이름·타입을 똑같이 맞춘다. 개발은 `ddl-auto=update`, 배포는 `validate`. 스키마를 바꿔야 하면 사용자에게 먼저 알린다.
- 공통 예외 처리는 `@RestControllerAdvice`.

### ai (Python, FastAPI)
- PEP 8·Ruff, 타입 힌트 필수, 요청·응답은 Pydantic(응답 필드 camelCase alias), I/O는 `async`, 설정은 `pydantic-settings`.
- 구조: `app/routers` `services` `graph` `retrieval` `schemas` `prompts` `clients` `core`, 실험은 `/ai/eval`, 결과는 `/docs`.
- **OpenAI는 `app/clients/`의 공통 모듈로만 호출한다.** 다른 곳에서 직접 호출하지 않는다.
- 상담 질문의 개인정보 마스킹은 메인 서버(backend)가 AI 서버로 보내기 전에 한다 (정책정의서 4번, 12/11). 약봉투 인식 결과 텍스트는 AI 서버가 저장 전에 다시 마스킹한다.
- 프롬프트는 코드 문자열이 아니라 `app/prompts/` 파일. 바꾸면 PR의 "AI 변경 사항"에 적는다.
- 이미지 인식은 Structured Outputs Pydantic 모델. 약봉투 모델에 환자 이름 칸을 두지 않고, 저장 전 응답 텍스트에 마스킹을 다시 적용한다. 사진은 메모리에서만 다루고 파일·S3·임시 폴더에 쓰지 않는다.
- LangGraph 노드 이름은 동사로 시작: `classify_intent`, `check_danger_symptom`, `verify_evidence`.

### frontend (Next.js)
- 2칸 들여쓰기, 큰따옴표, 세미콜론, `const` 기본, `async/await`, 핸들러는 `handle` 접두사. 컴포넌트 파일 PascalCase, 일반 JS 파일 camelCase.
- 390px 모바일 기준, 본문 16px 이상, 버튼 44px 이상.
- 공통 컴포넌트는 `components/common`. API 호출은 `lib/api/`에 기능별로, 화면에서 `fetch` 직접 금지. 기기 토큰 헤더는 공통 클라이언트에서.
- 모든 화면에 로딩·데이터 없음·요청 실패 상태. 실패 시 "잠시 후 다시 시도해 주세요".
- '화면만' 기능은 API를 부르지 않는다. 알림 폴링(30초)은 공통 훅 하나에서만.

### data
- 원본은 올리지 않고 적재 스크립트·매핑표만. DUR의 `DEL_YN='삭제'` 행은 적재하지 않는다.

## 7. 답변 표현 (상담·경고·약 정보 화면 공통)

- 답변에는 출처를 붙인다. 근거가 없으면 "확인된 정보가 없어요".
- 증상 문의는 허가된 일반의약품의 **성분명만** 안내한다. 제품명은 예로도 들지 않는다 (추천으로 보임, 12/11).
- 알레르기 같은 계열 판단은 칩마다 기준이 다르다: `data/mapping/tables/allergy_chips.csv`를 따른다 (소염진통제는 DUR 계열명, 항생제·조영제는 ATC).
- 금지 표현: "먹어도 돼요", "이 약 드세요" 같은 복용 허가·권유, 원인 약 단정. 부작용은 '관련 가능성 있는 약'으로만.
- AI가 제안한 저장 작업은 사용자가 확인 카드에서 확인한 뒤에만 반영한다.

## 8. 로그

남기지 않는다: 건강 정보(알레르기·질환·임신·수유), 약봉투 사진, 상담 원문, 이름·연락처, 기기 토큰, API 키, 요청 본문(에러 로그 포함). 식별자와 처리 결과만 남긴다. Langfuse에는 마스킹한 입력만. 디버깅 로그는 PR 전에 지운다.

```java
log.info("복용 기록 완료: doseRecordId={}, status={}", id, status);
```

## 9. 주석·포맷

- 주석은 한국어, 코드로 알 수 있는 건 쓰지 않는다. 정책에서 온 숫자·규칙에는 근거 문서를 적는다. 예: `// 정책정의서 3번: 마지막 알림 후 15분까지 체크가 없으면 MISSED`
- 포맷: IntelliJ Formatter / Ruff / Prettier + ESLint, `.editorconfig` 준수. 기능과 무관한 대규모 자동 포맷팅은 하지 않는다.

## 10. 테스트·검사 명령

개발 중에는 고친 부분과 관련된 테스트만, PR 전에는 해당 폴더 전체를 돌린다.

| 폴더 | Windows (PowerShell) | Mac |
| --- | --- | --- |
| `/backend` | `.\gradlew.bat test` | `./gradlew test` |
| `/ai` | `.\.venv\Scripts\python.exe -m pytest -q`<br>`.\.venv\Scripts\python.exe -m ruff check app tests` | `.venv/bin/python -m pytest -q`<br>`.venv/bin/python -m ruff check app tests` |
| `/frontend` | `npm run lint`, `npm run build` | 같음 |
| `/data/load` | `python -m pytest tests -q` (가상환경의 Python) | 같음 |

- 일부만: backend는 `--tests '*클래스이름'`, pytest는 `tests/파일이름.py`를 붙인다. frontend는 처음 한 번 `npm ci`.
- backend 테스트 전제: PostgreSQL 실행, `backend/.env`의 DB 계정, 기준 데이터(`drug`, `disease`, `allergen_group`, `dur_ingredient`). `password authentication failed`는 계정, `medication_item_seq_fkey` 오류는 `drug` 데이터가 없다는 뜻이다.

## 11. 작업을 마치기 전 점검

- [ ] 담당 영역 밖 파일·공통 파일을 고치지 않았다 (고쳤다면 사용자에게 알림)
- [ ] 네이밍·포맷·응답 형식·Enum 값이 규칙과 같다
- [ ] 키·개인정보·실제 처방 정보가 코드·로그·커밋에 없다
- [ ] (ai) OpenAI 호출이 `clients/`를 거치고, 출처·근거 없음·금지 표현 규칙을 지킨다
- [ ] (frontend) 로딩·빈 상태·실패 상태가 있고 16px·44px 기준을 지킨다
- [ ] (backend) 권한 검사와 트랜잭션이 있다
- [ ] 빌드·테스트를 돌렸고, API·DB·Enum 변경은 PR 본문에 적었다
