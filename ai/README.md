
# Yo-약 AI 서버 (FastAPI)

약봉투 인식, 검색·그래프, 상담, 안전 확인을 맡는 서버입니다. **프론트는 이 서버를 직접 부르지 않고, 메인 서버(Spring)만 `/ai/v1`로 부릅니다.**

이 문서는 Docker·WSL·Python이 없는 PC에서 시작해 AI 서버를 띄우고, 공통 코드로 새 API를 만드는 데까지 안내합니다. 버전과 팀 기준의 원본은 [`docs/dev-environment.md`](../docs/dev-environment.md), Git 규칙 원본은 [`docs/git-convention.md`](../docs/git-convention.md)입니다. 이 문서와 다르면 원본을 따르고 이 문서를 고쳐 주세요.

## Quick Start

내 상황에 맞는 줄 하나만 따라가면 됩니다. 명령 앞의 `📂`는 실행할 폴더입니다.

> **매일 개발할 때는 설치를 반복하지 않습니다.** 프로그램 설치(1장), 가상환경 만들기(4-2), 라이브러리 설치(4-3), `.env` 만들기(3-1, 5-2)는 **처음 한 번**입니다. 라이브러리는 `git pull`로 받은 변경에 `ai/pyproject.toml`이 들어 있을 때만 다시 설치합니다.

### A. Docker · WSL · Python이 하나도 없는 팀원 (처음 한 번, 1~2시간)

