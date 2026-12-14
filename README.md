# Yo-약 (yoyak) · AI 복약 관리 서비스

약봉투 사진으로 약을 등록하고, 복용 알림·보호자 알림·AI 상담(RAG + GraphRAG)을 제공하는 모바일 웹앱.

- 팀: 5명 · 개발 2026-12-14 ~ 2027-01-08 (1/8 기능 동결), 마무리 1/11 ~ 1/14
- 기술: Java 21 · Spring Boot · FastAPI · LangGraph · OpenAI API · PostgreSQL 16 (pg_trgm, pgvector) · Neo4j · Next.js · AWS

## 저장소 구조 (단일 repo)

```
/backend      Spring Boot 메인 서버 (기기 계정, 약·일정, 알림, 보호자)
/ai           FastAPI AI 서버 (약봉투 인식, 검색·그래프, 상담, 평가)
/frontend     Next.js 웹앱
/data         스키마(DDL 원본), 매핑표, 시드, 공공 데이터 적재 스크립트
/docs         기획 문서 사본(노션), API 명세, 데이터 출처표, 실험 결과
docker-compose.yml   로컬 DB (postgres + pgvector, neo4j)
.env.example         docker compose용 로컬 DB 계정
.github/             PR 템플릿, workflows (폴더별 CI, path 필터)
```

`backend` `ai` `frontend`는 폴더 구조만 잡혀 있다 (빈 폴더는 `.gitkeep`). 프로젝트 파일과 코드는 각 담당이 만들고, 각 폴더의 `README.md`에 실행 방법을 적는다. 버전과 설정 기준은 `docs/dev-environment.md`.

## 로컬 DB 띄우기

Docker Desktop을 켜고 저장소 루트에서:

```bash
cp .env.example .env                 # 처음 한 번 (Windows PowerShell: copy .env.example .env)
docker compose up -d postgres neo4j
docker compose ps                    # postgres가 healthy가 되면 준비 끝
```

처음 뜰 때 스키마·매핑표·시드(질환 칩, 시연 페르소나)가 자동으로 들어간다. 처음부터 다시 만들 때는 `docker compose down -v && docker compose up -d postgres neo4j`. 자세한 내용은 `docs/dev-environment.md` 8번.

## 브랜치

`main`(배포·시연) ← `dev`(통합) ← `feat/*`, `fix/*` 등 기능 브랜치. 기능 브랜치는 최신 `dev`에서 만들고 PR로 `dev`에 병합한다.

- 브랜치 이름: `종류/영역-기능` (영역: `be` `ai` `fe` `data` `infra`) 예: `feat/be-alarm-scheduler`
- 커밋 메시지: `type(영역): 작업 내용` 예: `feat(ai): 하이브리드 검색 추가`
- 기능 PR은 Squash and merge, 배포 PR(dev → main)은 Merge commit
- `.env`, API 키, 실제 약봉투 사진·처방 정보는 커밋하지 않는다

자세한 규칙은 노션 'Git 규칙 / 코드 컨벤션' 페이지를 따른다. Claude Code를 쓰면 `.claude/skills/yoyak-conventions`에 같은 규칙이 스킬로 들어 있어 작업할 때 자동으로 참고한다. 노션 규칙이 바뀌면 이 스킬도 같이 고친다.
