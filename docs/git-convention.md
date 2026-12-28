# Git 규칙 / 코드 컨벤션

> 원본: 노션 'Git 규칙 코드 컨벤션' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

```
0. 저장소 구조 (단일 repo)
1. 브랜치 규칙
2. 커밋 메시지 규칙
3. Pull Request 규칙
4. 파일 담당과 충돌 방지
5. 충돌 해결
6. Git 작업 순서
7. 일정별 Git 목표
8. GitHub 저장소 설정
9. 보안 파일 관리
10. 최종 Git 협업 원칙
코드 컨벤션: 공통 / Java·Spring / Python·FastAPI / Next.js / API / DB / 예외·로그 / 주석 / 포맷팅 / 리뷰 체크리스트
```

# Git 협업 규칙

> **프로젝트명:** AI 복약 관리 서비스
> 
> 
> **팀 · 개발 기간:** 5명 · 개발 2026-12-14 ~ 2027-01-08 (1/8 기능 동결), 마무리 1/11 ~ 1/14
> 

## 0. 저장소 구조 (단일 repo)

Spring Boot 메인 서버, FastAPI AI 서버, Next.js 프론트를 **repo 하나**에서 관리한다. 한 EC2에서 Docker Compose로 함께 배포하고, 서버 간 API가 자주 바뀌므로 한 PR에서 양쪽을 같이 고치고 리뷰한다.

```
/backend      Spring Boot 메인 서버 (기기 계정, 약·일정, 알림, 보호자)
/ai           FastAPI AI 서버 (약봉투 인식, 검색·그래프, 상담, 평가)
/frontend     Next.js 웹앱
/data         공공 데이터 적재 스크립트, 매핑표, 시드 데이터 스크립트
/docs         데이터 출처표, 서버 간 API 명세 사본, 실험 결과
docker-compose.yml
.github/workflows/   폴더별 CI (path 필터)
.editorconfig
README.md
```

- 폴더별로 CI를 나눈다. 예: `backend/**`가 바뀐 PR만 Spring 빌드를 돌린다.
- 각 폴더에 자기 `README.md`를 두고 실행 방법을 적는다.

## 1. Git 브랜치 운영 규칙

**`main` → `dev` → 기능별 브랜치** 구조로 협업한다.

- `main`: 최종 발표용 버전. 최종 발표 직전에 `dev`를 한 번 병합한다. 그 전의 임시 배포는 모두 `dev`에서 한다 (12/11 결정). 저장소 기본 브랜치는 `dev`
- `dev`: 기능을 통합하고 테스트하는 개발 브랜치
- `feat/*`, `fix/*` 등: 팀원별 기능 개발 브랜치

모든 팀원은 `main`과 `dev`에서 직접 개발하지 않고, **`dev`를 기준으로 기능 브랜치를 만든 뒤 PR로 `dev`에 병합**한다.

### 브랜치 이름

`종류/영역-기능` 형식으로 쓴다. 영역은 아래 다섯 개 중 하나다.

| 영역 | 뜻 |
| --- | --- |
| `be` | /backend (Spring) |
| `ai` | /ai (FastAPI) |
| `fe` | /frontend (Next.js) |
| `data` | /data (적재·매핑표·시드) |
| `infra` | 배포, Docker, CI |

한 기능이 여러 영역에 걸치면 주된 영역을 쓴다. 예: 보호자 화면과 API를 함께 만들면 `feat/fe-guardian-dashboard`.

### 브랜치 종류

| 브랜치 | 용도 | 병합 대상 |
| --- | --- | --- |
| `main` | 배포·시연용 안정 코드 | 검증된 `dev` |
| `dev` | 기능 통합 및 테스트 | `main` |
| `feat/` | 새로운 기능 개발 | `dev` |
| `fix/` | 개발 중 오류 수정 | `dev` |
| `docs/` | 문서 작성 및 수정 | `dev` |
| `refactor/` | 기능 변경 없는 코드 개선 | `dev` |
| `test/` | 테스트·평가 코드 추가 | `dev` |
| `chore/` | 프로젝트 설정 및 환경 구성 | `dev` |
| `exp/` | 실험 (RAGAS, 인식 정확도 등). 결과만 `dev`에 남기고 실험 코드는 정리 | `dev` |
| `hotfix/` | 배포된 main의 긴급 오류 수정 | `main`, 이후 `dev`에도 반영 |

### 브랜치 운영 원칙

1. `main`과 `dev`에 직접 commit 또는 push하지 않는다.
2. 새로운 기능은 최신 `dev`를 기준으로 브랜치를 만든다.
3. 기능 브랜치는 되도록 2~3일 안에 PR로 올린다. 오래 두면 충돌이 커진다.
4. 개발이 끝나면 PR을 만들어 `dev`에 병합한다.
5. `dev`에서 통합 테스트를 한다.
6. 검증된 `dev`만 PR로 `main`에 병합한다.
7. 병합이 끝난 기능 브랜치는 삭제한다.
8. 다른 팀원의 브랜치에 임의로 push하지 않는다.

### 팀원별 브랜치 예시

| 담당자 | 파트 | 브랜치 예시 |
| --- | --- | --- |
| 정종일 | 백엔드 + 인프라 | `feat/be-device-account`, `feat/be-alarm-scheduler`, `feat/fe-today`, `chore/infra-docker-compose` |
| 유지수 | AI + 백엔드 | `feat/ai-prescription-recognition`, `feat/ai-name-normalize`, `feat/fe-med-register` |
| 김규리 | AI ① 상담 흐름 | `feat/ai-chat-intent`, `feat/ai-chat-coadmin`, `feat/fe-chat` |
| 한수민 | AI ② GraphRAG + 검색 | `feat/data-dur-load`, `feat/ai-hybrid-search`, `feat/ai-safety-check-api` |
| 김성은 | AI ③ 검증 + 안전장치 | `feat/ai-guardrail`, `feat/be-guardian-link`, `exp/ai-ragas` |

