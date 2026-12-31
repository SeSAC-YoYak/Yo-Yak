# 개발 환경

> 원본: 노션 '개발 환경' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

**프로젝트명:** Yo-약 (영문·코드 이름 `yoyak`) — AI 복약 관리 서비스

**개발 기간:** 6주 (기획 2주 11/30~12/11, 개발 4주 12/14~1/8 (1/8 기능 동결), 마무리 1/11~1/14)

**개발 인원:** 5명 (백엔드+인프라, AI+백엔드, AI ①, AI ②, AI ③)

**개발 방식:** 파트별 기능 개발 + 주 단위 통합. 화면은 각자 자기 기능 화면을 AI 코딩 도구로 만들고, 공통 틀은 백엔드가 3주차 초에 먼저 잡는다.

**브랜치 전략:** main → dev → 기능 브랜치(feat/*, fix/* 등). 자세한 규칙은 [‣](https://app.notion.com/p/7574e864fea9829f98be01e4f92ba76c?pvs=21)

---

## 1. 개발 환경 개요

개발 환경은 프로젝트를 실행하고 개발하기 위해 사용하는 언어, 프레임워크, 라이브러리, 데이터베이스 및 협업 도구를 정리한 문서이다.

서비스는 세 부분으로 나뉜다. **Next.js 웹앱**(화면), **Spring Boot 메인 서버**(기기 계정, 약·일정, 알림, 보호자), **FastAPI AI 서버**(약봉투 인식, 검색, 상담, 안전 확인)다. 프론트는 메인 서버만 호출하고, 메인 서버가 AI 서버를 호출한다. 로컬에서는 Docker Compose로 DB들을 띄우고, 배포는 AWS EC2 한 대에 Docker Compose로 올린다.

※ 버전은 3주차 월요일(12/14) 기준 최신 안정 버전으로 확정하고, 이 문서와 각 프로젝트의 빌드 파일에 같은 버전을 적는다. (12/11: AI 서버·프론트는 PyPI·npm 최신 안정 버전으로 고정해 빌드까지 확인. Spring Boot는 작업 환경에서 Maven Central에 접속하지 못해 4.0.x로 적어 두고 12/14 첫 빌드 때 최신 패치로 확정) (12/15: 메인 서버는 첫 빌드에서 Spring Boot 4.0.10, Gradle 8.14.3으로 확정)

---

## 2. 공통 개발 환경

| 구분 | 사용 기술 / 도구 | 버전 | 사용 목적 |
| --- | --- | --- | --- |
| 운영체제 | Windows 11 / macOS (개발), Ubuntu 24.04 (EC2) | - | 개발 PC와 배포 서버 |
| IDE | IntelliJ IDEA (백엔드), VS Code 또는 Cursor (프론트·AI 서버) | 최신 | 코드 작성, AI 코딩 도구 활용 |
| JDK | Eclipse Temurin (OpenJDK) | 21 LTS | Spring Boot 실행 |
| Python | CPython | 3.12 | FastAPI AI 서버, 데이터 적재 스크립트 |
| Node.js | Node.js | 22 LTS | Next.js 개발 서버·빌드 |
| 빌드 도구 | Gradle (백엔드, wrapper), pip (AI 서버, pyproject.toml), npm (프론트) | Gradle 8.14.3 | 의존성 관리, 빌드 |
| 컨테이너 | Docker, Docker Compose | 최신 | 로컬 DB 실행, 배포 |
| API 테스트 | Postman, Swagger UI (springdoc, FastAPI 기본 docs) | - | API 확인, 명세 공유 |
| 형상 관리 | Git | 2.4x | 버전 관리 |
| 원격 저장소 | GitHub (Organization 저장소 1개, 모노레포) | - | 코드 공유, PR 리뷰 |
| 협업 도구 | Notion (문서), Discord 또는 Slack (소통), Figma 또는 HTML 목업 (화면) | - | 문서·일정·회의 관리 |

---

## 3. Backend

### 3-1. 메인 서버 (Spring Boot)

| 구분 | 사용 기술 / 라이브러리 | 버전 | 사용 목적 |
| --- | --- | --- | --- |
| Language | Java | 21 | 메인 서버 개발 |
| Framework | Spring Boot (Web, Validation, Scheduling) | 4.0.10 (12/15 확정) | REST API, 알림 스케줄러 |
| Security | Spring Security | Boot 기본 (7.0.9) | 기기 토큰 인증 필터, 보호자 권한 검사 |
| ORM | Spring Data JPA (Hibernate) | Boot 기본 | DB 매핑 |
| API 문서 | springdoc-openapi | 3.0.3 (Boot 4.0용) | Swagger UI |
| HTTP Client | Spring RestClient | Boot 기본 | AI 서버 호출 |
| AWS | 사용 안 함 (12/11) | - | 메인 서버는 S3를 쓰지 않아 AWS SDK를 넣지 않는다. S3는 프론트 정적 파일(CloudFront)과 평가 데이터에만 쓰고, 올리는 것은 CI의 aws s3 sync로 한다 |
| Testing | JUnit 6, Spring Boot Test, Mockito | Boot 기본 (JUnit 6.0.3) | 단위·통합 테스트 |

### 3-2. AI 서버 (FastAPI)

| 구분 | 사용 기술 / 라이브러리 | 버전 | 사용 목적 |
| --- | --- | --- | --- |
| Language | Python | 3.12 | AI 서버 개발 |
| Framework | FastAPI, Uvicorn, Pydantic | 0.167.0 / 0.56.0 / 2.14.4 | 인식·검색·상담 API |
| LLM | OpenAI Python SDK | 3.66.0 | 이미지 인식(Structured Outputs), 의도 분류, 답변 생성 |
| 에이전트 | LangGraph, LangChain Core | 1.3.2 / 1.9.4 | 질문 분해, 경로 선택, 검증·재검색 |
| 검색 | pgvector(psycopg), rank-bm25, 리랭커 | psycopg 3.3.10, pgvector 0.5.1, rank-bm25 0.2.2 | 하이브리드 검색 |
| 그래프 | Neo4j Python Driver | 5.28.8 | 성분 지식 그래프 조회 |
| 평가·모니터링 | RAGAS, Langfuse SDK | 0.4.4 / 5.3.0 | 답변 품질 평가, 비용·응답 기록 |
| 데이터 처리 | httpx, lxml, pandas | 0.29.0 / 6.2.1 / 3.1.2 | 공공 API 호출, 허가정보 XML 파싱, 적재 |
| Testing | pytest, Ruff | 9.2.0 / 0.17.7 | 단위 테스트 |

### 주요 백엔드 기능

| 기능 | 구현 기술 | 담당자 |
| --- | --- | --- |
| 기기 계정·인증 | Spring Security 필터 + 기기 토큰 | 백엔드 |
| 약·복약 일정, 오늘 화면 API | Spring Boot, JPA | 백엔드 |
| 알림 스케줄러 (15·15·30분, 30분 보호자 알림, 미복용 처리) | Spring @Scheduled, 알림 상태 테이블 | 백엔드 |
| 알림 전달 | 30초 폴링 API | 백엔드 |
| 사진 업로드 (저장 안 함) | 프론트가 약 표 부분만 잘라 올리면 메인 서버가 메모리에서 AI 서버로 바로 전달, 인식 후 폐기 (파일·S3·임시 폴더에 쓰지 않음) | 백엔드 |
| 약봉투·약 상자 인식, 이름 정규화, 마스킹 | FastAPI, OpenAI, pg_trgm | AI + 백엔드 |
| 약 등록·약 서랍·영양제 합계 API | Spring Boot ↔ FastAPI | AI + 백엔드 |
| 상담 흐름 | FastAPI, LangGraph, Function calling | AI ① |
| 하이브리드 검색, 지식 그래프, 확인 API | pgvector, BM25, Neo4j | AI ② |
| 근거 검증, 위험 질문 차단, 평가 | LangGraph 노드, RAGAS, Langfuse | AI ③ |
| 보호자 연결·현황·알림 한 번 더 API | Spring Boot | AI ③, 백엔드 |
| 탈퇴 (내 데이터 모두 삭제) | Spring Boot 트랜잭션 삭제 | 백엔드 |

### Backend·AI 서버 주요 의존성 (12/11 확정, 실제 파일: `backend/build.gradle`, `ai/pyproject.toml`)

```
// backend/build.gradle  (Spring Boot 4.0.10, Java 21, Gradle 8.14.3 wrapper)
implementation 'org.springframework.boot:spring-boot-starter-web'
implementation 'org.springframework.boot:spring-boot-starter-validation'
implementation 'org.springframework.boot:spring-boot-starter-security'
implementation 'org.springframework.boot:spring-boot-starter-data-jpa'
implementation 'org.springframework.boot:spring-boot-starter-actuator'
implementation 'org.springdoc:springdoc-openapi-starter-webmvc-ui:3.0.3'
runtimeOnly 'org.postgresql:postgresql'
compileOnly 'org.projectlombok:lombok'
annotationProcessor 'org.projectlombok:lombok'
testImplementation 'org.springframework.boot:spring-boot-starter-test'

# ai/pyproject.toml  (Python 3.12+, 버전 고정)
fastapi==0.167.0, uvicorn[standard]==0.56.0, pydantic==2.14.4, pydantic-settings==2.16.4
python-multipart==0.0.34, httpx==0.29.0
openai==3.66.0, anthropic==2.25.0, langgraph==1.3.2, langchain-core==1.9.4, langfuse==5.3.0
psycopg[binary]==3.3.10, psycopg-pool==3.3.4, pgvector==0.5.1, rank-bm25==0.2.2
neo4j==5.28.8, lxml==6.2.1, pandas==3.1.2
[eval] ragas==0.4.4
[dev]  ruff==0.17.7, pytest==9.2.0, pytest-asyncio==1.5.0
```

---

## 4. Frontend

| 구분 | 사용 기술 / 라이브러리 | 버전 | 사용 목적 |
| --- | --- | --- | --- |
| Language | JavaScript (JSX) | ES2022 | 화면 개발 (코드 컨벤션 기준) |
| Runtime | Node.js | 22 LTS | 개발 서버·빌드 |
| Package Manager | npm | Node 기본 | 의존성 관리 |
| Framework | Next.js (App Router), React | 16.5.1 / 19.3.1 | 모바일 웹앱, 정적 빌드 후 S3 배포 |
| UI Library | 자체 공통 컴포넌트 (탭바, 카드, 버튼, 전체 화면 알림) | - | 목업 디자인 그대로 구현 |
| Styling | Tailwind CSS | 4.3.5 | 빠른 화면 구현, 고령층 글씨·버튼 크기 통일 |
| State Management | TanStack Query (서버 데이터·30초 폴링) + useState | 5.108.7 | 알림 폴링, 화면 데이터 캐시 |

### 주요 프론트엔드 화면

| 화면 | 주요 기능 | 담당자 |
| --- | --- | --- |
| 시작·온보딩 (SCR-001~004), 오늘·알림·체크리스트 (SCR-020~022), 설정 (SCR-070, 071, 076) | 공통 틀, 전체 화면 알림, 설정 | 백엔드 |
| 약 등록 (SCR-010~018), 약 서랍 (SCR-040, 041) | 약봉투 업로드·확인, 이름 검색, 복용 시간, 서랍 | AI + 백엔드 |
| 상담 (SCR-030, 077) | 대화, 확인 카드, 출처 표시 | AI ① |
| 복용 기록 (SCR-050, 051, 가족 복약 현황 버튼 포함), 보호자 (SCR-060, 072), 건강 정보·시술·응급 카드 (SCR-073~075) | 캘린더, 보호자 화면, 건강 정보 | AI ③ |

화면 ID는 [‣](https://app.notion.com/p/2194e864fea982a791b18188904c0975?pvs=21)를 따른다.

### Frontend 주요 라이브러리 (12/11 확정, 실제 파일: `frontend/package.json`)

```
next 16.5.1, react 19.3.1, react-dom 19.3.1
@tanstack/react-query 5.108.7
tailwindcss 4.3.5, @tailwindcss/postcss 4.3.5
eslint 10.16.0, eslint-config-next 16.5.1, eslint-config-prettier 10.2.0, prettier 3.10.2
dayjs: 날짜·시간 계산이 필요해지면 추가
```

---

## 5. Database

| 구분 | 사용 기술 | 버전 | 사용 목적 |
| --- | --- | --- | --- |
| DBMS | PostgreSQL (로컬 Docker, 배포 AWS RDS) | 16 | 서비스 데이터, 의약품 데이터 |
| 확장 | pgvector, pg_trgm | 최신 | 문서 벡터 검색, 약 이름 비슷한 글자 검색 |
| 그래프 DB | Neo4j Community (Docker) | 5.x | 성분 지식 그래프 (병용금기, 계열, 알레르기·음주·질환 관계) |
| 파일 저장소 | AWS S3 | - | 평가 데이터 (약봉투 사진은 저장하지 않음) |
| DB Tool | DBeaver, Neo4j Browser | 최신 | 데이터 확인 |
| ORM | Spring Data JPA (메인 서버), psycopg (AI 서버) | - | DB 접근 |
| Schema | 서비스 테이블은 JPA, 의약품·벡터 테이블은 SQL 스크립트. 로컬 DB는 `data/schema/schema.sql`로 한 번에 만든다 | - | 스키마 관리 |

### 주요 데이터

| 데이터 | 저장 내용 |
| --- | --- |
| 사용자·기기 | 기기 토큰, 이름, 생년월일, 휴대폰 번호, 동의 이력, 식사·취침 시간 |
| 건강 정보 | 약·식품 알레르기, 질환, 수술 이력, 임신·수유, 시술 일정 |
| 약·처방 | 처방(처방 이름, 조제일), 약(ITEM_SEQ, 용량, 횟수, 기간, 복용 시점), 영양제 |
| 복용 일정·기록 | 시간대별 복용 예정, 상태(SCHEDULED·REMINDING·TAKEN·MISSED·NOT_TAKEN), 체크 시각, 식사 여부 |
| 알림 | 알림 시각, 다시 알림 단계, 보호자 알림 발송 여부 |
| 보호자 | 초대 코드, 연결 상태(CONNECTED·DISCONNECTED) |
| 상담 | 대화, 확인 카드 |
| 의약품 (공공 데이터) | e약은요, 허가정보(효능·용법·주의사항), DUR 성분, 낱알식별, 식품안전나라 영양제·원료 기준 |
| 검색 | 문서 조각, 임베딩 벡터, 메타데이터(약 이름·항목) |
| 그래프 (Neo4j) | 제품 → 성분 → 효능·ATC 계열, 성분 ↔ 성분 병용금기, 알레르기·음주·질환 관계 |

### Schema 생성

로컬 DB는 `data/schema/schema.sql`(DB 설계 페이지의 DDL)로 만든다. 서비스 테이블은 JPA 엔티티와 같게 유지하고, 개발은 `ddl-auto=update`, 배포는 `ddl-auto=validate`로 확인한다.

```
# 1) DB 실행 (저장소 루트에서). 볼륨이 비어 있으면 PostgreSQL이 처음 뜰 때
#    data/schema/docker-init.sh가 스키마·확장·매핑표·시드를 자동으로 넣는다.
docker compose up -d postgres neo4j

# 2) 상태 확인
docker compose ps                       # postgres가 healthy인지
docker compose logs postgres | tail     # "[yoyak-init] 완료" 확인

# 3) 의약품·벡터 데이터 적재, 그래프 생성 (AI ②, 작성 예정: data/load/)
#    적재 전에는 시드의 테스트용 의약품 5개(data/seed/seed_test_prereq.sql)로 개발한다.
```

스키마를 바꿀 때:

1. DB 설계 페이지·노션 테이블 정의서를 먼저 고치고, `data/schema/schema.sql`과 `docs/table-definition.md`를 같은 PR에서 고친다 (담당: 정종일).
2. PR 본문 'DB 스키마 변경'에 적고 팀에 알린다.
3. 팀원은 `dev`를 받은 뒤 로컬 DB를 다시 만든다: `docker compose down -v && docker compose up -d` (로컬 DB에는 시드 데이터만 있어 지워도 된다).
4. 배포(RDS) 뒤에 바꿀 때는 `ALTER` 문을 따로 만들어 적용한다.

---

## 6. AI 기능

| 구분 | 구현 방식 | 사용 목적 |
| --- | --- | --- |
| 약봉투·약 상자 인식 | OpenAI 이미지 입력 + Structured Outputs, 의약품 DB 대조(pg_trgm) | 약 이름·용량·횟수·기간 추출, 이름 보정 |
| 개인정보 마스킹 | 정규식 + 사전, 약봉투는 기기에서 자르기·가리기 | 상담 질문은 AI 서버가 OpenAI를 부르기 전(정책정의서 4번, 12/28 확인), 약봉투 인식 결과는 저장 전에 이름·주민번호·연락처·병원명 가림 |
| 하이브리드 검색 | BM25 + pgvector + 리랭커, Contextual Retrieval | 약 이름은 키워드, 증상은 의미로 검색 |
| 성분 지식 그래프 | Neo4j (DUR 성분정보, ATC 코드) | 병용금기, 같은 성분, 알레르기 계열, 음주·질환 주의 |
| 에이전트형 RAG | LangGraph (질문 분해, 경로 선택, 검증·재검색) | 복합 질문, 대화로 등록·기록·수정 |
| 안전장치 | 위험 증상 목록, 답변 범위 제한, 문장별 근거 검증 | 119 안내, 진단·용량 조절 거절, 근거 없는 답변 제거 |
| 평가·모니터링 | RAGAS, Langfuse | 단계별 답변 품질, 비용·응답 기록 |

### 구현 원칙

- 모든 AI 호출은 AI 서버에서만 한다. 프론트와 메인 서버는 OpenAI를 직접 부르지 않는다.
- 상담 질문은 AI 서버가 OpenAI를 부르기 전에 반드시 마스킹한다 (정책정의서 4번, 12/28 확인). 약봉투 사진은 약 표 부분만 잘라 올리고, 인식 결과는 이름 칸 없이 받아 저장 전에 다시 마스킹한다.
- AI 결과(인식, 대화 기록·수정)는 사용자가 확인한 뒤에만 저장한다.
- 답변은 공공 의약품 정보 안에서만 하고 출처를 붙인다. 근거가 없으면 "확인된 정보가 없어요".
- 모델 이름, 프롬프트, 온도 값은 설정 파일로 관리하고 Langfuse에 버전을 남긴다.
- 개발 시작 전에 OpenAI 월 사용 한도를 건다.

---

## 7. Server / 실행 환경

| 구분 | 포트 | 설명 |
| --- | --- | --- |
| Frontend 개발 서버 | 3000 | Next.js (`npm run dev`) |
| Backend 서버 | 8080 | Spring Boot 메인 서버 |
| AI 서버 | 8000 | FastAPI (메인 서버만 호출) |
| Database 서버 | 5432 | PostgreSQL + pgvector |
| Neo4j | 7474 (브라우저), 7687 (Bolt) | 성분 지식 그래프 |

### 서버 연결 구조

```
[브라우저 (모바일 웹)]
   │  HTTPS
   ▼
[Next.js 정적 파일]  ── 배포: S3 + CloudFront
   │  /api/**  (기기 토큰 헤더, 30초 알림 폴링)
   ▼
[Spring Boot :8080]  ──────▶ [PostgreSQL :5432]  (배포: RDS)
   │        └─────────────▶ (사진은 저장하지 않고 AI 서버로 바로 전달)
   │  /ai/**  (내부 호출)
   ▼
[FastAPI :8000] ──▶ [OpenAI API]  (상담 질문은 호출 전 마스킹, 약봉투 인식 결과는 저장 전 다시 마스킹)
   ├──▶ [PostgreSQL + pgvector]  의약품 문서·벡터
   ├──▶ [Neo4j :7687]           성분 지식 그래프
   └──▶ [Langfuse]               비용·응답 기록

배포: EC2 1대에 Docker Compose (spring, fastapi, neo4j) + RDS + S3
```

---

## 8. 실행 방법

### 저장소 구조

```
yoyak/
 ├─ backend/            Spring Boot 메인 서버
 ├─ ai/                 FastAPI AI 서버 (app/, eval/, tests/)
 ├─ frontend/           Next.js 웹앱
 ├─ data/
 │   ├─ schema/         schema.sql (DDL 원본), docker-init.sh (로컬 DB 자동 초기화)
 │   ├─ mapping/        매핑표와 다시 만드는 스크립트
 │   ├─ seed/           공통·시연 시드 SQL
 │   └─ load/           공공 데이터 적재·그래프 생성 스크립트 (작성 예정)
 ├─ docs/               기획 문서 사본(노션), API 명세, 데이터 출처표, 실험 결과
 ├─ .github/            PR 템플릿, workflows (폴더별 CI)
 ├─ docker-compose.yml  로컬 DB (postgres, neo4j). 배포용 서비스는 12/15에 추가
 └─ .env.example        docker compose용 DB 계정 (복사해서 .env)
```

### Database 실행 (저장소 루트에서)

```
cp .env.example .env                # 처음 한 번. 값을 안 바꿔도 로컬 기본값으로 뜬다
docker compose up -d postgres neo4j
docker compose ps                   # postgres (healthy), neo4j 확인

# DB를 처음 상태로 되돌리기 (스키마가 바뀌었을 때)
docker compose down -v && docker compose up -d postgres neo4j
```

- PostgreSQL: `localhost:5432`, DB `yoyak`, 계정은 루트 `.env`의 `POSTGRES_USER` / `POSTGRES_PASSWORD` (기본 `yoyak` / `yoyak`)
- Neo4j: 브라우저 `http://localhost:7474`, Bolt `bolt://localhost:7687`, 계정 `neo4j` / 루트 `.env`의 `NEO4J_PASSWORD`

### AI 서버 실행

```
cd ai
python -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env                # 키는 팀장에게 따로 받음
uvicorn app.main:app --reload --port 8000
```

### Backend 실행

```
cd backend
cp .env.example .env
./gradlew bootRun --args='--spring.profiles.active=local'    # Windows: gradlew.bat
```

### Frontend 실행

```
cd frontend
cp .env.example .env.local
npm install
npm run dev     # http://localhost:3000
```

### 실행 순서

1. 저장소 루트에서 `docker compose up -d postgres neo4j` (스키마·매핑표·시드는 자동으로 들어감)
2. 폴더마다 `.env.example`을 복사해 `.env`(프론트는 `.env.local`) 작성 (키는 팀장에게 따로 받음)
3. 의약품 데이터 적재·그래프 생성 (최초 1회, AI ②가 덤프 파일로 공유 가능. 스크립트 작성 전에는 건너뜀)
4. AI 서버 실행 → `http://localhost:8000/docs` 확인
5. 메인 서버 실행 → `http://localhost:8080/actuator/health`, `http://localhost:8080/swagger-ui.html` 확인
6. 프론트 실행 → `http://localhost:3000`

---

## 9. 환경 변수 / 설정 파일

### Backend — application.yml

```
spring:
  config:
    import: optional:file:.env[.properties]   # backend/.env 읽기
  profiles:
    active: ${SPRING_PROFILES_ACTIVE:local}
  datasource:
    url: ${DB_URL:jdbc:postgresql://localhost:5432/yoyak}
    username: ${DB_USERNAME}
    password: ${DB_PASSWORD}
  jpa:
    hibernate:
      ddl-auto: ${DDL_AUTO:update}   # 배포는 validate
    open-in-view: false

app:
  ai-server-url: ${AI_SERVER_URL:http://localhost:8000}
  internal-api-key: ${INTERNAL_API_KEY:}   # 서버 간 호출 키 (X-Internal-Api-Key), AI 서버와 같은 값
  alarm:
    poll-seconds: 30
    reminder-minutes: 15,30,60      # 첫 알림 기준 다시 알림
    guardian-notify-minutes: 30
    missed-after-last-minutes: 15
```

### AI 서버 — .env

```
OPENAI_API_KEY=
OPENAI_MODEL=
OPENAI_EMBEDDING_MODEL=text-embedding-3-large   # 12/14 결정
OPENAI_EMBEDDING_DIMENSIONS=1536                 # API dimensions 옵션. schema.sql doc_chunk.embedding VECTOR(1536)과 같아야 함
OPENAI_JUDGE_MODEL=gpt-6-luna                    # 위험 판정·근거 검증 공통 판정 모델 (gpt-4o-mini 1/14 종료로 교체)
OPENAI_JUDGE_TEMPERATURE=0                       # 판정 모델 temperature. 비우면 보내지 않음 (모델 기본값)
OPENAI_JUDGE_REASONING_EFFORT=none               # 판정 모델 reasoning effort. gpt-6-luna는 none일 때만 temperature=0을 받음. 비우면 보내지 않음
ANTHROPIC_API_KEY=             # Claude 호출 모듈 (GPT·Claude 비교 실험, #156). 키·예산은 팀 확인 전
ANTHROPIC_MODEL=claude-opus-5-5
ANTHROPIC_EFFORT=low           # 생각하는 양 low~max (비우면 low). Opus 5.5는 생각을 끌 수 없어 4초 제한에 맞춤 (#161)
DATABASE_URL=postgresql://yoyak:yoyak@localhost:5432/yoyak
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=
NEO4J_PASSWORD=
DATA_GO_KR_SERVICE_KEY=        # 공공데이터포털 (e약은요, 허가정보, DUR, 낱알식별)
FOODSAFETY_API_KEY=            # 식품안전나라
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=
```

### Frontend — 환경 변수

```
NEXT_PUBLIC_API_URL=http://localhost:8080
```

### 환경 변수 관리 규칙

- `.env`, `application-local.yml`, 키가 들어간 파일은 커밋하지 않는다. `.gitignore`에 처음부터 넣는다.
- 저장소에는 값이 빈 `.env.example`만 올린다.
- API 키는 팀 채팅방에 올리지 않고 개인에게 따로 전달한다.
- 배포 서버의 키는 EC2 환경 변수(또는 SSM Parameter Store)로 넣는다.
- 키·토큰·개인정보는 로그에 남기지 않는다 (NFR-004). 요청 본문(사진·상담 원문)은 에러 로그와 Nginx 기록에 남기지 않는다 (NFR-002).
- 키가 노출되면 바로 폐기하고 새로 발급한다.

---

## 10. Git 및 협업 환경

| 구분 | 사용 도구 | 협업 방식 |
| --- | --- | --- |
| 형상 관리 | Git | 기능 브랜치에서 개발, 커밋 메시지 `type(영역): 작업 내용` |
| 원격 저장소 | GitHub (모노레포) | PR 필수, 리뷰 1명 이상, main·dev 보호 (12/11: 비공개 repo라 보호는 팀 규칙으로 지킴, 기본 브랜치 dev, 임시 배포는 dev) |
| 문서 관리 | Notion | 기획서, 정책·요구사항, 화면 설계서, API 명세서 |
| 일정 관리 | Notion WBS | 역할 분담 및 일정표 |

### Git 브랜치 구조

```
main                    최종 배포·발표용
 └── dev                통합·테스트
      ├── feat/be-onboarding
      ├── feat/be-alarm-scheduler
      ├── feat/ai-rx-recognition
      ├── feat/ai-chat-agent
      ├── feat/ai-drug-graph
      ├── feat/be-guardian
      └── fix/...
```

### 협업 규칙

- main, dev에 직접 push하지 않고 PR로만 병합한다.
- API 요청·응답, DB 스키마, 상태값(Enum)을 바꾸면 PR에 적고 관련 담당자에게 공유한다.
- 공통 파일(공통 UI, 인증 필터, 공통 응답, docker-compose)은 담당자와 협의 후 수정한다.
- 서버 간 API는 2주차에 목업 응답으로 먼저 맞추고, 실제 구현은 목업 응답을 대체한다.
- 매일 작업 끝에 기능 브랜치 push, 막힌 점과 다음 날 할 일을 공유한다.

---

## 11. 개발 환경 확인 명령어

| 확인 항목 | 명령어 |
| --- | --- |
| Java | `java -version` |
| Gradle | `./gradlew -v` |
| Python | `python --version` |
| Node.js / npm | `node -v`, `npm -v` |
| Docker | `docker -v`, `docker compose version` |
| 실행 중인 컨테이너 | `docker compose ps` |
| PostgreSQL 확장 | `docker compose exec postgres psql -U yoyak -d yoyak -c "\dx"` (vector, pg_trgm 확인) |
| Neo4j | 브라우저에서 `http://localhost:7474` |
| AI 서버 | `curl http://localhost:8000/ai/v1/health` |
| 메인 서버 | `curl http://localhost:8080/actuator/health` 또는 Swagger |

---

## 12. 개발 환경 체크리스트

### 공통

- [ ]  JDK 21, Python 3.12, Node 22, Docker 설치
- [ ]  GitHub 저장소 clone, dev 브랜치 체크아웃
- [ ]  `.env` 작성 완료, `.gitignore`에 포함 확인
- [ ]  `.editorconfig`, Prettier, IntelliJ 포맷터 설정

### Backend

- [ ]  Spring Boot `local` 프로필 실행
- [ ]  Swagger UI 접속
- [ ]  AI 서버 호출(`/ai/v1/health`) 성공
- [ ]  FastAPI `/docs` 접속, OpenAI 호출 1회 성공 (Langfuse에 기록 확인)

### Frontend

- [ ]  `npm run dev` 실행
- [ ]  `NEXT_PUBLIC_API_URL`로 메인 서버 호출 성공
- [ ]  390px 화면에서 공통 틀 확인

### Database

- [ ]  `docker compose up -d` 후 postgres healthy, 로그에 `[yoyak-init] 완료`
- [ ]  Neo4j 실행, 그래프 생성 스크립트 성공
- [ ]  의약품 데이터 적재 건수 확인
- [ ]  시드 데이터 확인 (질환 칩 16개, 시연 페르소나 2명: 자동으로 들어감)

### 연동

- [ ]  프론트 → 메인 서버 → AI 서버 → OpenAI 한 번에 호출 성공
- [ ]  약봉투 사진 인식 요청(메인 서버 → AI 서버) 성공
- [ ]  30초 알림 폴링에서 테스트 알림 수신
- [ ]  AWS 예산 알림, OpenAI 월 한도 설정 완료

---

## 13. 작성 시 주의사항

- 버전은 확정 후 이 문서와 빌드 파일(build.gradle, pyproject.toml, package.json)에 똑같이 적는다.
- 포트, 환경 변수 이름이 바뀌면 이 문서와 `.env.example`을 같이 고친다.
- 실제 키 값, 비밀번호, 개인정보는 이 문서에 적지 않는다.
- 새 라이브러리를 추가하면 PR에 이유를 적는다.
- 로컬에서 되는데 배포에서 안 되는 문제를 줄이기 위해, 3주차 말에 한 번 배포까지 해 본다.

---

## 14. 최종 개발 환경 요약

| 영역 | 사용 기술 |
| --- | --- |
| Backend | Java 21, Spring Boot 4, Spring Security, Spring Data JPA / Python 3.12, FastAPI |
| AI | OpenAI API, LangGraph, pgvector + BM25 + 리랭커, Neo4j, RAGAS, Langfuse |
| Frontend | Next.js 16 (App Router, JavaScript), Tailwind CSS 4, TanStack Query 5 |
| Database | PostgreSQL 16 (pgvector, pg_trgm), Neo4j 5, AWS S3 (평가 데이터·프론트 정적 파일) |
| Authentication | 기기 토큰 (회원가입·로그인 없음), 보호자 연결은 초대 코드 |
| Build | Gradle (wrapper), pip (pyproject.toml), npm, Docker Compose |
| Deploy | AWS EC2 + Docker Compose, RDS, S3 + CloudFront |
| Version Control | Git, GitHub (main → dev → 기능 브랜치) |
| Collaboration | Notion, Discord/Slack, HTML 목업 |

**개발 환경 확정 기준:** 3주차 첫날(12/14)까지 팀원 5명 모두 체크리스트의 공통·연동 항목을 통과하고, 프론트 → 메인 서버 → AI 서버 → OpenAI 호출이 로컬에서 한 번에 동작하면 확정한다.
