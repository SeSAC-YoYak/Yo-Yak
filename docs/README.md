# docs

개발하면서 참고하는 기획 문서 사본과 실험 결과.

## 원칙: 원본은 노션

- 이 폴더의 기획 문서는 **노션 페이지의 사본**이다. 파일 맨 위에 원본 페이지 이름과 내보낸 날짜를 적는다.
- 노션을 고치면 같은 날 이 사본도 고친다 (`docs:` 커밋). 사본과 노션이 다르면 노션이 맞다.
- 사본을 먼저 고치지 않는다. 바꿀 내용이 있으면 노션을 고친 뒤 다시 옮긴다.
- 키·비밀번호가 들어 있는 노션 페이지(데이터·API 목록 등)는 옮기지 않는다.

## 목록 (2026-12-11 노션 내보내기 + 12/11 오후 결정 반영)

> 12/11 오후 결정(질환 칩 16개, 알레르기 칩 코드, 노인 주의, 일부 확인 약 등록 막음, 알림 끄기·SET-01, 증상 문의 성분명만, 마스킹 위치, 브랜치·S3)은 노션에 고친 것과 같은 내용을 이 사본에도 직접 고쳐 넣었다. 다음에 노션을 다시 내보내 `_tools/notion_to_docs.py`로 덮어쓰면 같은 결과가 된다.

| 파일·폴더 | 원본 | 쓰는 사람 |
| --- | --- | --- |
| `api/` | API 명세서. `api/README.md`가 목록, API ID별 상세 파일 | 전원 |
| `policy.md` | 정책정의서 | 전원 |
| `requirements.md` | 요구사항 정의서 | 전원 (PR에 REQ ID) |
| `screens.md` | 화면 설계서 | 프론트·백엔드 |
| `table-definition.md` | 테이블 정의서 (DDL은 `/data/schema/schema.sql`) | 백엔드·AI② |
| `erd/` | 논리·물리 모델 그림 | 백엔드·AI② |
| `user-flow.md` | 사용자 흐름도 (mermaid) | 프론트·상담 |
| `user-scenarios.md` | 사용자 시나리오 | 전원 |
| `ai-agents/` | AI Agent 기능 기획서와 Agent별 문서 | AI |
| `dev-environment.md` | 개발 환경 | 전원 |
| `git-convention.md` | Git 규칙 / 코드 컨벤션 | 전원 |
| `planning.md` | 복약 관리 기획서 (전체) | 전원 |
| `data-validation.md` | 데이터·API 검증 결과 (12/2) | AI |
| `data-sources.md` | 데이터 출처표 (이용 조건 칸은 확인 필요) | 전원 |
| `demo-scenario.md` | 시연 시나리오와 시드 데이터 조합 | 전원 |
| `design/mockup-demo-v7.html` | 앱 목업 (시연판 7, 12/14 부작용 기록 제거). 브라우저로 열기 | 프론트 |
| `experiments/` | 실험 결과 (RAGAS, 인식 정확도, 탐지 비교) — 작성 예정 | AI |

옮기지 않은 것: WBS·회의록·이슈 관리표(진행 관리), 유사 서비스 분석·프로젝트 개요서·주요 기능·기능 목록(요구사항 정의서와 겹침), 키가 든 페이지.

## 사본 다시 만들기

노션 '요약(Yo-약)' 페이지 → Export → Markdown & CSV, Include subpages 켜기 → zip을 풀고:

```bash
python3 docs/_tools/notion_to_docs.py <푼 폴더> docs 2026-12-11   # 마지막 값은 내보낸 날짜
```

API·정책 등 위 표의 파일을 덮어쓴다. `planning.md`·`data-validation.md`는 '복약 관리 기획서' 페이지를 따로 내보내 같은 스크립트로 옮긴다. `data-sources.md`, `demo-scenario.md`, `experiments/`, `design/`은 직접 관리하는 파일이라 스크립트가 건드리지 않는다. 덮어쓴 뒤 `git diff`로 바뀐 부분을 확인하고 `docs: 노션 사본 갱신 (12/xx)`으로 커밋한다.