---

## 2. Commit 메시지 규칙

### 기본 형식

`type(영역): 작업 내용`

영역은 브랜치 이름과 같은 `be`, `ai`, `fe`, `data`, `infra`를 쓴다.

| Type | 사용 상황 | 예시 |
| --- | --- | --- |
| `feat` | 새로운 기능 추가 | `feat(be): 복용 알림 재알림 스케줄러 구현` |
| `fix` | 오류 수정 | `fix(fe): 식후 약 경고가 두 번 뜨는 오류 수정` |
| `refactor` | 코드 구조 개선 | `refactor(ai): 상담 의도 분류 노드 분리` |
| `style` | UI 스타일 수정 | `style(fe): 전체 화면 알림 버튼 크기 조정` |
| `docs` | 문서 수정 | `docs: 데이터 출처표 추가` |
| `test` | 테스트·평가 코드 | `test(ai): 위험 질문 거절률 평가 추가` |
| `chore` | 환경 설정 및 기타 | `chore(infra): RDS 연결 설정 추가` |
| `data` | 데이터 적재·매핑표 변경 | `data: 원재료→알레르기 매핑표 1차 작성` |

### Commit 작성 규칙

- 커밋 메시지는 한국어로 쓴다.
- 커밋 하나에는 되도록 논리적 변경 하나만 넣는다.
- 기능과 관계없는 파일은 함께 커밋하지 않는다.
- 커밋 전 `git status`, `git diff`로 변경 사항을 확인한다.
- 실행·테스트 후 커밋한다.
- `.env`, API 키, 실제 처방 정보·약봉투 사진, 개인정보는 커밋하지 않는다 (9번 참고).
- `git add .` 대신 폴더나 파일을 지정해서 추가한다.

---

## 3. Pull Request 규칙

모든 기능 개발은 **기능 브랜치 → `dev`** 방향으로 PR을 만든다. 배포할 때는 **`dev` → `main`**으로 별도 PR을 만든다.

### PR 운영 기준

| 항목 | 규칙 |
| --- | --- |
| 기능 개발 PR | `feat/*` → `dev` |
| 오류 수정 PR | `fix/*` → `dev` |
| 배포 PR | `dev` → `main` |
| PR 제목 | Commit 메시지와 같은 형식 |
| PR 설명 | 아래 템플릿 사용 |
| 리뷰어 | 본인 외 팀원 최소 1명. 서버 간 API·공통 파일을 바꾸면 해당 담당자 포함 |
| 기능 PR 병합 방식 | Squash and merge |
| 배포 PR 병합 방식 | Merge commit |
| 병합 조건 | 충돌 해결, 해당 폴더 CI 통과, 관련 기능 정상 동작 |
| 병합 후 | 기능 브랜치 삭제 |
| 관련 이슈 | 본문에 `closes #이슈번호` |

### PR 설명 템플릿

`.github/pull_request_template.md`로 저장해 둔다.

```
## 관련 요구사항 / 화면
- REQ-000
- SCR-000

## 변경 사항
-

## 테스트 결과
- [ ] 해당 폴더 빌드·테스트 통과 (backend / ai / frontend)
- [ ] 변경한 기능 정상 동작
- [ ] 기존 기능 영향 확인

## API / DB 변경 사항
- 메인 서버 API 변경: 없음
- 서버 간 API(/ai) 변경: 없음
- DB 스키마 변경: 없음
- 상태값(Enum) 변경: 없음

## AI 변경 사항 (해당 시)
- 프롬프트 변경: 없음
- 평가 결과 영향: 없음

## 주의 사항
- 없음
```

### PR 리뷰 규칙

1. 본인이 만든 PR은 직접 승인하지 않는다.
2. 관련 기능 담당자를 우선 리뷰어로 지정한다.
3. 공통 파일(4번 표)을 바꾸면 그 담당자의 확인을 받는다.
4. 충돌이나 CI 실패가 있으면 병합하지 않는다.
5. API·DB·상태값 변경은 관련 팀원에게 공유한다.
6. `dev`에서 발견된 통합 오류는 별도 `fix/*` 브랜치에서 고친다.
7. `dev` → `main` PR은 통합 테스트를 마친 뒤 병합한다.

### 이슈 규칙

작업을 시작하기 전에 이슈를 먼저 만들고, 브랜치·PR을 이슈에 연결한다 (12/14 추가).

| 항목 | 규칙 |
| --- | --- |
| 템플릿 | Feature(새 기능·작업), Improvement(기존 기능 개선), Bug(버그) 중 선택 |
| 분류 | 종류는 템플릿 라벨(`feature` `enhancement` `bug`)로 구분한다 |
| 제목 | `[영역] 작업 내용`. 영역은 브랜치와 같은 `be` `ai` `fe` `data` `infra`. 종류(`feat` 등)는 제목에 쓰지 않는다 |
| 담당자 | Assignees에 본인 지정 |
| 단위 | Daily WBS 작업 1개 = 이슈 1개를 기본으로 한다 |
| 연결 | PR 본문에 `closes #이슈번호`를 적어 병합 시 이슈를 자동으로 닫는다 |

예시

- 이슈: `[data] 의약품 데이터 적재 (e약은요·허가정보)`
- 브랜치: `feat/data-drug-load`
- PR: `feat(data): 의약품 데이터 적재`

---

## 4. 파일 담당과 충돌 방지