1. [1장](#1-필수-프로그램-설치): WSL 2 → **재부팅** → Docker Desktop → Git · Python 3.12 · VS Code
2. [2-1](#2-1-처음-받는-경우-필수): 저장소 받기
3. 아래 **B의 2~6번**을 그대로 진행

### B. Docker와 Python이 이미 있는 팀원

```powershell
# 1) 설치 확인 (✅ 검증). Server 버전이 나오고 3.12.x가 나오면 1장은 건너뜁니다
docker version --format 'Client {{.Client.Version}} / Server {{.Server.Version}}'
py -3.12 --version

# 2) 📂 저장소 루트: 최신 dev 받기 (2장)
git switch dev
git pull --ff-only origin dev

# 3) 📂 저장소 루트: DB (3장)
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d postgres neo4j
docker compose ps

# 4) 📂 저장소 루트/ai: 가상환경과 라이브러리 (4장)
cd ai
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 5) 📂 저장소 루트/ai: ai/.env 만들고 NEO4J_PASSWORD 채우기 (5장)
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env

# 6) 📂 저장소 루트/ai: 실행하고 확인 (6장)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

다른 터미널에서 `curl.exe -i http://localhost:8000/ai/v1/health`를 실행해 `HTTP/1.1 200 OK`와 `"postgres":"UP","neo4j":"UP"`이 보이면 준비가 끝난 것입니다.

### C. 환경 설정을 마치고 매일 개발하는 팀원

```powershell
# 📂 저장소 루트
docker compose ps                        # 두 DB가 Up인지. 안 떠 있으면: docker compose up -d postgres neo4j
git switch dev
git pull --ff-only origin dev            # 새 작업(브랜치)을 시작하기 전에만

# 📂 저장소 루트/ai
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

- Docker Desktop이 꺼져 있으면 먼저 켭니다. DB는 Docker Desktop이 켜지면 자동으로 다시 뜹니다 (3-5).
- conda 환경(예: `(pystudy_env)`)이 켜져 있어도 그대로 두고 `.\.venv\Scripts\python.exe`로 실행하면 됩니다 (4-1).

### D. 새 AI API를 개발하는 팀원

1. `docs/api/`에서 맡은 API 명세를 읽습니다. 응답 형식·상태 코드·errorCode는 명세를 따릅니다.
2. 이슈 `[ai] 작업 내용`을 만들고, 최신 dev에서 `feat/ai-기능` 브랜치를 만듭니다 ([10장](#10-git-협업-흐름)).
3. 스키마 · 서비스 · 라우터 · 테스트 네 조각으로 만들고, `main.py`에 라우터를 등록합니다 ([8-6](#8-6-새-api-예시), [8-7](#8-7-테스트-예시)).
4. 서버 간 API에는 `InternalApiKey`를 붙입니다 ([8-5](#8-5-서버-간-인증-붙이기)). 혼자 시험할 때는 개인 테스트 키를 씁니다 ([5-5](#5-5-개인-로컬-테스트용-키와-서버-연동용-키)).
5. pytest와 ruff를 통과시키고 PR에 `closes #이슈번호`를 적습니다 ([7장](#7-테스트와-코드-검사)).

---

## 표시 읽는 법

| 표시 | 뜻 |
| --- | --- |
| **[필수]** / **[선택]** | 반드시 할 단계 / 필요할 때만 |
| **[설치했다면 건너뛰기]** | 확인 명령으로 버전이 나오면 다음 단계로 |
| ✅ 검증 | Windows 11 + Windows PowerShell 5.1에서 실행해 확인한 명령 |
| 👤 팀원 확인 | 팀원 PC(VS Code 터미널, conda 환경 활성 상태)에서 확인한 내용 |
| ⚠️ 미검증 | 공식 문서 기준. 직접 실행해 보지 않음 (결과가 다르면 알려 주세요) |

명령 위에 `📂 위치`를 적었습니다. 터미널은 특별히 적지 않으면 **Windows PowerShell**입니다 (VS Code 터미널의 기본값도 PowerShell). macOS·Linux 명령은 ⚠️ 미검증입니다.

## 목차

- [Quick Start](#quick-start)

1. [필수 프로그램 설치](#1-필수-프로그램-설치)
2. [저장소 받기](#2-저장소-받기)
3. [로컬 DB 띄우기 (PostgreSQL · Neo4j)](#3-로컬-db-띄우기-postgresql--neo4j)
4. [Python 가상환경과 라이브러리](#4-python-가상환경과-라이브러리)
5. [ai/.env 설정](#5-aienv-설정)
6. [서버 실행과 확인](#6-서버-실행과-확인)
7. [테스트와 코드 검사](#7-테스트와-코드-검사)
8. [공통 코드 사용 가이드 (새 API 만들기)](#8-공통-코드-사용-가이드-새-api-만들기)
9. [팀 협의 결과와 배포 단계 검토 사항](#9-팀-협의-결과와-배포-단계-검토-사항)
10. [Git 협업 흐름](#10-git-협업-흐름)
11. [로컬 환경과 AWS 환경](#11-로컬-환경과-aws-환경)
12. [자주 생기는 문제](#12-자주-생기는-문제)

---

## 1. 필수 프로그램 설치

| 프로그램 | 팀 기준 버전 | 공식 설치 링크 | 설치 확인 (✅ 검증) |
| --- | --- | --- | --- |
| WSL 2 | 2 | <https://learn.microsoft.com/ko-kr/windows/wsl/install> | `wsl -l -v` → `VERSION 2` |
| Docker Desktop | 최신 | <https://docs.docker.com/desktop/setup/install/windows-install/> | `docker --version`, `docker compose version` |
| Git | 2.4x 이상 | <https://git-scm.com/downloads/win> | `git --version` |
| Python + Python Launcher(`py`) | **3.12** (CPython) | <https://www.python.org/downloads/windows/> (3.12.x의 Windows installer 64-bit) | `py --list` 목록에 `-V:3.12` |
| VS Code | 최신 | <https://code.visualstudio.com/> (+ 확장: Python, Ruff) | — |

### 1-1. WSL 2 **[필수] [설치했다면 건너뛰기]**

Docker Desktop이 WSL 2 위에서 돌아갑니다.

```powershell
# 터미널: Windows PowerShell을 "관리자 권한으로 실행"
wsl --install          # ⚠️ 미검증 (공식 문서 명령)
```

끝나면 **PC를 재부팅**합니다. 재부팅 후 확인:

```powershell
wsl --status           # ✅ 검증: "기본 버전: 2"
wsl -l -v              # ✅ 검증: Docker 설치 후에는 docker-desktop이 VERSION 2로 보임
```

### 1-2. Docker Desktop **[필수] [설치했다면 건너뛰기]**

1. 위 링크에서 설치 파일을 받아 실행합니다. 설치 화면에서 **"Use WSL 2 instead of Hyper-V"**를 켭니다.
2. 설치 후 재부팅을 요구하면 재부팅합니다.
3. Docker Desktop을 처음 실행해 약관에 동의합니다. 로그인은 건너뛰어도 됩니다.
4. 왼쪽 아래가 **Engine running**이 될 때까지 기다립니다.

```powershell
docker --version         # ✅ 검증 예: Docker version 29.10.1   (프로그램 설치 여부만 확인)
docker compose version   # ✅ 검증 예: Docker Compose version v5.8.1
docker version --format 'Client {{.Client.Version}} / Server {{.Server.Version}}'   # ✅ 검증 예: Client 29.10.1 / Server 29.10.1
```

`docker --version`은 Docker Desktop이 꺼져 있어도 나옵니다. **엔진이 실제로 돌고 있는지는 `docker version`의 `Server` 값으로 확인**합니다. Server 쪽에서 오류가 나면 Docker Desktop을 켜고 Engine running이 될 때까지 기다리세요.

### 1-3. Git, Python 3.12, VS Code **[필수] [설치했다면 건너뛰기]**

- Python 설치 화면에서 **py launcher 항목이 켜져 있는지** 확인합니다 (python.org 설치 파일의 기본값, ⚠️ 설치 화면은 미검증). 이 프로젝트는 `py -3.12`로 Python을 고르기 때문에 Python Launcher가 필요합니다.
- **"Add python.exe to PATH"는 꺼도 됩니다.** 이 프로젝트는 `py -3.12`와 `.venv` 경로를 직접 쓰므로 PATH에 의존하지 않습니다.
- 다른 Python(3.13, conda 등)이 이미 있어도 지우지 마세요. 함께 있어도 됩니다.

```powershell
git --version                 # ✅ 검증
Get-Command py                # ✅ 검증: ...\Python\Launcher\py.exe 가 나오면 Python Launcher 설치됨
py --list                     # ✅ 검증: 설치된 Python 목록. -V:3.12 줄이 있어야 함 (py -0p 는 경로까지 표시)
py -3.12 --version            # ✅ 검증: Python 3.12.x
```

> `py`만 치면 가장 최신 버전(예: 3.13)이 실행될 수 있습니다. **항상 `py -3.12`로 버전을 지정하세요.** `Get-Command py`가 오류를 내면 Python 설치 파일을 다시 실행해 py launcher를 추가합니다 (⚠️ 미검증).

## 2. 저장소 받기

### 2-1. 처음 받는 경우 **[필수]**

```powershell
# 📂 위치: 저장소를 둘 폴더 (예: D:\yoyak)
git clone https://github.com/SeSAC-YoYak/Yo-Yak.git
cd Yo-Yak
git switch dev
```

### 2-2. 이미 받아 둔 경우 **[필수]**

```powershell
# 📂 위치: 저장소 루트 (Yo-Yak)
git status                       # 고치던 파일이 없는지 먼저 확인
git switch dev
git pull --ff-only origin dev    # ✅ 검증
```

`--ff-only`는 **내 로컬 dev에 따로 만든 커밋이 없을 때만** 원격 dev로 앞당깁니다. `Not possible to fast-forward` 오류가 나면 로컬 dev에 커밋이 있다는 뜻이므로, 강제로 덮어쓰지 말고 팀에 물어보세요 (dev에는 직접 커밋하지 않는 것이 팀 규칙입니다). 팀 문서(git-convention 6번)의 `git pull origin dev`와 목적은 같고, 의도치 않은 병합 커밋이 생기지 않게 막는 옵션만 더한 것입니다.

## 3. 로컬 DB 띄우기 (PostgreSQL · Neo4j)

지금은 **팀원마다 자기 PC에 DB를 따로 띄워** 개발합니다 (공용 DB 아님, [11장](#11-로컬-환경과-aws-환경)). 설정의 기준은 저장소 루트의 [`docker-compose.yml`](../docker-compose.yml)과 [`.env.example`](../.env.example)입니다.

### 3-1. 루트 `.env` 만들기 **[필수, 처음 한 번]**

```powershell
# 📂 위치: 저장소 루트 (Yo-Yak)
# 이미 .env가 있으면 덮어쓰지 않습니다.
if (-not (Test-Path .env)) { Copy-Item .env.example .env } else { ".env가 이미 있어 그대로 둡니다" }   # ✅ 검증
```

- 값을 바꾸지 않아도 됩니다. `.env.example`의 로컬 기본값으로 뜹니다.
- 루트 `.env`는 **docker compose가 DB 계정을 만들 때** 읽는 파일입니다. AI 서버가 읽는 `ai/.env`와 다릅니다 ([5장](#5-aienv-설정)).

| 키 | 뜻 |
| --- | --- |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | PostgreSQL 계정 (DB 이름은 `yoyak`으로 고정) |
| `NEO4J_PASSWORD` | Neo4j `neo4j` 계정 비밀번호 (8자 이상) |

### 3-2. DB 실행 **[필수]**

```powershell
# 📂 위치: 저장소 루트
docker compose up -d postgres neo4j   # ✅ 검증
docker compose ps                     # ✅ 검증: postgres가 "(healthy)", neo4j가 "Up"이면 준비 끝
```

처음 뜰 때 스키마 → 공통 시드 → 매핑표 → 영양제·시연 데이터가 **자동으로** 들어갑니다 ([`data/schema/docker-init.sh`](../data/schema/docker-init.sh)). 별도 적재 명령은 필요 없습니다.

| DB | 주소 | 계정 |
| --- | --- | --- |
| PostgreSQL 16 (+ pgvector, pg_trgm) | `localhost:5432`, DB `yoyak` | 루트 `.env`의 `POSTGRES_USER` / `POSTGRES_PASSWORD` |
| Neo4j 5 Community | 브라우저 <http://localhost:7474>, Bolt `bolt://localhost:7687` | `neo4j` / 루트 `.env`의 `NEO4J_PASSWORD` |

### 3-3. DB 계정과 비밀번호는 어떻게 정해지나 **[꼭 읽기]**

- **별도 DB 계정을 만들 필요는 없습니다.** 컨테이너가 **처음 뜰 때(볼륨이 비어 있을 때) 한 번만** 루트 `.env` 값으로 계정을 만듭니다.
- 그래서 DB를 한 번 띄운 뒤 **루트 `.env`의 비밀번호만 고쳐서는 DB 비밀번호가 바뀌지 않습니다.** 볼륨에 저장된 계정 정보가 그대로 쓰이기 때문입니다.
- **로컬 기본값을 계속 쓰는 것을 권장합니다.** 로컬 전용 계정이고, 배포 계정은 따로 관리합니다 (11장).

#### 비밀번호를 꼭 바꿔야 할 때 (데이터 유지) **[선택]**

**볼륨을 지우지 않고** DB 안에서 비밀번호를 바꿀 수 있습니다. 바꾼 뒤에도 데이터는 그대로 남습니다.

✅ 변경 후에도 데이터는 유지되고, 예전 비밀번호는 거부되며, 컨테이너를 재시작해도 새 비밀번호가 유지됩니다. 아래 대화형 입력 화면은 ⚠️ 미검증입니다.

**PostgreSQL**

```powershell
# 📂 위치: 저장소 루트
docker compose exec postgres sh -c 'psql -U $POSTGRES_USER -d yoyak'
```

psql 화면에서 `\password`를 입력하고 새 비밀번호를 두 번 입력한 뒤 `\q`로 나옵니다. 비밀번호가 화면과 PowerShell 기록에 남지 않습니다.

**Neo4j**: 브라우저 <http://localhost:7474>에서 현재 비밀번호로 로그인한 뒤 `:server change-password`를 입력해 바꿉니다 (⚠️ 미검증). cypher-shell을 쓸 때는 `system` 데이터베이스에서 아래 문장을 실행합니다 (✅ 검증).

```cypher
// system 데이터베이스에서 실행
ALTER CURRENT USER SET PASSWORD FROM '현재 비밀번호' TO '새 비밀번호';
```

**바꾼 뒤 꼭 할 일**

1. 루트 `.env`의 `POSTGRES_PASSWORD` 또는 `NEO4J_PASSWORD`를 새 값으로 고칩니다. 다음에 DB를 새로 만들 때와 문서 기준을 맞추기 위해서입니다.
2. `ai/.env`의 `DATABASE_URL` 또는 `NEO4J_PASSWORD`를 새 값으로 고치고 AI 서버를 재시작합니다.
3. 실행 중인 컨테이너의 환경변수에는 예전 값이 남아 있습니다. 그래서 3-4의 Neo4j 확인 명령(환경변수를 읽는 방식)이 실패할 수 있습니다. 루트 `.env`를 고친 뒤 `docker compose up -d postgres neo4j`를 다시 실행하면 컨테이너가 새 설정으로 다시 만들어지고, 볼륨(데이터)은 그대로 남습니다 (⚠️ 미검증).

### 3-4. 데이터가 들어갔는지 확인 **[권장]**

아래 명령은 **계정과 비밀번호를 컨테이너 안의 환경변수에서 읽기 때문에**, 비밀번호를 직접 치지 않고 PowerShell 기록에도 남지 않습니다. PowerShell 5.1이 안쪽 큰따옴표를 지우는 문제가 있어서, 쿼리는 파이프(`|`)로 넘깁니다.

```powershell
# 📂 위치: 저장소 루트
'select extname, extversion from pg_extension order by 1;' | docker compose exec -T postgres sh -c 'psql -U $POSTGRES_USER -d yoyak'                                          # ✅ 검증: pg_trgm, plpgsql, vector
'select count(*) as tables from information_schema.tables where table_schema = current_schema();' | docker compose exec -T postgres sh -c 'psql -U $POSTGRES_USER -d yoyak'   # ✅ 검증
'RETURN 1 AS ok;' | docker compose exec -T neo4j sh -c 'cypher-shell -u neo4j -p ${NEO4J_AUTH#neo4j/}'                                                                       # ✅ 검증: ok / 1
'MATCH (n) RETURN count(n) AS nodes;' | docker compose exec -T neo4j sh -c 'cypher-shell -u neo4j -p ${NEO4J_AUTH#neo4j/}'                                                   # ✅ 검증
```

| 확인 | 현재 개발 시점의 값 (2026-12-14, `dev` 기준) |
| --- | --- |
| 확장 | `pg_trgm`, `plpgsql`, `vector` |
| 테이블 수 | 37 |
| Neo4j 노드 수 | 0 |

- **테이블 37개와 노드 0개는 지금 시점의 값입니다.** 스키마가 바뀌거나 적재 스크립트(`data/load/`, 작성 예정)로 그래프를 넣으면 달라집니다. 숫자가 다르면 먼저 최신 `dev`를 받았는지 확인하세요.
- Neo4j 확인 명령은 컨테이너를 처음 만들 때의 비밀번호를 씁니다. 3-3처럼 DB 안에서 비밀번호를 바꿨다면 실패할 수 있습니다. 이때는 브라우저 <http://localhost:7474>에서 확인하세요.

### 3-5. DB 멈추기 / 다시 켜기

```powershell
# 📂 위치: 저장소 루트
docker compose stop    # ⚠️ 미검증: 컨테이너만 멈춤. 데이터는 그대로
docker compose start   # ⚠️ 미검증: 다시 켜기
```

두 컨테이너는 `restart: unless-stopped`라서, `stop`으로 멈추지 않았다면 **Docker Desktop을 켜면 자동으로 다시 뜹니다.**

### 3-6. ⚠️ DB를 처음 상태로 되돌리기 (데이터 삭제) **[선택, 주의]**

```powershell
# 📂 위치: 저장소 루트
# ⚠️ 경고: -v 옵션은 DB 볼륨을 지웁니다. 내 PC의 로컬 DB 데이터가 전부 사라집니다.
docker compose down -v
docker compose up -d postgres neo4j
```

스키마나 시드가 바뀌어 **로컬 DB를 처음부터 다시 만들어야 할 때만** 씁니다. 비밀번호 변경 때문에 쓸 필요는 없습니다 (3-3). 직접 적재하거나 만든 데이터가 있다면 먼저 팀에 확인하세요. `-v`가 없는 `docker compose down`은 컨테이너만 지우고 데이터(볼륨)는 남깁니다.

## 4. Python 가상환경과 라이브러리

### 4-1. 왜 `.venv`를 쓰고, 왜 경로를 직접 쓰나

- `ai/.venv`는 **이 프로젝트만 쓰는 Python**입니다. 여기에 라이브러리를 깔아야 다른 프로젝트나 conda 환경과 섞이지 않습니다.
- 이 문서는 `activate` 대신 **`.\.venv\Scripts\python.exe`를 직접 쓰는 방식**을 기본으로 합니다.
  - conda 환경이 켜져 있어도 상관없이 항상 프로젝트 Python이 실행됩니다.
  - PowerShell 스크립트 실행 정책 오류(`Activate.ps1`을 실행할 수 없음)를 피합니다.
  - conda 환경은 건드리지 않습니다. `conda deactivate`도 필요 없습니다.

👤 conda 환경(`pystudy_env`)이 켜진 VS Code 터미널에서 이 방식으로 FastAPI 서버가 정상 실행되는 것을 확인했습니다. `docs/dev-environment.md` 8번의 activate 방식도 같은 `.venv`를 쓰므로 결과는 같습니다.

### 4-2. 가상환경 만들기 **[필수, 처음 한 번]**

```powershell
# 📂 위치: 저장소 루트/ai
py -3.12 -m venv .venv                                                   # ✅ 검증
.\.venv\Scripts\python.exe -c "import sys; print(sys.executable); print(sys.version.split()[0])"   # ✅ 검증
# 결과가 ...\Yo-Yak\ai\.venv\Scripts\python.exe 와 3.12.x 이면 정상
```

> 지금 쓰는 `python`이 어느 것인지 궁금하면 `python -c "import sys; print(sys.executable)"`를 실행해 보세요. conda가 켜져 있으면 conda 경로가 나옵니다. **이 프로젝트 명령은 항상 `.\.venv\Scripts\python.exe`로 시작**하면 헷갈릴 일이 없습니다.

<details>
<summary>[선택] 매번 경로를 쓰기 싫다면: 가상환경 활성화</summary>

```powershell
# 📂 위치: 저장소 루트/ai
.\.venv\Scripts\Activate.ps1     # ⚠️ 미검증
# 프롬프트 앞에 (.venv)가 붙으면 python, pip가 .venv 것을 씁니다. 끝낼 때: deactivate
```

"이 시스템에서 스크립트를 실행할 수 없으므로" 오류가 나면 직접 경로 방식을 쓰세요. conda가 켜진 터미널에서 활성화하면 두 환경 표시가 겹쳐 보일 수 있으니, 이 경우에도 직접 경로 방식을 권장합니다.
</details>

### 4-3. 라이브러리 설치 **[필수]**

버전은 [`pyproject.toml`](pyproject.toml)에 `docs/dev-environment.md` 3-2와 같게 고정되어 있습니다. **`pip`도 항상 `.venv`의 Python으로 실행합니다** (`pip install ...`만 치면 conda나 다른 Python에 설치될 수 있음).

```powershell
# 📂 위치: 저장소 루트/ai
.\.venv\Scripts\python.exe -m pip install --upgrade pip      # ✅ 검증
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"        # ✅ 검증: 일반 개발용 (서버 + ruff·pytest)
.\.venv\Scripts\python.exe -m pip check                      # ✅ 검증: "No broken requirements found."
```

| 설치 대상 | 명령 (📂 저장소 루트/ai) | 언제 |
| --- | --- | --- |
| 일반 개발 | `.\.venv\Scripts\python.exe -m pip install -e ".[dev]"` | 모두 |
| 평가(RAGAS) 추가 | `.\.venv\Scripts\python.exe -m pip install -e ".[dev,eval]"` | 평가 작업(`/ai/eval`)을 할 때만. 패키지가 많이 늘어남. ⚠️ 의존성 충돌이 없는 것만 확인 |

- `-e`는 "편집 모드"입니다. 코드를 고쳐도 다시 설치할 필요가 없습니다. **`ai/pyproject.toml`이 바뀌었을 때만** 다시 실행하세요.
- 설치 중 `BuildBackendWarning: Editable installation` 경고가 보여도 정상입니다.

### 4-4. VS Code가 `.venv`를 쓰게 하기 **[권장]**

1. VS Code에서 저장소 폴더(Yo-Yak)를 엽니다.
2. `Ctrl+Shift+P` → **Python: Select Interpreter** → **Enter interpreter path...**
3. `.\ai\.venv\Scripts\python.exe`를 입력합니다 (`ai` 폴더만 열었다면 `.\.venv\Scripts\python.exe`).
4. 오른쪽 아래 상태 표시줄에 `3.12.x ('.venv')`가 보이면 완료입니다.

이걸 안 하면 `pyproject.toml`에 "Package `fastapi` is not installed" 같은 힌트가 뜹니다. 설치·실행에는 영향이 없지만 코드 자동완성이 안 됩니다.

---

## 5. `ai/.env` 설정

### 5-1. 루트 `.env`와 `ai/.env`의 차이

| 파일 | 누가 읽나 | 내용 |
| --- | --- | --- |
| 루트 `.env` | docker compose | DB를 **만들 때** 쓸 계정 |
| `ai/.env` | AI 서버 ([`app/core/config.py`](app/core/config.py)) | AI 서버가 DB에 **접속할 때** 쓸 정보 + 각종 키 |

**두 파일의 DB 계정·비밀번호가 같아야** AI 서버가 DB에 붙습니다. 둘 다 Git에 올라가지 않습니다 (`.gitignore`).

### 5-2. 만들기 **[필수, 처음 한 번]**

```powershell
# 📂 위치: 저장소 루트/ai
if (-not (Test-Path .env)) { Copy-Item .env.example .env } else { "ai/.env가 이미 있어 그대로 둡니다" }   # ✅ 검증
notepad .env
```

메모장에서 **`NEO4J_PASSWORD=` 뒤에 루트 `.env`의 `NEO4J_PASSWORD` 값**을 적고 저장합니다. 루트 `.env`의 PostgreSQL 계정을 바꿨다면 `DATABASE_URL`도 맞춥니다. `ai/.env`를 고친 뒤에는 서버를 다시 시작해야 반영됩니다.

### 5-3. 환경변수 설명

목록 기준은 `docs/dev-environment.md` 9번이고, `INTERNAL_API_KEY`는 git-convention 8.1 기준으로 추가했습니다. 실제 연동용 값의 설정·공유는 정종일 담당입니다 (9-2). **키는 개인적으로 받고, 채팅방에 올리지 않습니다.** 빈 값(`KEY=`)은 "설정 안 함"으로 처리됩니다.

| 변수 | 용도 | 로컬에서 비워 둬도 되나 |
| --- | --- | --- |
| `INTERNAL_API_KEY` | 메인 서버 → AI 서버 호출 인증 키 (헤더 `X-Internal-Api-Key`와 비교) | 비우면 서버 설정 오류로 보고 **서버 간 API를 모두 500 `INTERNAL_SERVER_ERROR`로 거부**. 헬스 체크는 영향 없음. 개인 테스트 키는 5-5 |
| `OPENAI_API_KEY` | OpenAI 호출 (인식·상담·임베딩) | 비워도 서버·헬스 체크·테스트 가능. OpenAI를 쓰는 기능만 안 됨 |
| `OPENAI_MODEL` | 사용할 모델 이름 (팀 값 `gpt-6-luna`, `ai/.env.example`) | OpenAI 기능 개발 시. 사용법은 8-9 |
| `OPENAI_EMBEDDING_MODEL` | 임베딩 모델 (기본 `text-embedding-3-large`, 12/14 결정) | 기본값 사용 |
| `OPENAI_EMBEDDING_DIMENSIONS` | 임베딩 차원 (기본 `1536`). `schema.sql`의 `VECTOR(1536)`과 같아야 함 | 기본값 사용 |
| `DATABASE_URL` | PostgreSQL 접속 주소 (`postgresql://계정:비밀번호@localhost:5432/yoyak`) | **필요** (없으면 헬스 체크 DOWN) |
| `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD` | Neo4j 접속 정보 | 비밀번호 **필요** (없으면 헬스 체크 DOWN) |
| `DATA_GO_KR_SERVICE_KEY` | 공공데이터포털 (e약은요, 허가정보, DUR, 낱알식별) | 적재 작업 시 |
| `FOODSAFETY_API_KEY` | 식품안전나라 | 적재 작업 시 |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_HOST` | Langfuse (LLM 호출 기록) | 평가·추적 작업 시 |

### 5-4. `OPENAI_API_KEY`와 `INTERNAL_API_KEY`는 전혀 다른 키입니다

| | `OPENAI_API_KEY` | `INTERNAL_API_KEY` |
| --- | --- | --- |
| 방향 | AI 서버 → **OpenAI** | **메인 서버 → AI 서버** |
| 누가 발급 | OpenAI (비용 발생) | 팀이 정한 임의의 비밀 문자열 |
| 없으면 | OpenAI 기능만 실패 | 서버 간 API 전부 거부 |

**OpenAI 키 없이 할 수 있는 것:** 서버 실행, Swagger, SYS-01, 공통 코드, 모든 테스트, DB·그래프·검색(pg_trgm, BM25, Neo4j) 로직 개발. **필요한 것:** 약봉투 인식, 상담 답변, 임베딩 생성.

### 5-5. 개인 로컬 테스트용 키와 서버 연동용 키

`INTERNAL_API_KEY`는 쓰는 상황에 따라 두 가지로 나눠 생각하면 편합니다.

| | 개인 로컬 테스트용 | 서버 연동용 |
| --- | --- | --- |
| 언제 | 내 PC에서 혼자 Swagger·`curl.exe`로 서버 간 API를 시험할 때 | 메인 서버(Spring)와 AI 서버를 실제로 연결할 때 |
| 값 | 내가 만든 임의의 문자열 | 메인 서버 설정과 **같은 값**. 환경변수 담당(정종일)에게 받음 (9-2) |
| 넣는 곳 | 내 `ai/.env`만 | `ai/.env`와 메인 서버 설정 둘 다 (배포는 EC2 환경변수 또는 SSM, 11장) |
| 공유 | 공유하지 않음. 커밋 금지 | 채팅방에 올리지 않고 개인에게 전달 |

```powershell
# 📂 위치: 저장소 루트/ai — 개인 테스트 키 만들기 (✅ 검증)
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

- 출력된 값을 `ai/.env`의 `INTERNAL_API_KEY=` 뒤에 붙이고 서버를 재시작합니다.
- Swagger에서 서버 간 API를 열면 `X-Internal-Api-Key` 입력칸이 보입니다. 같은 값을 넣어 **Execute**합니다.
- pytest는 `ai/.env`를 읽지 않고 테스트 전용 가짜 키를 씁니다. 그래서 이 값과 상관없이 통과합니다.

## 6. 서버 실행과 확인

### 6-1. 실행 / 종료

```powershell
# 📂 위치: 저장소 루트/ai
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000   # ✅ 검증
```

- `--reload`는 코드를 저장하면 서버가 자동으로 다시 시작되게 합니다.
- **종료:** 서버를 띄운 터미널에서 `Ctrl+C`.
- 터미널을 그냥 닫거나 강제 종료하면 `--reload`의 하위 프로세스가 남아 8000 포트를 계속 잡을 수 있습니다 ([12장](#12-자주-생기는-문제)).

### 6-2. Swagger에서 확인

1. 브라우저에서 <http://localhost:8000/docs> 를 엽니다 (✅ 검증: HTTP 200). 화면 스크립트를 인터넷(CDN)에서 받아오므로 인터넷 연결이 필요합니다.
2. **시스템** 그룹의 `GET /ai/v1/health` → **Try it out** → **Execute**
3. 아래 Responses에서 상태 코드와 본문을 봅니다. SYS-01은 인증이 없으므로 헤더를 넣지 않습니다.

### 6-3. SYS-01 직접 호출

```powershell
curl.exe -i http://localhost:8000/ai/v1/health   # ✅ 검증: 상태 줄·헤더·본문을 함께 출력
```

> PowerShell의 `curl`은 `Invoke-WebRequest`의 별칭이라 결과가 다르게 나옵니다. **`curl.exe`**라고 써 주세요. `-i`를 붙이면 첫 줄에서 HTTP 상태 코드(200/503)를 바로 볼 수 있습니다.

**정상 (HTTP 200)**

```text
HTTP/1.1 200 OK
server: uvicorn
content-type: application/json

{"success":true,"data":{"status":"UP","components":{"postgres":"UP","neo4j":"UP","openaiKey":"MISSING"},"version":"0.1.0"},"message":"정상이에요."}
```

**DB에 접속하지 못할 때 (HTTP 503)**: 약 3초 뒤 첫 줄이 `HTTP/1.1 503 Service Unavailable`이고 본문은 아래와 같습니다.

```json
{"success":false,"data":{"status":"DOWN","components":{"postgres":"DOWN","neo4j":"DOWN","openaiKey":"MISSING"},"version":"0.1.0"},"message":"잠시 후 다시 시도해 주세요.","errorCode":"AI_UNAVAILABLE"}
```

SYS-01은 실패(503)여도 `data`에 구성요소별 상태를 담습니다. 공통 실패 형식(`data: null`)의 예외로, SYS-01에만 적용됩니다 (9-1).

| 값 | 뜻 |
| --- | --- |
| `UP` | 해당 DB에 실제로 `SELECT 1` / `RETURN 1`을 보내 3초 안에 응답을 받음 |
| `DOWN` | 접속 정보 없음, 접속 실패, 3초 시간 초과 중 하나. 원인은 **서버 로그**에만 남음 |
| `CONFIGURED` | `OPENAI_API_KEY`에 값이 있음 (OpenAI를 호출해 보지는 않음, 키 값도 돌려주지 않음) |
| `MISSING` | `OPENAI_API_KEY`가 비어 있음. 로컬에서는 MISSING이어도 전체 `status`는 UP일 수 있음 (배포 환경 기준은 9-3에서 검토) |
| `status` | postgres·neo4j 중 하나라도 DOWN이면 DOWN, HTTP 503 |

## 7. 테스트와 코드 검사

```powershell
# 📂 위치: 저장소 루트/ai
.\.venv\Scripts\python.exe -m pytest -q                      # ✅ 검증: 모두 passed (실제 DB·OpenAI 없이 돌아감)
.\.venv\Scripts\python.exe -m ruff check app tests           # ✅ 검증: All checks passed!
.\.venv\Scripts\python.exe -m ruff format --check app tests  # ✅ 검증: 고칠 파일이 없는지만 확인
.\.venv\Scripts\python.exe -m ruff format app tests          # 포맷 자동 정리 (PR 전에)
```

- 테스트는 내 PC의 `ai/.env`와 환경변수를 읽지 않도록 막혀 있습니다 ([`tests/conftest.py`](tests/conftest.py)). 그래서 키가 없어도 같은 결과가 나옵니다.
- PR을 올리기 전에 pytest와 ruff를 둘 다 통과시켜 주세요.

---

## 8. 공통 코드 사용 가이드 (새 API 만들기)

### 8-1. 폴더 구조

```text
ai/
├─ app/
│  ├─ main.py              앱 생성(create_app), 예외 처리·로그·라우터 등록, 종료 처리(lifespan)
│  ├─ core/                공통 (가능하면 직접 고치지 말고 유지수와 협의)
│  │  ├─ config.py           환경변수 → Settings, get_settings()
│  │  ├─ exceptions.py       ErrorCode, AppException, 공통 예외 처리, 500 처리 미들웨어
│  │  ├─ security.py         서버 간 인증 InternalApiKey
│  │  └─ logging_config.py   로그 형식, 접근 로그에서 쿼리 문자열 제거
│  ├─ routers/             URL과 요청·응답만 (로직 X)        예: health.py
│  ├─ services/            실제 로직 (DB 조회, 계산)          예: health_service.py
│  ├─ schemas/             요청·응답 모양 (Pydantic)          예: common.py, health.py
│  ├─ clients/             외부 호출. OpenAI는 반드시 여기 공통 모듈로만 (8-9)
│  ├─ graph/               LangGraph 상담 흐름 (노드 이름은 동사로 시작)
│  ├─ retrieval/           검색 (하이브리드, 그래프 조회)
│  └─ prompts/             프롬프트 파일 (코드 문자열에 넣지 않음)
├─ eval/                   평가 실험 (결과는 /docs)
├─ tests/                  pytest
├─ pyproject.toml          라이브러리·버전, ruff·pytest 설정
└─ .env.example            ai/.env 견본 (값 없음)
```

**한 API = 스키마 + 서비스 + 라우터 + 테스트** 네 조각으로 나눕니다. 라우터는 얇게, 로직은 서비스에 둡니다.

### 8-2. 담당 영역과 연결 지점

담당은 [`.claude/skills/yoyak-conventions/SKILL.md`](../.claude/skills/yoyak-conventions/SKILL.md) 1번 기준입니다. API 명세는 [`docs/api/`](../docs/api/README.md)에서 확인하세요.

| 담당 | 영역 | 주로 만드는 곳 |
| --- | --- | --- |
| 유지수 | 구조·서버 간 API·인식·마스킹, OpenAI 공통 모듈 | `core/`, `clients/`, 인식(REG-09·10) |
| 김규리 | 상담 흐름 | `graph/`, `prompts/`, 상담(CHT-06) |
| 한수민 | 검색·그래프·확인 API | `retrieval/`, 확인(SAF-01~03, SUP-01, DIS-01, DRG-01·02, SRC-01) |
| 김성은 | 검증·평가 | `graph/`의 검증 노드, `eval/` |

모든 서버 간 API는 `main.py`의 `create_app()`에 `app.include_router(...)` 한 줄로 붙입니다. `core/`의 공통 코드를 바꿔야 하면 바꾸기 전에 담당자와 이야기해 주세요.

### 8-3. 공통 설정 쓰기

```python
from typing import Annotated
from fastapi import Depends
from app.core.config import Settings, get_settings


def get_my_service(settings: Annotated[Settings, Depends(get_settings)]) -> "MyService":
    return MyService(settings)


# 키는 SecretStr입니다. 실제 값이 필요할 때만 꺼내고, 로그·응답에 넣지 않습니다.
settings.openai_api_key  # None이면 설정 안 됨
settings.openai_api_key.get_secret_value()
```

새 환경변수가 필요하면 `Settings`에 필드를 추가하고 `ai/.env.example`에 키 이름을 적습니다. 공통 환경변수를 추가할 때는 환경변수 담당과 먼저 맞춥니다 (9-2).

### 8-4. 공통 응답과 예외 처리

```python
from app.schemas.common import ApiResponse, CamelModel
from app.core.exceptions import AppException, ErrorCode


class DrugItem(CamelModel):  # CamelModel: 파이썬 item_seq → JSON itemSeq
    item_seq: str


# 성공: {"success": true, "data": ..., "message": ...}
return ApiResponse.ok(data, "조회했어요.")
# 실패: 400 {"success": false, "data": null, "message": "입력 값을 확인해 주세요.", "errorCode": "INVALID_INPUT"}
raise AppException(ErrorCode.INVALID_INPUT)
```

- 입력 검증 실패(쿼리·본문 타입 오류 등)는 자동으로 400 `INVALID_INPUT`이 됩니다.
- 예상 못 한 오류는 자동으로 500 공통 응답이 되고, 로그에는 `errorId`, 경로, 예외 종류, 발생 위치만 남습니다. 없는 경로는 404 `NOT_FOUND`, 허용되지 않은 메서드는 405 `METHOD_NOT_ALLOWED`(`Allow` 헤더 유지)입니다 (9-1).
- 지금 있는 errorCode는 `INVALID_INPUT`(400), `INTERNAL_KEY_INVALID`(401), `NOT_FOUND`(404), `METHOD_NOT_ALLOWED`(405), `INTERNAL_SERVER_ERROR`(500), `AI_UNAVAILABLE`(503)입니다. 새 코드는 **API 명세서에 있는지 먼저 확인**하고 `ErrorCode`에 `(상태 코드, 정책정의서 8번 문구)`로 추가합니다. 명세에 없으면 추가하기 전에 팀에 알립니다.
- `message`는 정책정의서 8번 문구를 그대로 씁니다. 내부 오류 내용을 넣지 않습니다.
- 자동 camelCase 변환이 이상한 이름을 만들 때가 있습니다 (예: `neo4j` → `neo4J`). 명세와 다른 필드명이 나오면 `Field(alias="neo4j")`처럼 직접 지정하세요 ([`schemas/health.py`](app/schemas/health.py)).

### 8-5. 서버 간 인증 붙이기

```python
from fastapi import APIRouter
from app.core.security import InternalApiKey

router = APIRouter(prefix="/ai/v1", tags=["..."], dependencies=[InternalApiKey])
```

- 이 라우터의 모든 API는 헤더 `X-Internal-Api-Key`가 서버의 `INTERNAL_API_KEY`와 같아야 통과합니다.
- 헤더 없음과 값 다름은 같은 401 `INTERNAL_KEY_INVALID`입니다.
- 원인은 서버 로그(`reason=HEADER_MISSING / KEY_MISMATCH / SERVER_KEY_NOT_CONFIGURED`)에서만 구분됩니다.
- AI 서버에 `INTERNAL_API_KEY`가 설정되지 않았으면 서버 설정 오류로 보고 500 `INTERNAL_SERVER_ERROR`로 모든 요청을 거부합니다. 인증을 건너뛰지 않습니다.
- **SYS-01(헬스 체크)처럼 명세에 "인증 불필요"인 API에만 빼세요.**

### 8-6. 새 API 예시

> ✅ 아래 예시와 8-7 테스트는 그대로 실행해 통과하는 것을 확인했습니다. 경로 `/ai/v1/examples/drugs`와 문구는 **설명용 예시**입니다. 실제 API는 `docs/api/`의 명세대로 만드세요.

```python
# app/schemas/drug_example.py
from app.schemas.common import CamelModel


class DrugItem(CamelModel):
    item_seq: str
    item_name: str
```

```python
# app/services/drug_example_service.py
from app.core.config import Settings
from app.core.exceptions import AppException, ErrorCode
from app.schemas.drug_example import DrugItem


class DrugExampleService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def search(self, keyword: str) -> list[DrugItem]:
        if not keyword.strip():
            raise AppException(ErrorCode.INVALID_INPUT)
        return [DrugItem(item_seq="200000001", item_name=f"{keyword} 예시")]
```

```python
# app/routers/drug_example.py
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.security import InternalApiKey
from app.schemas.common import ApiResponse
from app.schemas.drug_example import DrugItem
from app.services.drug_example_service import DrugExampleService

router = APIRouter(prefix="/ai/v1", tags=["예시"], dependencies=[InternalApiKey])


def get_drug_example_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> DrugExampleService:
    return DrugExampleService(settings)


@router.get("/examples/drugs", response_model=ApiResponse[list[DrugItem]])
async def search_drugs(
    keyword: str,
    service: Annotated[DrugExampleService, Depends(get_drug_example_service)],
) -> ApiResponse[list[DrugItem]]:
    items = await service.search(keyword)
    return ApiResponse.ok(items, "조회했어요.")
```

```python
# app/main.py — 위쪽 import에 새 라우터 모듈을 추가하고
from app.routers import drug_example, health

# create_app() 안, 기존 include_router 아래에 한 줄 추가
    app.include_router(health.router)
    app.include_router(drug_example.router)
```

### 8-7. 테스트 예시

```python
# tests/test_drug_example.py
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.routers.drug_example import router
from tests.conftest import make_settings

TEST_KEY = "test-internal-key"  # 테스트 전용 가짜 키


def make_client() -> TestClient:
    app = create_app()
    app.include_router(router)  # main.py에 이미 붙였다면 이 줄은 필요 없음
    # 내 PC의 ai/.env 대신 테스트용 설정을 쓴다
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_KEY
    )
    return TestClient(app)


def test_requires_internal_key():
    response = make_client().get(
        "/ai/v1/examples/drugs", params={"keyword": "타이레놀"}
    )
    assert response.status_code == 401
    assert response.json()["errorCode"] == "INTERNAL_KEY_INVALID"


def test_returns_common_response():
    response = make_client().get(
        "/ai/v1/examples/drugs",
        params={"keyword": "타이레놀"},
        headers={"X-Internal-Api-Key": TEST_KEY},
    )
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": [{"itemSeq": "200000001", "itemName": "타이레놀 예시"}],
        "message": "조회했어요.",
    }
```

- DB·OpenAI 같은 외부 의존은 `dependency_overrides`로 가짜 서비스로 바꾸거나 `monkeypatch`로 막습니다. 예시는 [`tests/test_health_service.py`](tests/test_health_service.py)를 참고하세요.
- 비동기 함수를 직접 테스트할 때는 `@pytest.mark.asyncio`를 붙입니다.

### 8-8. 로그 규칙 (코드 컨벤션 8번)

```python
import logging

logger = logging.getLogger(__name__)  # app.* 로거는 시간·수준·모듈 형식으로 출력됨

logger.info("검색 완료: resultCount=%s", len(items))  # 식별자와 처리 결과만
logger.warning("외부 호출 실패: component=%s, type=%s", "dur", type(exc).__name__)
```

**남기지 않는 것:** 건강 정보(질환·알레르기·임신·수유·복용 약 이름), 약봉투 사진, 상담 원문, 이름·연락처, 기기 토큰, API 키, DB 접속 문자열, 요청 본문, **예외 메시지(`str(exc)`)** (DB 주소나 요청 값이 섞일 수 있음).

- uvicorn 접근 로그의 쿼리 문자열(`?q=...`)은 자동으로 지워집니다.
- 디버깅용 `print`나 로그는 PR 전에 지웁니다.

### 8-9. OpenAI 공통 호출 모듈

OpenAI는 **반드시 [`app/clients/openai_client.py`](app/clients/openai_client.py)의 함수로만** 부릅니다. SDK(`AsyncOpenAI`)를 직접 만들지 않습니다. 개인정보 마스킹은 [`app/clients/masking.py`](app/clients/masking.py)에 있습니다.

| 함수 | 하는 일 | 돌려주는 값 |
| --- | --- | --- |
| `generate_text` | 글 생성 | `str` |
| `parse_structured` | 글이나 사진을 읽어 정해진 형식으로 받기 | `schema`로 넘긴 Pydantic 객체 |
| `call_with_tools` | 모델이 도구를 고르거나 답을 쓰기 (도구 실행은 부르는 쪽) | `ToolTurn` |
| `embed_texts` | 임베딩 | `list[list[float]]` (입력 순서, 1536차원) |
| `mask_text` | 개인정보 마스킹 (OpenAI를 부르지 않음) | `str` |

#### 먼저 알아둘 것: 마스킹과 전송 제외는 다릅니다

- **마스킹**은 글 속의 이름·번호를 `[이름]`처럼 바꾸는 것입니다. 공통 모듈이 일부를 해 줍니다.
- **전송 제외**는 필요 없는 정보를 아예 보내지 않는 것입니다. **공통 모듈은 불필요한 DB 필드를 빼 주지 않습니다.**

그래서 **부르는 쪽이 필요한 정보만 골라서** 넘겨야 합니다. DB 행이나 요청 객체를 통째로 글로 바꿔 넘기지 마세요. 질환·알레르기·임신 여부 같은 건강정보는 마스킹 대상이 아니어서, 넘기면 그대로 전송됩니다.

| 넘기는 곳 | 공통 모듈이 해 주는 것 | 부르는 쪽이 할 일 |
| --- | --- | --- |
| `user_input`, `history` | 이름·주민번호·연락처·병원명 자동 마스킹 | 사용자가 쓴 글은 여기로 넘기기 |
| `context` | 주민번호·연락처만 가리는 안전망 | 필요한 정보만 고르고, 사용자 데이터로 만든 글은 `mask_text`를 먼저 적용 |
| `instructions` | 없음 | 사용자 글을 섞지 않기 |
| `image` | 없음 | 개인정보를 제거한 사진만 넘기기 |
| `embed_texts(..., mask=False)` | **없음 (안전망도 없음)** | 개인정보가 없는 것으로 확인된 공공데이터에만 쓰기 |

#### 글 생성: `generate_text`

```python
from app.clients.masking import mask_text
from app.clients.openai_client import ChatTurn, generate_text

# 실제 프롬프트는 app/prompts/ 파일에 둡니다
ANSWER_PROMPT = "참고 자료 안에서만 답하세요."
ANSWER_TIMEOUT = 8.0  # 초. 예시 값입니다


async def write_answer(question: str, document: str, dose_record: str) -> str:
    return await generate_text(
        instructions=ANSWER_PROMPT,
        user_input=question,
        # 공공 문서는 그대로, 사용자 기록으로 만든 글은 마스킹해서 넣습니다
        context="\n".join([document, mask_text(dose_record)]),
        history=[ChatTurn(role="user", content="이전 질문")],
        timeout=ANSWER_TIMEOUT,
    )
```

#### 정해진 형식으로 받기: `parse_structured`

```python
from enum import StrEnum

from pydantic import BaseModel

from app.clients.openai_client import parse_structured


class ExampleIntent(StrEnum):
    SYMPTOM = "SYMPTOM"
    RECORD = "RECORD"


class IntentResult(BaseModel):
    intent: ExampleIntent


class LabelResult(BaseModel):
    product_name: str | None  # 못 읽을 수 있는 값은 None을 허용합니다


async def classify(question: str) -> ExampleIntent:
    result = await parse_structured(
        instructions="질문의 의도를 고르세요.",
        schema=IntentResult,
        user_input=question,
        timeout=5.0,
    )
    return result.intent


async def read_label(image: bytes) -> LabelResult:
    return await parse_structured(
        instructions="사진에서 제품 이름을 읽으세요.",
        schema=LabelResult,
        image=image,  # 개인정보를 제거한 사진만
        image_media_type="image/jpeg",  # 또는 "image/png"
        timeout=15.0,
    )
```

- `user_input`과 `image` 중 하나는 꼭 넘깁니다. 둘 다 넘겨도 됩니다.
- 스키마의 모든 칸은 필수로 두고, 없을 수 있는 값은 `str | None`처럼 적습니다. `dict`처럼 칸 이름이 정해지지 않은 타입은 OpenAI가 거부할 수 있습니다.

#### 도구 고르기: `call_with_tools`

```python
from pydantic import BaseModel, Field

from app.clients.openai_client import call_with_tools
from app.clients.tool_calling import ToolStep, to_tool_spec


class FindDrug(BaseModel):
    """약 이름으로 약을 찾는다."""

    name: str = Field(description="사용자가 말한 약 이름")


TOOLS = [to_tool_spec("find_drug", FindDrug)]


async def answer(question: str) -> str:
    turn = await call_with_tools(
        instructions="도구로 확인한 내용으로만 답하세요.",
        user_input=question,
        tools=TOOLS,
        tool_choice="required",  # 도구를 꼭 고릅니다
        timeout=4.0,
    )
    # 도구 실행은 부르는 쪽이 합니다. 결과는 turn.calls와 같은 순서로 넣습니다
    outputs = tuple("찾은 약: ○○정" for _ in turn.calls)
    turn = await call_with_tools(
        instructions="도구로 확인한 내용으로만 답하세요.",
        user_input=question,
        tools=TOOLS,
        tool_choice="none",  # 답만 씁니다
        steps=[ToolStep(turn, outputs)],
        timeout=4.0,
    )
    return turn.text
```

- 입력과 출력 형식은 [`app/clients/tool_calling.py`](app/clients/tool_calling.py)에 있습니다. 모델 회사가 달라도 같은 형식을 씁니다.
- 실행 결과(`outputs`)는 `context`처럼 **주민번호와 연락처만** 가립니다. 모델에 필요한 칸만 고르고, 사용자 기록으로 만든 글은 `mask_text`를 먼저 적용합니다.
- 호출 횟수와 전체 시간 제한은 부르는 쪽에서 관리합니다. 토큰과 비용은 호출마다 공통 모듈이 기록합니다.

#### 임베딩: `embed_texts`

```python
from app.clients.openai_client import embed_texts

BATCH_SIZE = 100  # 예시 값. 글 길이에 맞춰 조정합니다


async def embed_query(query: str) -> list[float]:
    [vector] = await embed_texts([query], timeout=5.0)  # 자동 마스킹
    return vector


async def embed_public_documents(chunks: list[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start : start + BATCH_SIZE]
        # mask=False: 개인정보가 없는 것으로 확인된 공공데이터에만
        vectors += await embed_texts(batch, mask=False, timeout=30.0)
    return vectors
```

- 빈 목록을 넘기면 OpenAI를 부르지 않고 빈 목록을 돌려줍니다.
- **한 번에 보낼 수 있는 양이 정해져 있습니다:** 글 2,048개, 글 하나에 8,192토큰, 합계 300,000토큰. 자동으로 나눠 주지 않으므로 긴 문서는 조각으로 나누고, 조각이 많으면 위 예시처럼 나눠 부릅니다.

#### 개인정보 마스킹: `mask_text`

```python
from app.clients.masking import mask_text

mask_text("홍길동님, 010-0000-0000, 가나다의원에서 받은 약이 어지러워요")
# "[이름]님, [연락처], [병원]에서 받은 약이 어지러워요"
```

대상은 정책정의서 4번의 이름, 주민번호, 연락처(이메일 포함), 병원명입니다. 정규표현식으로 찾기 때문에 **모든 개인정보를 지우지는 못합니다.**

| 놓치는 예 | 이유 |
| --- | --- |
| `저는 홍길동입니다`, `홍길동이 약 먹었어` | 단서(`○○님`, `환자명:` 등)가 없는 이름 |
| `홍길동 감기약` | 처방 이름처럼 사용자가 직접 쓴 글에 섞인 이름 |
| `세브란스에서 받은 약`, `사랑 이비인후과` | "병원"이 없거나 띄어 쓴 병원명 |

전체 목록은 [`tests/test_masking.py`](tests/test_masking.py)의 `KNOWN_MISSES`와 `KNOWN_FALSE_POSITIVES`에 있습니다.

#### `context` 안전망의 범위와 한계

- `context`에 남은 **주민번호와 연락처만** 가립니다. 이름·병원명·건강정보는 그대로 전송됩니다.
- 실제로 가리면 로그에 유형과 개수가 남습니다. 부르는 쪽에서 처리를 빠뜨렸다는 뜻이니 원인을 찾아 고쳐 주세요.
  `context에서 개인정보를 가림: operation=generate_text, types=CONTACT:1`
- 사용자가 직접 쓴 처방 이름이나 복용 기록이 `context`에 섞일 수 있습니다. 안전망을 믿지 말고 넣기 전에 고르고 가려 주세요.

#### `store=False`는 완전한 무보관이 아닙니다

`generate_text`와 `parse_structured`는 항상 `store=False`로 보냅니다. 응답을 OpenAI에 저장해 두고 다시 조회하는 기능을 끄는 설정입니다. 그래도 **입력과 응답이 OpenAI의 남용 감시 로그에 최대 30일 남을 수 있습니다.** 임베딩 API에는 이 설정이 없고, 감시 로그는 마찬가지로 남을 수 있습니다. 기준: [OpenAI 데이터 정책](https://developers.openai.com/api/docs/guides/your-data) (2026-12-15 확인)

#### 환경변수

| 변수 | 쓰는 곳 | 비어 있으면 |
| --- | --- | --- |
| `OPENAI_API_KEY` | 모든 호출 | 서버는 뜨고, 호출할 때 503 |
| `OPENAI_MODEL` | `generate_text`, `parse_structured` | `model`을 직접 넘기지 않으면 503. 팀에서 쓰는 값은 `gpt-6-luna` (`ai/.env.example`) |
| `OPENAI_EMBEDDING_MODEL`, `OPENAI_EMBEDDING_DIMENSIONS` | `embed_texts` | 빈 값으로 두지 말고 줄을 지우면 기본값 사용 (`text-embedding-3-large`, 1536) |

`model`, `temperature`, `max_output_tokens`는 호출할 때도 넘길 수 있습니다. `temperature`와 `max_output_tokens`는 비우면 보내지 않으므로 모델의 기본값이 적용됩니다.

#### 제한 시간과 재시도

- `timeout`(초)은 **호출마다 꼭** 넘깁니다. 연결부터 응답을 다 받을 때까지의 전체 시간입니다.
- 위 예시의 값은 확정된 기준이 아닙니다. 실제로 호출해 보면서 조정하세요. 상담은 전체 10초(사진이 있으면 20초), 약봉투 인식은 전체 20초 안에 끝나야 하므로 여러 번 부르면 합계를 맞춥니다.
- **자동 재시도는 하지 않습니다.** 필요하면 부르는 서비스에서 남은 시간을 보고 정합니다.

#### 오류 처리

| 상황 | 예외 | 따로 잡지 않으면 |
| --- | --- | --- |
| 키·모델 미설정, API 오류, 연결 실패, 시간 초과 | `DependencyUnavailableError` | 503 `AI_UNAVAILABLE` |
| 빈 응답, 답변 거절, 잘린 응답, 형식 불일치, 벡터 누락·차원 불일치 | `DependencyUnavailableError` | 503 `AI_UNAVAILABLE` |
| 잘못된 인자 (글과 사진이 모두 없음, 빈 글, 지원하지 않는 이미지 형식 등) | `ValueError`, `TypeError` | 500. 부르는 코드를 고칩니다 |

대체 동작이 있으면 서비스에서 잡아 처리합니다.

```python
from app.clients.openai_client import embed_texts
from app.core.exceptions import DependencyUnavailableError


async def embed_query_or_none(query: str) -> list[float] | None:
    try:
        [vector] = await embed_texts([query], timeout=5.0)
    except DependencyUnavailableError:
        return None  # 예: 키워드 검색 결과만 사용
    return vector
```

원인은 로그에서 확인합니다. 입력, 프롬프트, 응답, 키는 로그에 남지 않습니다.
`OpenAI 호출 실패: operation=generate_text, type=RateLimitError, status=429, code=rate_limit_exceeded, ...`

클라이언트는 처음 부를 때 한 번 만들어 재사용하고, 서버가 종료될 때 [`main.py`](app/main.py)의 `lifespan`이 닫습니다. 서버 밖(스크립트)에서 썼다면 끝날 때 `await close_openai_client()`를 부릅니다.

#### 테스트

테스트에서는 **실제 OpenAI를 부르지 않습니다.** [`tests/conftest.py`](tests/conftest.py)가 `ai/.env`의 실제 키를 쓰지 못하게 막습니다. 내 서비스를 테스트할 때는 **그 함수를 import한 모듈에서** 가짜로 바꿉니다.

```python
# tests/test_my_service.py — app/services/my_service.py가 generate_text를 import해 쓸 때
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import DependencyUnavailableError
from app.services import my_service


@pytest.mark.asyncio
async def test_answer(monkeypatch):
    fake = AsyncMock(return_value="가짜 답변")
    monkeypatch.setattr(my_service, "generate_text", fake)

    assert await my_service.answer("질문") == "가짜 답변"
    assert fake.await_args.kwargs["user_input"] == "질문"


@pytest.mark.asyncio
async def test_openai_failure(monkeypatch):
    fake = AsyncMock(side_effect=DependencyUnavailableError("openai"))
    monkeypatch.setattr(my_service, "generate_text", fake)

    with pytest.raises(DependencyUnavailableError):
        await my_service.answer("질문")
```

```powershell
# 📂 위치: 저장소 루트/ai — 공통 모듈 테스트만 (✅ 검증)
.\.venv\Scripts\python.exe -m pytest -q tests/test_openai_client.py tests/test_masking.py tests/test_lifespan.py
```

마스킹 테스트의 `xfailed`는 정규표현식으로 못 찾는 사례를 일부러 남겨 둔 것이라 정상입니다.

#### 알려진 한계

- **사진:** 공통 모듈은 사진 내용이 실제 JPG·PNG인지, 10MB 이하인지 검사하지 않습니다. 사진을 받는 API에서 확인합니다.
- **인식 결과:** `parse_structured`가 돌려준 값은 마스킹하지 않습니다. 약봉투 인식 결과는 저장하기 전에 인식 서비스에서 문자열마다 `mask_text`를 적용합니다 (정책정의서 2번).
- **사진 해상도와 인식률:** 해상도 설정은 `auto`로 고정했고, 작은 글씨의 인식률은 확인하지 않았습니다.
- **실제 모델:** 지금까지 모의 테스트만 했습니다. 답변 품질, 응답 시간, 비용은 실제로 호출해 확인해야 합니다.

#### 협의 예정

아래는 아직 정해지지 않았습니다. 확정되면 이 절을 고칩니다.

- 마스킹 대상을 더 늘릴지
- 메인 서버(Spring) 1차 마스킹의 구현 방식과 담당 범위
- 상담 `context`를 어떻게 구성하고 어디까지 검사할지

---

## 9. 팀 협의 결과와 배포 단계 검토 사항

명세에 정해지지 않았던 사항은 백엔드 담당(정종일)과 협의해 아래처럼 확정했습니다 (2026-12-14). 배포 관련 항목은 AWS 배포 단계에서 따로 검토합니다.

### 9-1. 확정된 오류 응답과 인증 처리

| 상황 | HTTP | errorCode | 비고 |
| --- | --- | --- | --- |
| 없는 경로 | 404 | `NOT_FOUND` | |
| 허용되지 않은 메서드 | 405 | `METHOD_NOT_ALLOWED` | `Allow` 헤더 유지 |
| 처리되지 않은 서버 오류 | 500 | `INTERNAL_SERVER_ERROR` | 로그에는 `errorId`, 경로, 예외 종류, 발생 위치만 |
| 서버 간 인증 헤더 없음 | 401 | `INTERNAL_KEY_INVALID` | 키 불일치와 같은 응답 |
| 서버 간 인증 키 불일치 | 401 | `INTERNAL_KEY_INVALID` | |
| AI 서버에 `INTERNAL_API_KEY` 미설정 | 500 | `INTERNAL_SERVER_ERROR` | 서버 설정 오류. 인증을 건너뛰지 않음 |
| SYS-01 DB 연결 실패 | 503 | `AI_UNAVAILABLE` | SYS-01만 예외적으로 `data`에 구성요소별 상태 유지 |

- 위 오류의 `message`는 모두 공통 안내 문구 "잠시 후 다시 시도해 주세요."입니다 (`INVALID_INPUT`은 "입력 값을 확인해 주세요.").
- 404 `NOT_FOUND`는 **경로 자체가 없을 때**입니다. 약·일정처럼 찾는 자원이 없는 경우는 각 API 명세의 errorCode와 문구를 따릅니다.
- 인증 실패 원인은 서버 로그(`reason=HEADER_MISSING / KEY_MISMATCH / SERVER_KEY_NOT_CONFIGURED`)에서만 구분합니다. 키 값은 로그와 응답에 남기지 않습니다.
- SYS-01은 OpenAI 키가 `MISSING`이어도 로컬 헬스 체크의 전체 `status`에 영향을 주지 않습니다.

### 9-2. 환경변수 담당

- 실제 연동용 환경변수(`INTERNAL_API_KEY` 등)의 설정과 공유는 **정종일 담당**입니다. 값은 담당자에게 개인적으로 받습니다.
- `ai/.env.example`에는 키 이름만 두고, 실제 키는 Git에 넣지 않습니다.
- 공통 환경변수 목록(`docs/dev-environment.md`)은 이 README에서 고치지 않습니다. 새 공통 환경변수가 필요하면 담당자와 먼저 맞춥니다.

### 9-3. AWS 배포 단계에서 검토 (이번 PR 범위 아님)

| 항목 | 지금 | 배포 때 정할 것 |
| --- | --- | --- |
| OpenAI 키가 없을 때 상태 | `MISSING`이어도 전체 `status`에 영향 없음 | 배포 환경에서는 DOWN으로 볼지 |
| 배포 버전 | `version`은 `0.1.0`. 구조상 `APP_VERSION` 환경변수로도 바뀌지만 문서에 없음 | `APP_VERSION` 사용 여부와 버전 관리 방식 |
| DB 계정과 접근 권한 | 로컬은 기존 계정 유지. 팀원마다 독립 로컬 DB에서 데이터 적재·그래프 구축·AI 기능 개발을 함께 진행하기 때문 | 기능별 조회·저장 범위에 맞춘 **최소 권한** 적용. AI 서버 전체를 일괄 읽기 전용으로 막지는 않음 |

참고: 지금은 헬스 체크(SYS-01) 한 곳만 자기 조회를 읽기 전용 세션으로 실행합니다. AI 서버의 다른 기능에는 이런 제한이 없습니다.

## 10. Git 협업 흐름

원본: [`docs/git-convention.md`](../docs/git-convention.md) (3번 이슈 규칙, 6번 작업 순서)

1. **이슈 만들기:** GitHub에서 Feature / Improvement / Bug 템플릿을 고릅니다.
   - 제목은 `[영역] 작업 내용` (예: `[ai] 의약품 이름 검색`). `feat` 같은 종류는 제목에 쓰지 않습니다.
   - Assignees에 본인을 지정합니다.
   - 기본 단위는 Daily WBS 작업 1개 = 이슈 1개입니다.
2. **브랜치:** 최신 `dev`에서 만듭니다.

   ```powershell
   # 📂 위치: 저장소 루트
   git switch dev
   git pull --ff-only origin dev          # 로컬 dev에 따로 만든 커밋이 없을 때만 앞당김 (2-2)
   git switch -c feat/ai-drug-search      # 종류/영역-기능
   ```

3. **커밋:** `type(영역): 작업 내용` 형식, 한국어로 씁니다 (예: `feat(ai): 의약품 이름 검색 추가`).
   - `git add .` 대신 경로를 지정하고, 커밋 전 `git status` / `git diff`로 확인합니다.
4. **PR:** `dev`로 올립니다.
   - 제목은 커밋 형식입니다.
   - 본문은 템플릿을 채우고 **`closes #이슈번호`**를 적습니다. 병합되면 이슈가 자동으로 닫힙니다.
   - 리뷰어는 본인 외 1명 이상입니다.
   - 병합은 Squash and merge로 하고, 병합 후 브랜치는 삭제됩니다.
5. **작업 중 dev가 바뀌었을 때:** 내 변경을 커밋한 뒤 `git fetch origin` → `git merge origin/dev` (git-convention 6번 STEP 8)
6. **올리면 안 되는 것:** `.env`, `ai/.env`, API 키, 실제 약봉투 사진·처방 정보, 개인정보

---

## 11. 로컬 환경과 AWS 환경

### 11-1. 지금: 팀원별 독립 로컬 환경

- 팀원마다 **자기 PC의 Docker DB**에서 개발합니다. 다른 사람과 데이터가 공유되지 않습니다.
- 데이터 적재·그래프 구축·AI 기능 개발을 각자 로컬에서 동시에 진행합니다. 같은 데이터가 필요하면 적재 스크립트나 시드로 공유합니다.
- 로컬 데이터는 지우고 다시 만들어도 됩니다 (3-6). 계정·키는 로컬 기본값과 `ai/.env`를 씁니다.

### 11-2. 배포 구성 (`docs/dev-environment.md`에 적힌 팀 결정)

| 구성 | 내용 |
| --- | --- |
| 서버 | AWS EC2 1대 (Ubuntu 24.04), Docker Compose로 spring · fastapi · neo4j 실행 |
| PostgreSQL | AWS RDS (로컬은 Docker) |
| 프론트 | 정적 빌드 → S3 + CloudFront |
| S3 | 평가 데이터, 프론트 정적 파일 (약봉투 사진은 저장하지 않음) |
| 키 관리 | EC2 환경변수 또는 SSM Parameter Store. 로컬 값을 쓰지 않음 |

### 11-3. 아직 정해지지 않았거나 작성 예정 (배포 단계에서 검토)

- 배포용 Docker Compose 서비스 (문서상 12/15 추가 예정, 정종일 담당)
- AI 서버 배포 설정: 이미지, healthcheck 연결 방식 등
- 9-3의 항목: OpenAI 키 상태 기준, `APP_VERSION`, DB 계정과 최소 권한
- 문서상 3주차 말에 배포 시험 예정

배포 주소·계정·키는 이 문서에 적지 않습니다. 구성이 확정되면 이 장을 갱신합니다.

---

## 12. 자주 생기는 문제

| 증상 | 원인 | 해결 |
| --- | --- | --- |
| `no configuration file provided: not found` | `docker-compose.yml`이 있는 저장소 **바깥**에서 `docker compose` 명령을 실행함 (예: `D:\yoyak`, 홈 폴더) | `Get-Location`으로 현재 위치를 보고, `Test-Path docker-compose.yml`이 `True`인 저장소 루트로 이동해 다시 실행. 참고: 저장소 **안의 하위 폴더**(예: `ai`)에서는 위쪽 폴더의 파일을 찾아 동작함 |
| `docker` 명령이 엔진 연결 오류 | Docker Desktop이 꺼져 있음 | Docker Desktop 실행 → Engine running 확인 → `docker version`의 Server 값 확인 |
| `docker compose ps`에 아무것도 없음 | DB를 안 띄웠음 | 저장소 루트에서 `docker compose up -d postgres neo4j` |
| 5432·7474·7687 포트 사용 중 오류 | 다른 PostgreSQL·Neo4j가 이미 실행 중 | 그 프로그램을 끄거나 팀에 문의 (포트는 공통 설정이라 임의로 바꾸지 않음) |
| SYS-01 `postgres: DOWN` | `ai/.env`가 없음, `DATABASE_URL` 비어 있음, DB 미실행, 계정 불일치 | 5-2 확인, `docker compose ps`, 루트 `.env`와 계정 비교. 서버 로그의 `reason`/`type` 확인 |
| SYS-01 `neo4j: DOWN` | `NEO4J_PASSWORD` 비어 있음·다름, Neo4j 미실행 | 루트 `.env`(또는 3-3에서 바꾼 값)와 같은지 확인 |
| 3-4의 Neo4j 확인 명령이 인증 오류 | DB 안에서 비밀번호를 바꿔 컨테이너 환경변수와 달라짐 | 3-3 "바꾼 뒤 꼭 할 일" 3번, 또는 브라우저 <http://localhost:7474>에서 확인 |
| `git pull --ff-only`가 `Not possible to fast-forward` | 로컬 dev에 따로 만든 커밋이 있음 | 강제로 덮어쓰지 말고 팀에 문의 (2-2) |
| 서버 간 API가 401 `INTERNAL_KEY_INVALID` | 헤더 없음 또는 키 다름 | 서버 로그의 `reason=HEADER_MISSING / KEY_MISMATCH`로 구분. 키 값은 로그에 나오지 않음 (5-5) |
| 서버 간 API가 500 `INTERNAL_SERVER_ERROR` | AI 서버의 `INTERNAL_API_KEY`가 비어 있음 (로그 `reason=SERVER_KEY_NOT_CONFIGURED`), 또는 처리되지 않은 오류 (로그 `errorId=...`) | `ai/.env`에 키를 넣고 서버 재시작 (5-5). 그 외는 로그의 `errorId`로 원인 위치 확인 |
| `.env`를 고쳤는데 반영 안 됨 | 설정은 서버 시작 때 한 번 읽음 | 서버 재시작 |
| `py`를 찾을 수 없음 / `py -3.12`가 없다고 나옴 | Python Launcher 또는 3.12 미설치 | 1-3: `Get-Command py`, `py --list`로 확인 후 설치 |
| `No module named 'app'` / `fastapi` | 다른 Python으로 실행했거나 `ai` 폴더가 아님 | `ai` 폴더에서 `.\.venv\Scripts\python.exe -m ...`로 실행 |
| conda 환경 Python으로 실행됨 | `python`, `pip`가 conda를 가리킴 | `python`, `pip` 대신 `.\.venv\Scripts\python.exe`, `.\.venv\Scripts\python.exe -m pip` 사용 (4-1) |
| `Activate.ps1` 실행 불가 | PowerShell 실행 정책 | 직접 경로 방식 사용 (4-2) |
| VS Code에 "Package not installed" 힌트 | 인터프리터가 `.venv`가 아님 | 4-4 |
| PowerShell에서 `docker ... -c "..."` 쿼리가 깨짐 (`Invalid input ''`) | PowerShell 5.1이 안쪽 큰따옴표를 지움 | 3-4처럼 쿼리를 파이프(`'쿼리' \| docker ...`)로 넘김 |
| 코드를 고쳤는데 예전 응답이 나옴 / 8000 포트 오류 | 이미 다른 서버가 8000에 떠 있거나 `--reload` 하위 프로세스가 남음. Windows에서는 오류 없이 두 서버가 같은 포트에 동시에 뜰 수 있음 | 아래 명령으로 확인 후 **내가 띄운 것만** 종료하고 다시 실행 |

```powershell
# 8000 포트를 잡고 있는 프로세스 확인 (✅ 검증)
Get-NetTCPConnection -LocalPort 8000 -State Listen | Select-Object LocalPort, OwningProcess
# 남아 있는 uvicorn 관련 python 프로세스 확인 (✅ 검증)
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Select-Object ProcessId, ParentProcessId, CommandLine
# 내가 띄운 것이 맞으면 종료 (PID는 위에서 확인한 값)
Stop-Process -Id <PID>
```