### 담당 영역

| 담당자 | 주요 담당 영역 |
| --- | --- |
| 정종일 | `/backend` 기기 계정·온보딩·약·일정·알림·설정·탈퇴, `/frontend` 공통 틀·오늘·알림·체크·설정 화면, `docker-compose.yml`, `.github/workflows` |
| 유지수 | `/ai` 서버 구조·서버 간 API·인식·이름 정규화·마스킹, `/frontend` 약 등록·약 서랍 화면 |
| 김규리 | `/ai` 상담 흐름(LangGraph)·의도 분류, `/frontend` 상담 화면 |
| 한수민 | `/data` 적재 스크립트·매핑표, `/ai` 검색·그래프·확인 API·영양제 계산 |
| 김성은 | `/ai` 검증·안전장치·평가, `/backend` 보호자 API, `/frontend` 보호자·건강 정보·기록 화면 |

### 파일 수정 규칙

- 본인 담당 영역의 파일을 중심으로 작업한다.
- 다른 팀원의 파일을 고쳐야 하면 먼저 공유한다.
- 공통 파일은 담당자와 협의 후 고친다.
- API 요청·응답 형식, DB 구조, 상태값을 임의로 바꾸지 않는다.
- 공통 코드를 바꾸면 PR에 변경 내용과 영향 범위를 쓴다.

### 공통 파일 관리

| 영역 | 담당자 |
| --- | --- |
| 프론트 공통 틀 (탭바, 카드, 버튼, 전체 화면 알림, 전역 CSS) | 정종일 |
| 기기 토큰 인증·권한 검사 | 정종일 |
| DB 스키마·공통 응답 형식(`ApiResponse`) | 정종일 |
| 배포 설정 (Docker Compose, CI, 환경변수 목록) | 정종일 |
| 서버 간 API 명세 (`/ai`) | 유지수 |
| OpenAI 호출 모듈·마스킹 | 유지수 |
| 확인 API 입출력 형식 (등록 전 확인, 약 서랍 경고) | 한수민 |
| 위험 증상 목록·답변 범위 기준 | 김성은 |

**주의:** `dev` 브랜치를 써도 충돌 자체가 없어지지는 않는다. 담당 영역을 나누고 브랜치를 짧게 유지해 동시 수정을 줄이고, `dev`에서 충돌을 해결한 뒤 안정적인 코드만 `main`에 반영한다.

---

## 5. Git 충돌 해결 규칙

### 충돌 해결 절차

1. 충돌이 난 파일과 변경 내용을 확인한다.
2. 해당 파일 담당자에게 충돌 내용을 공유한다.
3. 필요한 코드가 빠지지 않도록 충돌을 해결한다.
4. 해결 후 빌드와 기능 테스트를 한다.
5. 정상 동작을 확인한 뒤 PR을 갱신한다.

### 금지 사항

- `main`과 `dev`에 직접 push하지 않는다.
- 다른 팀원의 브랜치를 임의로 삭제하지 않는다.
- 다른 팀원의 코드를 임의로 덮어쓰지 않는다.
- 공유 브랜치의 커밋 이력을 바꾸지 않는다.
- 다음 명령어는 팀 합의 없이 쓰지 않는다.

```
git push --force
git reset --hard
git clean -fd
```

---

## 6. 실제 Git 작업 순서

### STEP 1. 최초 dev 브랜치 생성

최초 1회, 저장소 관리자(정종일)가 `main`에서 `dev`를 만든다.

```
git switch main
git pull origin main

git switch -c dev
git push -u origin dev
```

이후 팀원들은 원격 `dev`를 가져와 작업한다.

```
git fetch origin
git switch --track origin/dev
```

### STEP 2. 최신 dev 기준으로 기능 브랜치 생성

GitHub에서 이슈를 먼저 만들고(3번 이슈 규칙), 이슈 번호를 확인한 뒤 브랜치를 만든다.

```
git status
git switch dev
git pull origin dev

git switch -c feat/be-alarm-scheduler
```

### STEP 3. 기능 개발 및 변경 사항 확인

```
git status
git diff
```

### STEP 4. 변경 사항 커밋

```
git add backend/src/main/java/com/medication/alarm/
git commit -m "feat(be): 복용 알림 재알림 스케줄러 구현"
```

### STEP 5. 원격 브랜치 Push

```
git push -u origin feat/be-alarm-scheduler
```

### STEP 6. dev로 Pull Request 생성

GitHub에서 대상 브랜치를 반드시 확인한다.

```
base: dev
compare: feat/be-alarm-scheduler
```

### STEP 7. 코드 리뷰 및 dev 병합

1. 팀원 최소 1명이 리뷰한다.
2. 충돌과 CI 오류를 해결한다.
3. PR을 `dev`에 병합한다.
4. 병합 후 기능 브랜치를 삭제한다.

### STEP 8. dev의 최신 변경 사항 반영

작업 중에 다른 팀원의 코드가 `dev`에 들어왔으면, 작업 중인 변경을 커밋한 뒤 가져온다.

```
git fetch origin
git merge origin/dev
```

### STEP 9. dev에서 main으로 병합

통합 테스트가 끝나면 GitHub에서 PR을 만든다.

```
base: main
compare: dev
```

- 전체 서비스 흐름 테스트 (핵심 시연 흐름 기준)
- backend / ai / frontend 빌드 확인
- DB 및 서버 간 API 연동 확인
- 팀원 리뷰 후 병합 및 배포

---

## 7. 일정별 Git 목표

| 날짜 | Git 협업 목표 |
| --- | --- |
| 12/14 (3주 월) | repo 생성, `dev` 생성, 폴더 뼈대·`.gitignore`·`.editorconfig`·PR 템플릿 커밋, 기본 브랜치 `dev`로 변경 (비공개 repo라 브랜치 보호는 규칙으로 지킴, 8번) |
| 12/15 | 폴더별 CI, `.env.example`, Docker Compose 뼈대 |
| 12/18 (3주 금) | 메인 서버 ↔ AI 서버 호출이 `dev`에서 동작, 첫 AWS 배포 |
| 12/24 (4주 말) | 핵심 흐름(약봉투 등록 → 등록 전 경고 → 알림·체크 → 병용 확인 → 보호자 알림)이 `dev`에서 동작, `dev` 기준 임시 배포 |
| 12/31 (5주 말) | 필수 기능 화면이 모두 `dev`에 병합 |
| 1/8 (6주 금) | 기능 동결 (`dev`). 이후 시연 준비 배포도 `dev`에서 |
| 1/11 ~ 1/14 | 새 기능 없음. 시연 중 발견한 오류만 `fix/*`로 `dev`에 수정. 최종 발표 직전 `dev` → `main` 병합, 태그 `v1.0-demo` (12/11 결정) |

### 매일 작업 종료 체크리스트

- [ ]  변경 파일 확인
- [ ]  담당 기능 실행 및 테스트
- [ ]  완료된 작업 Commit
- [ ]  기능 브랜치 Push
- [ ]  PR 대상이 `dev`인지 확인
- [ ]  공통 파일·API·DB·상태값 변경 사항 공유
- [ ]  다음 작업 및 연동 일정 확인

---

## 8. GitHub 저장소 설정

| 설정 항목 | main | dev |
| --- | --- | --- |
| 직접 Push 제한 | 제한 | 제한 |
| PR 필수 | 필수 | 필수 |
| 최소 승인 인원 | 1명 | 1명 |
| Force Push | 금지 | 금지 |
| 브랜치 삭제 | 금지 | 금지 |
| CI 통과 | 필수 | 필수 |
| 병합 조건 | 통합 테스트 완료 | 담당 기능 테스트 완료 |
- (12/11 결정) 저장소는 비공개, 기본 브랜치는 `dev`. GitHub 무료 플랜의 비공개 저장소에서는 브랜치 보호 규칙이 적용되지 않으므로 위 표는 팀 규칙으로 지킨다 (PR·리뷰 필수, main·dev 직접 push 금지).
- `.github/CODEOWNERS`에 4번 담당 영역을 적어 두면 PR에 리뷰어가 자동으로 지정된다.
- 저장소 유형과 GitHub 플랜에 따라 적용 가능한 보호 규칙이 다를 수 있다.

---

## 9. 보안 파일 관리 규칙

| 항목 | 규칙 |
| --- | --- |
| 환경변수 | 폴더마다 `.env`를 두고 `.gitignore`에 넣는다. 키 이름만 적은 `.env.example`을 커밋한다 |
| API 키 | OpenAI, 공공데이터포털, 식품안전나라 키는 환경변수로만 쓴다. 로그와 PR에 남기지 않는다 (NFR-004) |
| AWS | 접근 키는 커밋하지 않는다. 배포 서버는 IAM 역할이나 GitHub Secrets를 쓴다 |
| 실제 처방 정보 | 실제 약봉투 사진·처방 정보는 저장소에 올리지 않는다. 샘플은 가상 제작본이나 개인정보를 가린 사진만 쓴다 |
| 원본 데이터 | 재배포 제한이 있는 원본(AI Hub 원본 JSON 등)은 올리지 않는다. 대용량 공공 데이터는 적재 스크립트만 올린다 |
| 시드 데이터 | 시연용 가상 인물만 쓴다 |

`.gitignore` 기본 항목

```
.env
*.env.local
/data/raw/
/data/uploads/
__pycache__/
.venv/
node_modules/
.next/
build/
.gradle/
*.log
```

---

## 10. 최종 Git 협업 원칙

1. **`main`은 배포·시연용, `dev`는 개발 통합용으로 분리한다.**
2. 모든 기능 브랜치는 최신 `dev`에서 만든다.
3. `main`과 `dev`에서는 직접 개발하거나 push하지 않는다.
4. 기능 개발 후 PR로 `dev`에 병합한다.
5. 모든 PR은 본인 외 팀원 최소 1명의 리뷰를 받는다.
6. 다른 팀원의 파일과 공통 코드는 사전 협의 후 고친다.
7. API·DB·상태값·서버 간 API 변경은 관련 팀원에게 공유한다.
8. 충돌이 나면 담당자와 협의해 해결한다.
9. `dev`에서 통합 테스트를 마친 코드만 `main`에 병합한다.
10. **12/24까지 핵심 흐름 통합, 1/8 기능 동결, 임시 배포는 dev에서 하고 최종 발표 직전에 main에 병합한다 (12/11).**

```
[기능 개발] feat/*, fix/*
      ↓ Pull Request
[개발 통합] dev
      ↓ 통합 테스트
      ↓ Pull Request
[배포·시연] main
```

---

# 코드 컨벤션 (Code Convention)

> **프로젝트명:** AI 복약 관리 서비스
> 
> 
> **적용 기술:** Java 21 · Spring Boot / Python · FastAPI · LangGraph / JavaScript · Next.js (React) / PostgreSQL · Neo4j
> 

## 1. 기본 원칙

1. 모든 팀원은 같은 네이밍과 코드 작성 규칙을 따른다.
2. 변수, 메서드, 클래스 이름은 역할이 드러나게 쓴다.
3. 프론트, 메인 서버, AI 서버는 기능별로 코드를 나눈다.
4. 공통 코드와 응답 형식은 팀이 합의한 구조를 따른다.
5. 중복 코드는 공통 함수나 컴포넌트로 뺀다.
6. 복잡한 로직에는 동작보다 의도와 이유를 주석으로 쓴다.
7. 다른 팀원의 코드를 고치면 공유한다.
8. 스타일만 바꾸는 작업과 기능 변경 작업은 나눈다.
9. 용어는 기획서·정책정의서와 같게 쓴다 (복용 알림, 미복용, 처방 이름, 보호자 등).

---

## 2. 공통 네이밍 규칙

| 구분 | 규칙 | 예시 |
| --- | --- | --- |
| 클래스명 (Java·Python) | PascalCase | `MedicationService`, `SafetyChecker` |
| 변수·메서드 (Java·JS) | camelCase | `doseSlotId`, `snoozeAlarm()` |
| 변수·함수 (Python) | snake_case | `item_seq`, `normalize_drug_name()` |
| 상수 | UPPER_SNAKE_CASE | `MAX_REMIND_COUNT` |
| React 컴포넌트 | PascalCase | `DoseAlarmOverlay` |
| Java 패키지·Python 모듈 | 소문자 | `alarm`, `safety_check.py` |
| DB 테이블·컬럼 | snake_case | `dose_record`, `created_at` |
| API 경로 | 소문자·kebab-case | `/api/v1/me/meal-times` |
| Enum 타입 | PascalCase | `DoseStatus` |
| Enum 값 | UPPER_SNAKE_CASE | `MISSED` |
| JSON 필드 | camelCase (Python 서버도 응답은 camelCase) | `itemSeq` |

### 네이밍 원칙

- 뜻을 알 수 없는 줄임말을 쓰지 않는다.
- 같은 개념에는 같은 이름을 쓴다. 예: 공공 데이터 품목기준코드는 어디서나 `itemSeq` / `item_seq`.
- 변수는 명사, 메서드는 동사로 시작한다.
- Boolean은 `is`, `has`, `can` 접두사를 쓴다.

```
int remindCount;
Long medicationId;
boolean isGuardianConnected;

public void recordDose() { }
public boolean hasPendingAlarm() { return false; }
```

---

## 3. Java / Spring Boot 코드 컨벤션

### 3.1 기본 규칙

| 항목 | 규칙 |
| --- | --- |
| 들여쓰기 | 스페이스 4칸 |
| 의존성 주입 | 생성자 주입 (`@RequiredArgsConstructor` 가능) |
| 예외 처리 | `@RestControllerAdvice` 공통 예외 처리 |
| 반환값 | Controller는 DTO를 `ApiResponse`로 감싸 반환 |
| Entity | API 응답에 직접 노출하지 않음 |
| 패키지 구조 | 도메인별 (`device`, `medication`, `alarm`, `guardian`, `record`, `health`) |

### 3.2 계층별 역할

| 계층 | 역할 | 예시 |
| --- | --- | --- |
| Controller | HTTP 요청·응답 처리 | `MedicationController` |
| Service | 비즈니스 로직 | `AlarmService` |
| Repository | DB 조회·저장 | `DoseRecordRepository` |
| Entity | DB 테이블 매핑 | `DoseRecord` |
| DTO | 요청·응답 데이터 | `MedicationCreateRequest`, `TodayResponse` |
| Client | AI 서버 호출 | `AiServerClient` |
| Exception | 비즈니스 예외 | `GuardianNotConnectedException` |

### 3.3 Controller 규칙

- 요청값 검증과 HTTP 응답만 처리하고, 로직은 Service에 둔다.
- API 경로는 복수형 명사를 쓴다.
- 기기 토큰으로 사용자를 찾는 코드는 공통 필터에 두고, Controller에서 다시 구현하지 않는다.
- 보호자 요청은 Service에서 연결 상태(`CONNECTED`)를 반드시 확인한다 (정책정의서 7번).

```
@RestController
@RequestMapping("/api/v1/medications")
@RequiredArgsConstructor
public class MedicationController {

    private final MedicationService medicationService;

    @PostMapping
    public ApiResponse<MedicationResponse> createMedication(
            @AuthenticationPrincipal DeviceUser user,
            @Valid @RequestBody MedicationCreateRequest request
    ) {
        return ApiResponse.success(
                medicationService.create(user.getId(), request)
        );
    }
}
```

### 3.4 Service·Repository 규칙

- 메서드 하나는 책임 하나를 갖는다.
- 조회 전용 메서드는 `@Transactional(readOnly = true)`를 쓴다.
- 알림 상태 변경(재알림, 미복용 처리)은 트랜잭션 안에서 상태와 시각을 함께 저장한다.
- 다른 도메인의 기능은 해당 Service를 호출하고 중복 구현하지 않는다.
- Repository는 Spring Data JPA를 쓰고, 비즈니스 로직을 넣지 않는다.

---

## 4. Python / FastAPI 코드 컨벤션

### 4.1 기본 규칙

| 항목 | 규칙 |
| --- | --- |
| 스타일 | PEP 8, 스페이스 4칸 |
| 포맷터·린터 | Ruff (format + lint) |
| 타입 | 함수 인자와 반환값에 타입 힌트를 쓴다 |
| 요청·응답 모델 | Pydantic 모델. 응답 필드는 camelCase alias |
| 비동기 | I/O(OpenAI, DB, Neo4j) 호출은 `async` |
| 설정 | `pydantic-settings`로 환경변수 읽기 |

### 4.2 폴더 구조

```
/ai/app
  routers/      API 엔드포인트 (recognize, safety_check, chat ...)
  services/     비즈니스 로직
  graph/        LangGraph 노드·그래프 정의
  retrieval/    하이브리드 검색, 리랭커, Neo4j 조회
  schemas/      Pydantic 모델
  prompts/      프롬프트 파일 (.md / .txt)
  clients/      OpenAI 호출 모듈 (마스킹 포함)
  core/         설정, 로깅, 예외
/ai/eval        RAGAS·인식·탐지 실험 코드와 결과
/ai/tests
```

### 4.3 AI 코드 규칙

- **OpenAI 호출은 `clients/`의 공통 모듈로만 한다.** 다른 곳에서 직접 호출하지 않는다. 상담 질문의 마스킹은 정책정의서 4번대로 AI 서버가 OpenAI를 부르기 전에 한다 (12/28 확인).
- 프롬프트는 코드 안 문자열이 아니라 `prompts/` 파일로 관리하고, 바꾸면 PR의 "AI 변경 사항"에 적는다.
- 이미지 인식 결과는 Structured Outputs의 Pydantic 모델로 받는다. 약봉투 인식 모델에는 환자 이름 칸을 두지 않고, 저장 전에 응답 텍스트에 마스킹을 다시 적용한다. 사진은 메모리에서만 다루고 파일·S3·임시 폴더에 쓰지 않는다.
- LangGraph 노드 이름은 동사로 시작한다. 예: `classify_intent`, `check_danger_symptom`, `verify_evidence`.
- 답변에는 출처를 붙이고, 근거가 없으면 "확인된 정보가 없어요"를 반환한다 (정책정의서 4번).
- 실험 코드는 `/ai/eval`에 두고, 결과는 `/docs`에 정리한다.

```
async def check_coadministration(
    item_seqs: list[str],
) -> SafetyCheckResult:
    """먹는 약 전체의 병용금기와 같은 성분 중복을 확인한다."""
    ...
```

---

## 5. JavaScript / Next.js 코드 컨벤션

### 5.1 기본 규칙

| 항목 | 규칙 |
| --- | --- |
| 들여쓰기 | 스페이스 2칸 |
| 변수·함수 | camelCase |
| 컴포넌트·컴포넌트 파일 | PascalCase (`TodayScreen.jsx`) |
| 일반 JS 파일 | camelCase (`medicationApi.js`) |
| 상수 | UPPER_SNAKE_CASE |
| 문자열 | 큰따옴표 |
| 세미콜론 | 사용 |
| 변수 선언 | 기본 `const`, 재할당 시 `let` |
| 비동기 | `async/await` |
| 이벤트 핸들러 | `handle` 접두사 |

### 5.2 화면 기준

- 화면 폭 390px 기준 모바일 웹앱이다.
- 본문 글씨 16px 이상, 버튼 높이 44px 이상 (NFR-016).
- 공통 컴포넌트(탭바, 카드, 버튼, 전체 화면 알림)는 `components/common`의 것을 쓴다.
- 모든 화면에 로딩, 데이터 없음, 요청 실패 상태를 둔다.
- '화면만' 기능은 API를 부르지 않고 화면 상태만 바꾼다.

### 5.3 API 호출 규칙

- API 호출 코드는 `lib/api/`에 기능별로 나누고, 화면 컴포넌트에서 `fetch`를 직접 쓰지 않는다.
- 기기 토큰 헤더는 공통 클라이언트에서 붙인다.
- 기본 URL은 환경변수로 관리한다.
- 실패하면 사용자에게 "잠시 후 다시 시도해 주세요"를 보여준다.

```
import { apiClient } from "./client";

export async function getToday() {
  return apiClient.get("/api/v1/today");
}

export async function snoozeAlarm(alarmId) {
  return apiClient.post(`/api/v1/alarms/${alarmId}/snooze`);
}
```

### 5.4 상태 관리

- 컴포넌트 안에서만 쓰는 상태는 `useState`를 쓴다.
- 서버 데이터와 화면 상태를 구분한다.
- 복용 상태값은 백엔드 Enum과 같은 값을 쓴다 (`TAKEN`, `MISSED` 등).
- 알림 확인(30초 폴링)은 공통 훅 하나에서만 한다.

---

## 6. API 네이밍 및 응답 규칙

### 6.1 경로 규칙

- 메인 서버는 `/api/v1`, AI 서버는 `/ai/v1`을 접두사로 쓴다. 프론트는 메인 서버만 부르고, `/ai`는 메인 서버가 부른다.
- 버전은 경로에 넣는다. 지금은 모두 v1이다 (`/api/v1`, `/ai/v1`). 요청·응답이 호환되지 않게 바뀔 때만 v2를 새로 만든다.
- 리소스명은 복수형 명사, 소문자, 여러 단어는 하이픈으로 잇는다.
- 조회·생성·수정·삭제는 HTTP Method로 구분하고, 예외적인 상태 변경은 하위 경로를 쓴다.

| 기능 | Method | API 예시 |
| --- | --- | --- |
| 오늘 화면 조회 | GET | `/api/v1/today` |
| 약 등록 | POST | `/api/v1/medications` |
| 복용 알림 미루기 | POST | `/api/v1/alarms/{alarmId}/snooze` |
| 식사 시간 수정 | PUT | `/api/v1/me/meal-times` |
| 보호자 연결 해제 | DELETE | `/api/v1/guardian/links/{linkId}` |
| 등록 전 확인 (서버 간) | POST | `/ai/v1/safety-check` |

실제 경로는 API 명세서에서 확정한다.

### 6.2 응답 형식

메인 서버와 AI 서버 모두 같은 구조를 쓴다.

```
{
  "success": true,
  "data": { "medicationId": 12, "prescriptionName": "감기약" },
  "message": "약을 등록했어요."
}
```

```
{
  "success": false,
  "data": null,
  "message": "초대 코드를 다시 확인해 주세요.",
  "errorCode": "INVITE_CODE_INVALID"
}
```

사용자에게 보이는 `message`는 정책정의서 8번 예외 처리 문구를 그대로 쓴다.

### 6.3 HTTP 상태 코드

| 상태 코드 | 사용 상황 |
| --- | --- |
| `200 OK` | 정상 조회·수정·처리 |
| `201 Created` | 생성 성공 (기기 계정, 약 등록) |
| `400 Bad Request` | 잘못된 입력, 허가 용법 초과 |
| `401 Unauthorized` | 기기 토큰 없음·불일치 |
| `403 Forbidden` | 연결되지 않은 보호자의 접근 |
| `404 Not Found` | 없는 약·일정 |
| `409 Conflict` | 이미 기록된 복용 다시 체크 |
| `500 Internal Server Error` | 서버 내부 오류 |
| `503 Service Unavailable` | AI 서버·OpenAI 응답 실패·지연 |

---

## 7. DB / JPA 컨벤션

### 7.1 DB 네이밍

| 항목 | 규칙 | 예시 |
| --- | --- | --- |
| 테이블 | snake_case 단수형 | `medication`, `dose_record` |
| 컬럼 | snake_case | `device_user_id` |
| 기본키 | `id` | `id` |
| 외래키 | 참조 대상 + `_id` | `medication_id` |
| 일시 | `created_at`, `updated_at`, `taken_at` |  |
| 상태 컬럼 | `_status` 접미사 | `dose_status` |
| 공공 데이터 키 | 원본 이름 유지 | `item_seq` |

### 7.2 JPA 규칙

- Entity 필드는 camelCase, 테이블·컬럼은 snake_case.
- Entity는 API 응답으로 직접 반환하지 않는다.
- 연관관계는 필요한 것만, 양방향은 꼭 필요할 때만 쓴다.
- Enum은 `EnumType.STRING`으로 저장한다.
- 시각은 서버 기준(KST)으로 저장하고, 재알림·미복용 처리는 서버 시각으로 계산한다.

### 7.3 상태값(Enum)

정책정의서와 같은 값을 쓴다. 바꿀 때는 정책정의서를 먼저 고친다.

```
public enum DoseStatus {
    SCHEDULED, REMINDING, TAKEN, MISSED, NOT_TAKEN
}

public enum GuardianLinkStatus {
    CONNECTED, DISCONNECTED
}
```

| 상태 | 의미 |
| --- | --- |
| `SCHEDULED` | 복용 예정 |
| `REMINDING` | 복용 알림 중 (미루기·재알림 포함) |
| `TAKEN` | 복용 완료 |
| `MISSED` | 마지막 알림 후 15분까지 체크 없음 |
| `NOT_TAKEN` | 사용자가 '못 먹었어요'로 기록 |

---

## 8. 예외 처리 및 로그 규칙

### 8.1 예외 처리

- 빈 `catch`로 예외를 무시하지 않는다.
- 사용자에게는 정책정의서 8번의 안내 문구를 보여주고, 내부 오류 내용은 노출하지 않는다.
- 공통 예외 처리(Spring `@RestControllerAdvice`, FastAPI exception handler)를 쓴다.
- 비즈니스 예외는 의미 있는 `errorCode`를 쓴다.

| 상황 | errorCode | 안내 문구 |
| --- | --- | --- |
| 기기 토큰 없음·불일치 | `DEVICE_TOKEN_INVALID` | 처음부터 다시 시작해 주세요. |
| 연결되지 않은 보호자 | `GUARDIAN_NOT_CONNECTED` | 접근 권한이 없습니다. |
| 잘못된 초대 코드 | `INVITE_CODE_INVALID` | 초대 코드를 다시 확인해 주세요. |
| 허가 용법 초과 | `DOSAGE_LIMIT_EXCEEDED` | 허가된 용법을 넘었어요. 약사에게 먼저 확인해 주세요. |
| 사진에서 약을 못 읽음 | `RECOGNITION_FAILED` | 약 이름을 읽지 못했어요. 이름으로 검색해 주세요. |
| AI 응답 실패·지연 | `AI_UNAVAILABLE` | 잠시 후 다시 시도해 주세요. |
| 입력 값 오류 (메인·AI 서버 공통, 12/11) | `INVALID_INPUT` | 입력 값을 확인해 주세요. |
| 사진 형식·용량·장수 오류 (12/11) | `INVALID_IMAGE` | 사진 파일(JPG, PNG)만 올릴 수 있어요. |
| 온보딩 앞 단계를 끝내지 않음 (12/11) | `ONBOARDING_STEP_INVALID` | 처음부터 다시 시작해 주세요. |
| 서버 간 호출 키 없음·불일치 (AI 서버, 12/11) | `INTERNAL_KEY_INVALID` | 사용자에게 안 보임. 메인 서버는 AI_UNAVAILABLE로 바꿔 안내 |

- 서버 간 호출(메인 → AI)은 헤더 `X-Internal-Api-Key`에 환경변수 `INTERNAL_API_KEY` 값을 넣는다 (12/11 확정).
- 그 밖의 errorCode(`DRUG_NOT_FOUND`, `SAFETY_CHECK_REQUIRED` 등)는 각 API 명세의 예외 표를 따른다.

### 8.2 로그 규칙

- 건강 정보(알레르기, 질환, 임신·수유), 약봉투 사진, 상담 원문, 이름·연락처, 기기 토큰, API 키는 로그에 남기지 않는다.
- 요청 본문은 에러 로그와 Nginx 접근 기록에 남기지 않는다 (사진 업로드·상담 요청 포함).
- 로그에는 식별자와 처리 결과만 남긴다.
- Langfuse에는 마스킹을 거친 입력만 보낸다.
- 개발용 디버깅 로그는 PR 전에 지운다.

```
log.info("복용 기록 완료: doseRecordId={}, status={}", id, status);
log.warn("미복용 처리: medicationId={}, slot={}", medicationId, slot);
log.error("AI 서버 호출 실패: path={}", path, exception);
```

---

## 9. 주석 작성 규칙

- 코드만 보고 알 수 있는 내용에는 주석을 달지 않는다.
- 정책에서 온 규칙(재알림 간격, 표현 기준 등)에는 이유와 근거 문서를 쓴다.
- 주석은 한국어로 쓴다.
- 코드와 맞지 않는 오래된 주석은 지운다.

**좋은 예시**

```
// 정책정의서 3번: 마지막 알림(첫 알림 + 60분) 후 15분까지
// 체크가 없으면 MISSED로 기록하고 보호자에게 알린다.
LocalDateTime missedAt = firstAlarmAt.plusMinutes(75);
```

**지양할 예시**

```
// 75분을 더한다.
LocalDateTime missedAt = firstAlarmAt.plusMinutes(75);
```

---

## 10. 코드 포맷팅 및 정적 검사

| 구분 | 도구 | 규칙 |
| --- | --- | --- |
| Java | IntelliJ Formatter | 스페이스 4칸 |
| Python | Ruff | PEP 8, 스페이스 4칸 |
| JavaScript / React | Prettier + ESLint | 스페이스 2칸 |
| 편집기 공통 | `.editorconfig` | 줄 끝·들여쓰기 통일 |
- UTF-8, 파일 끝 줄바꿈, 불필요한 공백 제거
- 포맷팅은 PR 전에 실행하고, 기능과 무관한 대규모 자동 포맷팅은 하지 않는다.

```
root = true

[*]
charset = utf-8
end_of_line = lf
insert_final_newline = true
trim_trailing_whitespace = true

[*.{js,jsx,json,css,yml,yaml}]
indent_style = space
indent_size = 2

[*.{java,py}]
indent_style = space
indent_size = 4
```

---

## 11. 코드 리뷰 체크리스트

### 공통

- [ ]  네이밍·포맷팅 규칙을 지켰는가?
- [ ]  불필요한 코드와 디버깅 로그를 지웠는가?
- [ ]  담당 영역 밖의 파일을 불필요하게 고치지 않았는가?
- [ ]  키·개인정보·실제 처방 정보가 들어가지 않았는가?

### 프론트엔드

- [ ]  컴포넌트 이름과 파일명이 규칙에 맞는가?
- [ ]  API 호출이 `lib/api/`로 분리돼 있는가?
- [ ]  로딩·데이터 없음·실패 상태가 있는가?
- [ ]  글씨 16px, 버튼 44px 이상인가?

### 백엔드

- [ ]  Controller·Service·Repository 역할이 나뉘어 있는가?
- [ ]  Entity를 응답에 직접 노출하지 않는가?
- [ ]  본인·연결된 보호자 권한을 서버에서 검사하는가?
- [ ]  상태 변경에 트랜잭션이 적용돼 있는가?

### AI 서버

- [ ]  OpenAI 호출이 공통 모듈(마스킹 포함)을 거치는가?
- [ ]  답변에 출처가 붙고, 근거가 없으면 "확인된 정보가 없어요"로 답하는가?
- [ ]  "먹어도 돼요", "이 약 드세요" 같은 금지 표현이 없는가?
- [ ]  프롬프트를 바꿨다면 평가 결과를 확인했는가?

### 정책 일치

- [ ]  정책정의서·요구사항 정의서와 동작이 같은가?

---

## 12. 최종 코드 컨벤션 요약

| 구분 | 규칙 |
| --- | --- |
| 저장소 | 단일 repo (backend / ai / frontend / data / docs) |
| 들여쓰기 | Java·Python 4칸, JS 2칸 |
| 클래스·컴포넌트 | PascalCase |
| 변수·메서드 | Java·JS camelCase, Python snake_case |
| 상수·Enum 값 | UPPER_SNAKE_CASE |
| DB 테이블·컬럼 | snake_case |
| API 경로 | `/api/v1`(메인), `/ai/v1`(AI), 소문자·kebab-case |
| JSON 필드 | camelCase |
| Java | 생성자 주입, Controller / Service / Repository, DTO |
| Python | 타입 힌트, Pydantic, Ruff |
| React | API 호출은 `lib/api/`로 분리 |
| OpenAI 호출 | 공통 모듈(마스킹 포함)로만 |
| 포맷팅 | IntelliJ Formatter / Ruff / Prettier |
| 주석 | 필요한 경우 한국어, 정책 근거 표시 |
| 공통 코드 변경 | 담당자 사전 협의 |
| 병합 | PR 및 리뷰 후 병합 |

## 최종 원칙

1. **코드의 가독성과 일관성을 우선한다.**
2. 이름은 의미가 분명해야 하고, 기획 문서의 용어와 같아야 한다.
3. 프론트, 메인 서버, AI 서버의 역할을 나눈다.
4. API·DB·상태값 같은 공통 규격을 일관되게 유지한다.
5. 의료 정보를 다루므로 키·개인정보·건강 정보가 코드와 로그에 남지 않게 한다.
6. 공통 코드를 바꿀 때는 관련 팀원과 협의한다.
7. 모든 코드는 실행·테스트 후 PR을 만든다.
8. **복잡한 규칙보다 팀원 모두가 지킬 수 있는 실용적인 규칙을 우선한다.**
