# data

공공 데이터 적재 스크립트, 매핑표, 시드 데이터. 담당: 한수민

```
schema/schema.sql     DB 설계 v2.2 DDL (12/11 매핑표 변경 반영). 모든 테이블의 원본. 원본 문서: DB 설계 페이지
schema/docker-init.sh docker compose의 postgres가 처음 뜰 때 아래 1~5를 자동 실행 (3은 테스트 행 5개)
load/                 공공 의약품 데이터 수집·적재 (12/14): 허가정보 → drug, e약은요 → drug_easy_info, 주성분 → drug_ingredient
                      DUR 성분정보 7종 (12/15) → dur_ingredient, dur_ingredient_map, dur_rule
                      일반의약품 용법 글 (12/24) → drug_dosage_limit
                      음주 주의 문장 (12/30) → 검수까지 마쳤고 아직 DB에 넣지 않음
                      질환·수유 주의 문장 (12/30) → 약 44개만 뽑음. 검수까지 마쳤고 DB에 넣지 않음
mapping/              매핑표 (2026-12-11). 자세한 내용은 mapping/README.md
  db/                   DB 테이블에 넣는 표 + load_mappings.sql
  tables/               코드에서 읽는 표 (증상-효능, 위험 증상, 단위 정규화, 이름 정규화 등)
  scripts/              위 표를 다시 만드는 스크립트
seed/
  seed_common.sql       팀 공통 시드: 온보딩 질환 칩 16개 (12/11)
  seed_test_prereq.sql  공공 데이터 적재 전 시드를 돌려 보기 위한 의약품 최소 행 5개 (테스트 전용)
  seed_supplement_products.sql  시연 영양제 3종 (C003 원본 그대로) + 함량 22행
  seed_persona.sql      시연 페르소나 (김순자·이정훈)
raw/                  공공 데이터 원본 (커밋하지 않음, .gitignore)
```

## 로컬 DB 만드는 순서

보통은 저장소 루트에서 `docker compose up -d postgres`만 하면 아래 1~5가 자동으로 실행된다 (`schema/docker-init.sh`, 볼륨이 비어 있을 때 한 번). 처음부터 다시: `docker compose down -v && docker compose up -d postgres`. 직접 만드는 PostgreSQL에 넣을 때만 아래 순서를 따른다.

```bash
# 1) 스키마 (pgvector, pg_trgm 필요)
psql -d yoyak -f data/schema/schema.sql

# 2) 공통 시드 (질환 칩 16개)
psql -d yoyak -f data/seed/seed_common.sql

# 3) 공공 데이터 적재 전에는 테스트 행 5개만 (공공 데이터 적재는 아래 '의약품 데이터 적재')
psql -d yoyak -f data/seed/seed_test_prereq.sql

# 4) 매핑표 (CSV를 상대 경로로 읽으므로 폴더 안에서 실행)
cd data/mapping/db && psql -d yoyak -f load_mappings.sql && cd -

# 5) 시연 영양제 → 시연 페르소나 (영양제 함량은 4)의 nutrient가 있어야 들어감)
psql -d yoyak -f data/seed/seed_supplement_products.sql
psql -d yoyak -f data/seed/seed_persona.sql
```

- 로컬 DB는 이 스키마로 만든다. 서비스 테이블은 JPA 엔티티와 이름·타입이 같아야 하고, 개발은 `ddl-auto=update`, 배포는 `validate`로 맞는지 확인한다 (노션 개발 환경 기준). 스키마를 바꾸면 DB 설계 페이지·노션 테이블 정의서·이 파일을 같이 고친다.
- 매핑표를 다시 만들 때: `python3 data/mapping/scripts/build_*.py <seed_source 폴더> data/mapping` (seed_source는 API 응답 원본이라 저장소에 없음)
- 12/11 확인: 빈 PostgreSQL 16에 1 → 2 → 3(테스트 행) → 4 → 5 순서로 실행해 오류 없음. 2~5를 한 번 더 실행해도 같은 결과. 질환 16개, nutrient 810행, 영양제 함량 22행, 시연 약 8개. 영양제-약 주의는 오메가-3 ↔ 노바스크(C08) 1건, 비타민 D 하루 20µg / 상한 100µg.

## 의약품 데이터 적재 (data/load, 12/14)

공공데이터포털 의약품 데이터를 받아 `drug` → `drug_easy_info` → `drug_ingredient` 순서로 넣는다. 로컬 DB(위 1~5)를 만든 뒤 한 번 실행한다. docker 초기화에는 넣지 않는다 (API 호출 약 1,700번, 수십 분 걸림).

```bash
# 0) 준비: 루트 .env에 DATA_GO_KR_SERVICE_KEY=<공공데이터포털 Decoding 키>
#    (e약은요·의약품 제품 허가정보 서비스 활용신청 필요. DB 주소는 DATABASE_URL, 없으면 localhost:5432 yoyak)
python3 -m venv .venv && source .venv/bin/activate
pip install -r data/load/requirements.txt
pip install -e ./ai                          # 토큰화·OpenAI 호출을 ai 패키지에서 가져온다 (-e 필수, Python 3.12+. OpenAI 키·모델은 ai/.env)
cd data/load

# 1) 수집 → data/raw/ (커밋하지 않음). 끊겨도 다시 실행하면 이어서 받는다
python fetch_easy_drug.py --probe            # 키·필드 확인 (1페이지만, 저장 안 함)
python fetch_easy_drug.py                    # e약은요 4,755건 (48페이지)
python fetch_permit.py detail ingredient     # 허가정보 상세 42,670건 (427페이지), 주성분 125,189행 (1,252페이지)

# 2) 적재. 여러 번 실행해도 같은 결과 (ON CONFLICT DO UPDATE). --dry-run은 DB 없이 건수만
python load_drug.py --dry-run
python load_drug.py
python load_doc_chunk.py --dry-run           # 문서 조각: DB를 읽기만 하고 항목별 조각 수·길이 확인
python load_doc_chunk.py                     # doc_chunk를 지우고 다시 넣음 (load_drug.py 다음에 실행. 임베딩도 지워짐)
python embed_doc_chunk.py --dry-run          # 임베딩: OpenAI를 부르지 않고 대상 조각 수·묶음 수만 확인
python embed_doc_chunk.py                    # embedding이 빈 조각만 채움 (전체 약 20분, 약 3.5달러). 멈추면 다시 실행해 이어서

# 3) 확인
psql -d yoyak -f verify.sql                  # docker: docker exec -i yoyak-postgres psql -U yoyak -d yoyak < verify.sql
python check_name_match.py                   # 약봉투 표기 테스트 48건 이름 대조
python -m pytest tests -q                    # 이름 정규화 규칙·허가정보 문서 XML 변환 테스트
```

- 허가정보 목록(`getDrugPrdtPrmsnInq08`)은 받지 않는다. 필요한 칸(EDI_CODE, 전문/일반)이 상세에 모두 있다 (`fetch_permit.py list`로 받을 수는 있음).
- `item_name_norm`은 `mapping/tables/drug_name_normalization.yaml` 규칙으로 만든다 (`load/normalize.py`). 약봉투 대조도 같은 규칙을 써야 한다.
- 허가정보 문서 XML(`EE_DOC_DATA` 효능효과 · `UD_DOC_DATA` 용법용량 · `NB_DOC_DATA` 사용상의주의사항)은 `load/permit_doc.py`가 글로 풀어 `drug.efficacy_doc` · `usage_doc` · `caution_doc`에 넣는다 (12/15, 하이브리드 검색 #15의 문서 조각 원본). 글 모양: 제목·문단은 한 줄씩, ARTICLE 사이는 빈 줄, 표는 행마다 한 줄(칸은 ` | `, 칸 안 문단은 ` / `), 그림은 뺀다. 원본에 두 번 이스케이프된 `<sup>` 같은 태그는 지우고, 본문의 `<QTc- 연장 의약품>` 같은 꺾쇠 글자는 남긴다.
- 문서 조각(`doc_chunk`, 12/15, #15): `load/load_doc_chunk.py`가 e약은요 전체 + 일반의약품 허가정보 + 시드 약(`seed_test_prereq.sql`) 허가정보를 항목(효능·용법·주의·상호작용·부작용)별 1,000자 이하 조각으로 나눈다 (`load/chunking.py`). 허가정보 주의사항은 블록 제목으로 상호작용·이상반응을 떼어 낸다. 허가가 끝난 약(유효기간만료·취하·폐업·취소)은 뺀다: `drug.permit_status`(허가정보 `CANCEL_NAME`, `load_drug.py`가 채움)가 `정상`인 약만 쓴다 (12/18). 맥락 접두어는 `[약 이름 · 성분 · 항목]`만 붙인다. 12/15 결과: 조각 66,949개, 약 8,590개 (`verify.sql` 3-2).
- 키워드 색인(`doc_chunk.content_tsv`, 12/16, #15): 접두어 + 본문을 `ai/app/retrieval/tokenizer.py`(Kiwi 형태소 분석)로 나눠 `to_tsvector('simple', ...)`로 저장한다. 검색어도 같은 모듈로 나눠야 맞으므로 적재 스크립트가 ai 패키지의 모듈을 그대로 가져다 쓴다 (`pip install -e ./ai`). 성분명(`drug_ingredient`)은 사용자 사전에 넣어 한 덩어리로 두고, 쪼갠 조각(`산화마그네슘` → `산화`·`마그네슘`)도 함께 색인한다. 조각마다 제품 브랜드 토큰(`베아제정` → `베아제`)도 붙인다: Kiwi가 제품명을 제형과 한 덩어리로 두는 경우가 있어서다. 토큰화에 7분 정도 걸린다 (`verify.sql` 3-3).
- 임베딩(`doc_chunk.embedding`, 12/18, #15): `load/embed_doc_chunk.py`가 `context_prefix + 줄바꿈 + content`를 `text-embedding-3-large` 1536차원(12/14 결정)으로 임베딩한다. OpenAI 호출은 `ai/app/clients/openai_client.py`의 `embed_texts`로만 하고, 식약처 공공 문서라 `mask=False`로 보낸다. `embedding`이 빈 조각만 256개·10만 자 묶음으로 보내고 묶음마다 커밋하므로, 멈춰도 다시 실행하면 이어서 채운다. `load_doc_chunk.py`를 다시 실행하면 임베딩도 지워진다. 12/18 결과: 66,949개 전체, 19분 (`verify.sql` 3-4).
- 로그에 서비스키를 남기지 않는다 (`config.mask_secret`, httpx 요청 로그 끔).

### 12/14 적재 결과

| 테이블 | 건수 | 원본에서 빠진 것 |
|---|---|---|
| drug | 42,670 | 없음. 허가 끝난 약(유효기간만료·취하·폐업·취소, 약 18%)도 포함 |
| drug_easy_info | 4,736 | e약은요 4,755행 중 같은 itemSeq 중복 16건, 효능·사용법 빈 3건 (197600412, 201204813, 202105353) |
| drug_ingredient | 87,969 | 주성분 125,189행 중 허가정보 상세에 없는 옛 품목 31,915행, 같은 약·성분 중복 5,239행(첫 행 사용), 성분 코드·이름 없음 66행 |

- `verify.sql` 통과: 전문 31,910 / 일반 10,760, ATC 없음 2,096건(4.9%), 성분 없는 약 641건, 시드 약 5개 이름·ATC 일치. `load_drug.py`를 두 번 실행해도 건수 같음.
- 스키마 변경 (정종일 님 협의): `drug.item_name` 300 → 500자 (수출명이 붙은 품목 391자), `drug.edi_code` 100 → 300자 (보험코드 여러 개, 최대 139자), `drug_ingredient.ingredient_name` 200 → 300자 (최대 287자).
- 함량의 기준 분량 (`per_amount`·`per_unit`, 12/29 정종일 님 확인, #87): `material_name`의 '총량'에서 읽는다 (`per_amount.py`). `1정(200mg) 중` → 1·정, `100mL 중` → 100·mL. 단위는 정 / 캡슐 / 포 / mL / g / 회 여섯 가지다. DRG-01이 `perAmount`·`perUnit`으로 내보내고 추가 복용 계산에 쓴다.
  - 정상 약 35,179개 중 30,664개의 총량을 읽었고, 정상 약의 성분 70,115행 중 53,803행에 값이 있다. 나머지는 NULL이고 추가 복용에서 '확인 필요'가 된다.
  - NULL인 경우: 바이알·매(파스)처럼 단위 목록에 없는 것, 총량이 여러 개인 약(내수용·수출용, 이층정), 같은 성분이 여러 행이라 첫 행만 쓴 것. 타이레놀8시간이알서방정도 속방층·서방층으로 나뉘어 NULL이다.
  - 12/29 전에 만든 DB는 칸을 한 번 추가하고 `load_drug.py`를 다시 실행한다. 칸이 없으면 DRG-01·DRG-02가 503을 낸다.

```bash
psql -d yoyak <<'SQL'
ALTER TABLE drug_ingredient
    ADD COLUMN per_amount NUMERIC(14,4),
    ADD COLUMN per_unit VARCHAR(20),
    ADD CONSTRAINT drug_ingredient_per_amount_check
        CHECK ((per_amount IS NULL) = (per_unit IS NULL) AND per_amount > 0);
SQL
```
- 시드 베아제정(198700405)의 ATC가 NULL → 원본 값 A09A로 바뀜. A09는 `atc_drug_class.csv`에 없어 영양제-약 주의 결과는 그대로.
- 쓰는 쪽에서 알아둘 것: 성분 함량(`amount`)이 비어 있는 행이 29,278건(33%, 원본 `QNT`가 비었거나 '적량'·'2 이상' 같은 글자). e약은요에 지금은 전문의약품인 약 9건이 있어, 일반의약품만 쓰려면 `drug.etc_otc`로 거른다.

## DUR 성분정보 적재 (data/load, 12/15)

식약처 DUR 성분정보 7종(병용금기·특정연령대금기·임부금기·용량주의·투여기간주의·노인주의·효능군중복)을 받아 `dur_ingredient` → `dur_ingredient_map` → `dur_rule` 순서로 넣는다. 제품과는 `dur_ingredient_map.mtral_code` = `drug_ingredient.mtral_code`(주성분 M코드)로 이어지므로 **의약품 데이터 적재를 먼저** 해야 한다.

```bash
# 0) 준비: 위 '의약품 데이터 적재'의 0)과 같음. 공공데이터포털 'DUR 성분정보' 서비스(DURIrdntInfoService03) 활용신청 추가 필요
cd data/load

# 1) 수집 → data/raw/dur_*/ (커밋하지 않음). 7종 4,962행, 53페이지
python fetch_dur.py --probe                  # 키·필드 확인 (종류마다 1페이지, 저장 안 함)
python fetch_dur.py                          # 7종 전부. 일부만: python fetch_dur.py age capacity

# 1-1) 보완 연결 CSV를 다시 만들 때만 (#102). 'DUR 품목정보' 서비스(DURPrdlstInfoService03). 약 440회 호출, 12/24에 26분 걸림
python fetch_dur_product.py                  # → data/raw/dur_product_*/
python build_dur_map.py                      # → data/mapping/tables/dur_ingredient_map_extra.csv (검수 결과는 유지)
python find_dur_map_candidates.py --code D001420  # 병용금기 성분의 빠진 연결 후보를 성분명으로 찾아 더함 (DB 필요). M코드 없는 나머지 성분도: --all

# 2) 적재. 보완 연결 CSV도 함께 넣음. dur_ingredient는 ON CONFLICT DO UPDATE, 매핑·규칙은 한 트랜잭션에서 지우고 다시 넣음 → 여러 번 실행해도 같은 결과
python load_dur.py --dry-run
python load_dur.py

# 3) 확인: verify.sql 7~12번이 DUR
psql -d yoyak -f verify.sql
```

### 정제 규칙

| 번호 | 규칙 |
|---|---|
| R1 | `DEL_YN='삭제'` 행은 넣지 않는다 (정책정의서 5번) |
| R2 | 저장하는 칸이 모두 같은 규칙은 한 행으로 합친다 |
| R3 | 병용금기만 다른 필드 이름(`INGR_KOR_NAME`, `ORI`, `MIX`, `MIXTURE_*`)을 다른 6종과 맞춘다 |
| R4 | `null`과 빈 문자열은 NULL로 넣는다 |
| R5 | 단일 → `SINGLE`, 복합 → `MIX`. 단, 복합인데 함께 있어야 하는 성분(MIX)이 비면 `SINGLE` |
| R6 | 성분 → 주성분 매핑은 **단일제 행의 ORI만** 쓴다. 복합제 행의 ORI에는 함께 든 다른 성분 코드까지 들어 있어, 쓰면 타이레놀에 D코드 13개가 붙는다 |
| R7 | ORI 코드 중 M코드만 쓴다. A·C·I 코드는 `drug_ingredient`와 이어지지 않는다 |
| R8 | 성분은 규칙 양쪽(병용금기 상대 포함)에 나온 D코드를 모두 넣는다 |
| R9 | 계열명(`series_name`)은 효능군중복의 `SERS_NAME`에서만 채운다 |
| R10 | 연령 기준(`30개월 이하`)은 숫자·단위·조건으로 나눈다. 복합 조건(MIX)은 D코드만 쉼표로 넣는다(원문 최대 532자). 나머지 칸은 원문 그대로 |
| R11 | 제형(`FORM_NAME`)은 원문 그대로 넣는다. NULL이면 제형 무관 |
| R12 | 임부금기 등급 `1등급`/`2등급` → 1/2 |
| R13 | 병용금기 상대가 복합제일 때의 조건(`MIXTURE_MIX`)은 `partner_mix_ingredients`에 D코드로 넣는다 |

### 12/15 적재 결과

| 종류 (`rule_type`) | 원본 | 삭제 표시 (R1) | 같은 규칙 합침 (R2) | 적재 |
|---|---|---|---|---|
| 병용금기 `CONTRAINDICATION` | 1,841 | 71 | 4 | 1,766 |
| 임부금기 `PREGNANCY` | 1,459 | 30 | 4 | 1,425 |
| 용량주의 `CAPACITY` | 726 | 93 | 1 | 632 |
| 효능군중복 `EFFICACY_DUP` | 430 | 31 | 1 | 398 |
| 특정연령대금기 `AGE` | 260 | 10 | 0 | 250 |
| 노인주의 `ELDERLY` | 148 | 8 | 0 | 140 |
| 투여기간주의 `PERIOD` | 98 | 6 | 0 | 92 |
| **합계** | **4,962** | **249** | **10** | **4,703** |

- `dur_ingredient` 1,477개(계열명 있음 397개), `dur_ingredient_map` 2,227행. DUR 성분 892개가 의약품 26,850개(63%)와 이어진다.
  - 12/24 보완 연결(#102) 398행(`AUTO` 193, `APPROVED` 205)을 더해 2,625행. DUR 성분 1,098개가 의약품 29,778개(70%)와 이어진다.
  - 12/29 아세트아미노펜(D000147)의 표기가 다른 M코드 3개(제피세립·과립·미분화)를 더해 2,628행, 의약품 29,781개.
  - 12/29 하루 최대 용량이 있는 성분 중 이름은 같고 M코드만 빠진 6개(올메사르탄메독소밀·페람파넬·토실리주맙·레고라페닙·세프타지딤·카르복시말토오스수산화제이철착염)를 더해 2,634행, 의약품 29,816개.
  - 12/29 시메티콘(D000814)의 산·파우더·에멀젼·유제 M코드 7개를 더해 2,641행, 의약품 29,830개. 허가정보에 '시메티콘으로서 N mg'이 적혀 있다. 이름이 비슷한 니코틴산아미드·니코틴산벤질은 니코틴산·니코틴과 다른 성분이라 연결하지 않는다.
- `verify.sql` 통과: 시드 약 5개가 각자 자기 성분 하나에만 이어짐(노바스크 → 암로디핀 D000152 등). `load_dur.py`를 두 번 실행해도 건수 같음.
- 병용금기에서 합친 4쌍: 원본이 완전히 같은 2쌍, 발프로산↔메로페넴(R5로 같아짐), 할로페리돌↔레보도파(저장하지 않는 `MIXTURE_CLASS`만 다름). 금기 사유가 다른 네라티닙↔리팜피신은 두 행 모두 둔다.
- 스키마 변경 (정종일 님 승인): 연령 단위·조건 칸(`age_unit`, `age_condition` 이상/초과 추가), `form_name`, `pregnancy_grade`, `partner_mix_ingredients`.
- 쓰는 쪽에서 알아둘 것:
  - 병용금기는 `ingredient_code`와 `partner_ingredient_code` **양쪽으로** 찾는다. A↔B, B↔A가 둘 다 있는 쌍은 33개뿐이다.
  - 병용금기 상대에 `partner_mix_ingredients`가 있으면 상대가 그 성분들과 함께 든 복합제일 때만 금기다.
  - 용량주의는 복합제 조합마다 행이 따로 있다(아세트아미노펜 257행 중 256행이 복합제). `mix_type`·`mix_ingredients`까지 맞춰 골라야 한다.
  - 연령은 생년월일에 `age_value`만큼 `age_unit`을 더한 날짜로 비교한다 (일 단위로 바꾸지 않음).
  - 제품 매핑이 없는 D코드 320개(단일제 행 없음 70 + M코드 없음 250)의 규칙은 제품과 이어지지 않는다. 12/24 보완 연결로 190개를 이어 130개가 남았다.

### 보완 연결 CSV (#102, 12/24)

`mapping/tables/dur_ingredient_map_extra.csv`는 DUR 성분정보에 M코드가 없는 D코드 320개의 연결과, M코드가 일부만 있는 D코드에서 빠진 연결을 채운다. `load_dur.py`가 `review_status`를 보고 넣는다. DB에 직접 넣은 연결은 다시 적재할 때 지워지므로 CSV에 적는다.

| `review_status` | 뜻 | 적재 | 12/29 행 |
|---|---|---|---|
| `AUTO` | 단일 성분 약에서 찾음 | O | 193 (성분 157개) |
| `PENDING` | 검수 전. 복합제나 `drug_ingredient`에서 이름으로 골랐거나, M코드가 이미 다른 D코드에 연결됐거나, 여러 성분이 묶인 이름(`note`). 지금 남은 행은 모두 전문가 확인이 필요한 향후 과제 | X | 14 (성분 12개) |
| `APPROVED` | 사람이 확인함 | O | 221 (성분 146개) |
| `REJECTED` | 사람이 틀렸다고 판단함 | X | 30 (성분 11개) |

- 남은 `PENDING` 14행은 약이 몸에 들어가는 길이 달라 금기를 그대로 적용해도 되는지 모르는 약이다. 바르는 약·점안액 11행, 흡입제(플루티카손) 2행, 릴피비린 주사제 1행. 전문가 확인 뒤 연결한다 (12/24 결정). 그때까지 이 연결로만 찾을 수 있는 금기는 경고하지 않는다.
- 테노포비르알라페나미드(6행), 시프로테론아세테이트(1행)는 따로 있는 D코드에 병용금기 규칙이 없어 원래 성분에도 연결했다. 아세틸스피라마이신(1행)은 스피라마이신으로 연결했다 (12/24 결정).
- 검수한 뒤 `load_dur.py` → `load_graph.py` 순서로 다시 적재한다. 위 네 값이 아니면 적재하지 않고 오류로 끝난다.
- `source`가 `DRUG_NAME`인 209행은 `--code`로 찾은 16행(12/29, 아세트아미노펜 3행과 하루 최대 용량 성분 13행)을 빼면 병용금기 성분의 빠진 연결을 성분명으로 찾은 후보다(M코드가 없던 성분 66행, 일부만 있던 성분 127행). 병용금기 성분은 API로 M코드를 찾았어도 다른 표기를 더 찾는다. `item_count`는 그 M코드가 든 약의 수(허가 끝난 약 포함)다. `note`는 검수할 때 볼 점이다.
  - '성분명이 같음': `(미분화)`·과립 같은 표기만 다르다. 먼저 보면 빠르다.
  - '성분명이 이름 앞부분이 아님': 다른 성분일 수 있다 (에페드린 ↔ dl-메틸에페드린). 황산수소클로피도그렐처럼 염이 앞에 온 것도 있다.
  - '이름이 더 가까운 성분': 그 D코드의 M코드일 수 있다.
- D001420(테노포비르알라페나미드)은 금기 규칙의 성분은 아니지만 빅테그라비르 금기의 복합제 조건이라 `--code`로 넣었다. 다른 조건 성분은 아직 보지 않았다.
- M코드가 일부만 있던 성분 42개에서 빠진 연결 61행(AUTO 50, PENDING 11)을 더했다. 복합제에서만 나온 연결은 아직 넣지 않았다. 성분명으로 세면 빠진 연결이 더 있다 (이슈 #102의 2-1).
- 병용금기 성분 중 다클라타스비르·아수나프레비르·엘바스비르·옴비타스비르·다사부비르 5개는 이 성분이 든 약이 `drug`에 없어 후보도 없다.
- 손으로 찾은 연결은 `source`에 `DUR_PRODUCT_SINGLE`·`DUR_PRODUCT_MIX`가 아닌 값을 적는다. 그래야 `build_dur_map.py`를 다시 실행해도 지워지지 않는다.

## DUR 성분 그래프 적재 (data/load, 12/21 · 12/22 약 연결)

PostgreSQL의 `dur_ingredient`와 `dur_rule` 병용금기, `drug`와 그 성분 연결을 Neo4j로 옮긴다. 허가가 끝난 약도 넣고 `permitStatus`로 구분한다 (#102). 원본은 PostgreSQL이고 Neo4j는 연결 조회용 복사본이라, DUR이나 허가정보를 다시 적재하면 이것도 다시 돌린다. **허가정보·DUR 성분정보 적재를 먼저** 해야 한다.

```bash
# 0) 준비: Neo4j 띄우기 (루트에서 docker compose up -d neo4j). 접속은 NEO4J_URI·NEO4J_USER·NEO4J_PASSWORD,
#    없으면 bolt://localhost:7687, neo4j, 루트 .env의 NEO4J_PASSWORD (그것도 없으면 yoyak-local)
cd data/load

# 1) 적재. 노드는 MERGE(원본에 없는 노드는 지움), 관계는 한 트랜잭션에서 지우고 다시 만듦 → 여러 번 실행해도 같은 결과
python load_graph.py --dry-run               # Neo4j에 쓰지 않고 PostgreSQL에서 읽은 건수만
python load_graph.py                         # 끝나면 노드·관계 수를 출력. 원본과 다르면 ERROR, 종료 코드 1
# 원본(성분·계열·병용금기·약·약-성분 연결) 중 하나라도 0행이면 Neo4j에 쓰지 않고 종료 코드 1 (DUR·허가정보 적재 전, DATABASE_URL 오입력)
# 로컬 실행 시간: 12/24 약 2분 20초 (약 노드 42,670개, 컴퓨터 부하가 높은 상태에서 잰 값)
```

| 그래프 | 원본 | 12/21 건수 |
|---|---|---|
| `(:Ingredient {code, nameKr, nameEn})` | `dur_ingredient` 한 행 | 1,477 |
| `(:Series {name})` | `dur_ingredient.series_name` (R9: 효능군중복에서만 채워짐) | 62 |
| `(:Ingredient)-[:IN_SERIES]->(:Series)` | 계열명이 있는 성분 | 397 |
| `(:Ingredient)-[:CONTRAINDICATED {ruleId, selfMix, partnerMix, prohibitContent}]->(:Ingredient)` | `dur_rule` 병용금기 **한 행 = 관계 하나** | 1,766 (성분 쌍 1,250) |
| `(:Drug {itemSeq, itemName, etcOtc, atcCode, permitStatus, mtralCodes})` | `drug` 한 행. `permitStatus`는 `permit_status`, `mtralCodes`는 `drug_ingredient` M코드 목록(없으면 `[]`) | 42,670 (12/24, 정상 35,179) |
| `(:Drug)-[:CONTAINS {mtralCodes}]->(:Ingredient)` | `drug_ingredient` M코드 → `dur_ingredient_map` → D코드. 약·성분 쌍마다 하나. `mtralCodes`는 이 D코드로 이어진 그 약의 M코드들 | 39,846 (약 29,830, 12/29) |

- 제약조건: `Ingredient.code`, `Series.name`, `Drug.itemSeq` UNIQUE (Community는 UNIQUE만 지원).
- 관계 방향은 원본 그대로 `ingredient_code → partner_ingredient_code`. `selfMix`는 출발 성분 쪽 조건(`mix_ingredients`), `partnerMix`는 도착 성분 쪽 조건(`partner_mix_ingredients`)이고, 조건이 없으면 `[]`.
- `ruleId`는 `dur_rule.id`인데 `load_dur.py`를 다시 돌리면 번호가 바뀐다. 추적용으로만 쓰고, 규칙을 찾을 때는 성분 코드로 찾는다.
- 쓰는 쪽에서 알아둘 것:
  - 금기는 방향 없이 `(a)-[:CONTRAINDICATED]-(b)`로 찾는다. 개수를 셀 때는 방향(`->`)을 넣어야 두 배가 되지 않는다.
  - 한 쌍에 관계가 여러 개일 수 있다 (128쌍, 최대 메트포르민↔이오딕사놀 24개). 금기 사유가 다르거나 MIX 조건이 다른 별개 규칙이다 (예: 에르고타민→수마트립탄은 D001266 복합제일 때, 수마트립탄→에르고타민은 조건 없이 사유가 다름).
  - `prohibitContent`가 없는 관계가 33개 있다.
  - 요청한 성분 코드가 그래프에 없으면 '금기 없음'이 아니라 적재 누락이다. AI 서버 `find_contraindications`는 이런 코드를 `missing_codes`로 돌려주고, 확인 API는 그 성분이 든 약을 확인하지 못한 약(`uncheckedItems`)으로 다룬다.
  - MIX 조건 코드 105개 중 25개는 `dur_ingredient`에 없어(예: D001266) 노드로 잇지 않고 코드 문자열로만 둔다.

### 약 ↔ 성분 연결 (#51, 12/22)

- **같은 성분 중복은 D코드와 M코드를 둘 다 본다.** D코드가 있으면 `CONTAINS`로 비교하고, 없으면 `Drug.mtralCodes`로 비교한다.
  - D코드 하나에 M코드가 여럿인 경우가 534개(그중 M코드 둘 이상이 실제 약에 쓰이는 것 310개, 12/24)이고, 대부분 염·에스터·표기 차이다. 예: 염산피오글리타존 / 피오글리타존염산염, 이르베사탄 / 이르베사르탄. M코드만 쓰면 이런 같은 성분을 놓친다.
  - 실제 예: 액타존정15밀리그램(M092005)과 듀글로우정10/15밀리그램(M235069·M258339)은 M코드가 겹치지 않지만 둘 다 D000109 피오글리타존으로 이어진다.
  - D코드만 쓰면 DUR 성분과 이어지지 않는 정상 약(약 10,600개)을 판정하지 못한다.
  - 테스토스테론처럼 에스터가 달라 제형·투여 간격이 꽤 다른 경우도 같은 D코드로 묶인다. 중복으로 볼지는 확인 필요(아래 '확인 필요').
- `Drug` 노드는 DUR 성분과 이어지지 않는 약도 만든다. 정상 약 35,179개 = DUR 성분과 이어짐 24,597 + 성분 행은 있지만 D코드 없음 10,011 + 성분 행 없음 571. 허가가 끝난 약 7,491개 = 이어짐 5,181 + D코드 없음 2,240 + 성분 행 없음 70 (12/24, 보완 연결 반영).
- 연결이 빠지는 곳:
  - M코드가 없는 D코드 130개(보완 연결 전 320개): 어떤 약과도 이어지지 않는다. 이 성분의 금기는 약 단위 확인에서 잡히지 않는다.
  - 성분 행이 없는 약 641개(정상 571, 허가 끝남 70): `mtralCodes = []`, `CONTAINS` 없음. 확인 API는 `NO_INGREDIENT_DATA`로 다룬다.
  - D코드 여러 개에 이어지는 M코드 39개: 한 약 성분이 `CONTAINS` 여러 개가 된다. 예: 테노포비르알라페나미드는 D001420과 D000281(테노포비르)에 모두 이어져, 같은 성분 중복에 이름이 두 개 나온다.
- 허가가 끝난 약(12/24: 유효기간만료 4,661 · 취하 2,703 · 폐업 80 · 행정(취소) 24 · 취소 23)도 성분은 똑같이 확인한다. 다시 적재할 때 허가 상태가 바뀌었으면 `permitStatus`를 갱신하고, `drug`에서 빠진 약만 노드째 지운다 (#102).
- AI 서버 조회 (`ai/app/retrieval/dur_graph.py`):
  - `find_contraindications_by_items`: 서로 다른 두 약 사이의 병용금기만 찾는다. 한 약 안의 성분끼리는 경고하지 않는다 (12/22 실측으로는 그런 약이 0개).
  - `find_duplicate_ingredients`: 겹치는 D코드와, D코드로 이어지지 않으면서 겹치는 M코드를 함께 돌려준다. M코드 성분명은 그래프에 없어 `drug_ingredient`에서 찾는다.
  - DB에 없는 약은 `DRUG_NOT_FOUND`, 성분 행이 없는 약은 `NO_INGREDIENT_DATA`로 돌려준다.
  - 두 함수 모두 그래프에 있는 약의 허가 상태를 `permit_statuses`로 함께 돌려준다. 허가가 끝난 약은 등록을 허용하고 안내 문구를 보여준다 (12/24 결정, 구현은 #86). 약이 2개 미만이면 조회하지 않으므로 허가 상태도 비어 있다.
- 12/22 확인: 시드 약 5개와 평가용 약봉투 11묶음에서는 금기·중복 0건. 평가용 40개 전체로는 같은 성분 중복 4건 (리피토정20·40밀리그램, 울트라셋정·타이레놀정500·타이레놀8시간이알서방정의 아세트아미노펜). 평가용 약 3개(200410869·200700634·202502560)는 성분 행이 없어 `NO_INGREDIENT_DATA`.

## 일반의약품 용법 범위 적재 (data/load, 12/24)

허가 상태가 '정상'인 일반의약품의 용법 글을 나이별 1회량·하루 횟수·하루 최대로 나눠 `drug_dosage_limit`에 넣는다 (#88). DRG-02가 이 값을 쓴다. **의약품 데이터 적재를 먼저** 해야 한다.

```bash
# 0) 12/30 전에 만든 DB는 근거 값 EASY_CALCULATED를 한 번 추가한다 (#140, 새로 만드는 DB는 schema.sql에 들어 있음)
#    이 값을 모르는 AI 서버는 DRG-02 응답을 만들지 못하므로 AI 서버 코드를 먼저 받은 뒤 적재한다
psql -d yoyak <<'SQL'
BEGIN;
ALTER TABLE drug_dosage_limit DROP CONSTRAINT drug_dosage_limit_limit_source_check;
ALTER TABLE drug_dosage_limit ADD CONSTRAINT drug_dosage_limit_limit_source_check
    CHECK (limit_source IN ('DUR_CAPACITY', 'UD_DOC', 'CALCULATED', 'EASY_DOC', 'EASY_CALCULATED'));
COMMIT;
SQL

# 1) 적재. 한 트랜잭션에서 지우고 다시 넣음 → 여러 번 실행해도 같은 결과
cd data/load
python load_dosage_limit.py --dry-run        # DB를 읽기만 하고 건수와 저장하지 않은 이유 확인
python load_dosage_limit.py

# 2) 확인: verify.sql 13번
psql -d yoyak -f verify.sql
```

- 읽는 방법 (`load/dosage_limit.py`): 글을 앞에서부터 아는 표현으로만 끝까지 읽는다. 모르는 말이 하나라도 있으면 추정하지 않고 그 약을 저장하지 않는다.
- 허가 용법(`drug.usage_doc`)을 먼저 쓰고, 읽지 못한 약만 e약은요(`drug_easy_info.use_method`)로 채운다. e약은요는 하루 횟수와 나이 숫자가 허가 용법과 모두 같을 때만 쓴다. 신장이 나쁜 환자에 관한 말이 허가 용법에만 있으면 쓰지 않는다.
- 제품명의 제형과 단위가 다르면 저장하지 않는다 (예: 엘코프캡슐의 e약은요 '1회 1정').
- `limit_source`: 글에 적힌 하루 최대 `UD_DOC`, 1회 최대량 × 하루 최대 횟수 `CALCULATED`, e약은요에서 읽은 행은 같은 기준으로 `EASY_DOC`(적힌 값)과 `EASY_CALCULATED`(계산한 값)로 나눈다 (#140). 12/30 전 기록의 `EASY_DOC`은 둘을 합친 수다.
- `DUR_CAPACITY`는 아직 넣지 않는다. DUR 용량주의는 성분량(mg) 기준이라 '하루 몇 정'으로 바꾸려면 1정에 든 성분량이 확실해야 한다.
- 나이가 '성인'뿐이거나 없으면 `age_from`·`age_to`가 NULL이다. 만 나이로 나타낼 수 없는 1세 미만 구간(3개월 이상~12개월 미만)은 저장하지 않는다.
- '15~8세'처럼 큰 나이부터 적은 약(5개)은 8~15세로 읽는다. '이상'·'미만'이 붙은 채 거꾸로면 그 약을 저장하지 않는다.
- 횟수 없이 '8시간마다'처럼 간격만 적힌 약(34개)은 하루 1~3회로 넣는다. 최대 횟수는 24시간 ÷ 간격이고, 최소는 1회로 둔다.
- 복용 기간 제한('10일 이상 복용하지 않는다')은 넣을 칸이 없어 `source_text`에만 남는다.

### 12/24 적재 결과

정상 일반의약품 8,578개 중 3,640개를 읽었다 (허가 용법 3,271, e약은요 369). 행은 4,827개다 (`CALCULATED` 4,278, `EASY_DOC` 470, `UD_DOC` 79).

| 저장하지 않은 이유 | 약 |
|---|---|
| 모르는 말 (바르는 약, 증상별 용법, 체중 기준, 첫날 용량이 다른 약 등) | 4,478 |
| 1회량을 개수로 적지 않음 (성분량만 있음 등) | 144 |
| 필요할 때 한 번 더 먹는 용법 | 92 |
| 1회량이 여러 개 | 54 |
| 성인과 나이가 겹침 (소아의 나이 상한이 없음) | 45 |
| e약은요가 허가 용법과 맞지 않음 | 44 |
| 1회량인지 하루 양인지 알 수 없음 | 43 |
| 제품명의 제형과 단위가 다름 | 13 |
| 그 밖 | 25 |

#### LLM으로 뽑고 사람이 검수하는 용법 (12/28)

규칙으로 읽지 못한 먹는 약은 LLM이 용법 글을 나누고, 사람이 승인한 글만 적재한다. 같은 글을 쓰는 약이 많아 글 하나를 한 번만 검수한다.

```bash
# ai 패키지(pip install -e ./ai)와 OpenAI 키 필요
python extract_dosage.py --dry-run --limit 100   # 대상 글과 약 수만 확인
python extract_dosage.py --limit 100             # 약이 많이 겹치는 글부터. 결과는 mapping/tables/dosage_usage_reviewed.csv
python extract_dosage.py --evaluate 150          # 규칙으로 읽은 글로 정확도 확인
```

- LLM이 옮긴 값과 근거 구절이 원문에 그대로 있는지 코드로 확인하고, 통과한 글만 `PENDING`으로 둔다. 증상·체중·날짜별 용법처럼 표에 담을 수 없는 글은 `SKIP`과 이유를 남긴다.
- 검수: `quote`·`note`를 `usage_text`와 비교해 맞으면 `APPROVED`, 틀리면 값을 고쳐 `APPROVED`로 하거나 `REJECTED`로 바꾼다. `usage_text`는 고치지 않는다. 한 글의 모든 줄이 `APPROVED`여야 적재한다.
- 성분량(mg)으로 적힌 1회량은 `load_dosage_limit.py`가 약마다 허가정보의 성분·함량으로 정 수를 계산한다. 정은 0.5, mL는 0.1 단위로, 캡슐·포는 1개 단위로 나누어떨어지지 않으면 저장하지 않는다.
- 12/28: 글 103개(많이 겹치는 100개와 평가용 약봉투의 약 3개) 중 36개를 사람이 원문과 비교해 모두 승인했다. 등록할 수 있는 약이 310개 늘어 3,950개, 5,191행이 됐다 (`CALCULATED` 4,554, `EASY_DOC` 470, `UD_DOC` 167). 정확도 확인 150개는 같음 147, 건너뜀 3, 다름 0 (`gpt-6-luna`). 규칙으로도 읽히는 쉬운 글이라 어려운 글의 정확도는 아니다.
- 12/30 (#163): 글 100개를 더 뽑아 40개를 사람이 원문과 비교했다. 39개를 승인하고 1개(바이캅정 등 약 3개, 하루 횟수가 없음)를 거절했다. 등록할 수 있는 약이 85개 늘어 4,035개, 5,318행이 됐다 (`CALCULATED` 4,659, `EASY_DOC` 470, `UD_DOC` 189). 승인한 글 중 13개는 g·mg을 포·캡슐 수로 바꿀 수 없어 적재되는 약이 없다.
- 12/30 (#140): e약은요 470행을 근거별로 나눴다. 약 4,035개, 5,318행과 용법 숫자는 그대로다 (`CALCULATED` 4,659, `EASY_CALCULATED` 410, `UD_DOC` 189, `EASY_DOC` 60).
- 원문이 1½포를 `11/2포`로 붙여 쓴 글이 있다 (이지고시럽 등 약 4개). LLM이 5.5포로 읽어 1.5포로 고쳤다. 분자가 두 자리인 분수는 `reviewed_dosage.py`가 받지 않으므로 `3/2`처럼 적는다.

- 저장하지 않은 약은 DRG-02에 범위가 없어 등록할 수 없다 (12/9 결정). 바르거나 붙이는 약(거친 분류로 약 2,065개)도 이번에는 등록을 막는다.
- 표본 대조: 무작위 100개(`CALCULATED` 50, `UD_DOC` 20, `EASY_DOC` 30)의 나이·1회량·단위·횟수·하루 최대를 원문과 비교해 틀린 약 0개. 1차 대조는 Claude가 했고 사람의 재확인은 아직 하지 않았다.
- 전체 대조 (12/30, #163): 이미 저장한 용법 글 1,371개를 LLM으로 다시 읽어 저장한 값과 비교했다. 1,336개는 같았고, 결과가 다르거나 LLM이 건너뛴 35개는 Claude가 원문을 읽어 저장한 값에 문제가 없음을 확인했다. 사람이 전부 확인한 것은 아니다.
- 평가용 약봉투의 일반의약품 13개 중 7개를 읽었다. 읽지 못한 6개: 마그밀정, 부루펜정400mg, 삼아탄툼액, 뮤테란캡슐200mg, 뮤코펙트정, 스타빅현탁액.

## 음주 주의 문장 검수표 (data/load, 12/30, #164)

`drug_caution`(ALCOHOL)에 넣을 문장을 규칙으로 뽑아 `mapping/tables/alcohol_caution_reviewed.csv`를 만든다. DB는 읽기만 한다. 검수는 마쳤지만 DB에 넣는 스크립트는 아직 없다.

```bash
cd data/load
python extract_alcohol_caution.py                          # 약 1분. 다시 실행해도 검수 결과는 그대로 둠
python extract_alcohol_caution.py --excluded 제외문장.csv   # 뽑지 않은 문장과 이유도 저장 (규칙 점검용, 커밋하지 않음)
```

- 재료: 정상 허가 약의 `drug.caution_doc`(`NB_DOC`)과 `drug_easy_info`의 `atpn_warn`·`atpn`·`intrc`. `doc_chunk`는 대부분 일반의약품만 있고 문장이 조각 경계에서 잘릴 수 있어 쓰지 않는다.
- 뽑는 문장 (`kind`): 술을 피하라는 지시, 지나친 음주를 피하라는 지시, 매일 세 잔 이상 마시면 상의, 술을 마신 사람, 술과 함께일 때의 영향.
- 뽑지 않는 문장: 알코올 중독·간 질환 병명, 영향이 없거나 알 수 없다는 내용, 첨가제·소독·추출 용매, 부작용 이름.
- 한 줄이 문장 하나다. 글머리 번호와 띄어쓰기만 다른 문장은 묶고, `sentence`에는 그중 한 약의 원문을 그대로 둔다. 다른 약의 원문은 번호나 띄어쓰기가 다를 수 있으므로, 적재할 때는 약마다 다시 뽑아 `sentence_id`로 검수 결과를 찾는다.
- 문장 중간에서 줄이 바뀐 원문은 다음 줄과 띄어쓰기로 잇는다. 37자 이상이고 문장이 끝나지 않은 줄만 잇고, 목록 항목·제목·표·빈 줄 앞에서는 잇지 않는다. 같은 문장이 온전히 적힌 약이 있으면 그 원문을 `sentence`에 둔다. 없으면 낱말 중간에 띄어쓰기가 남을 수 있다 ("비 스테로이드성").
- "9) 알코올을 복용한 사람"처럼 목록 항목인 문장은 `heading`(위 제목)까지 봐야 뜻을 알 수 있다. 제목이 다르면 다른 줄로 둔다.
- 검수: `review_status`를 `APPROVED` 또는 `REJECTED`로 바꾸고 이유는 `review_note`에 적는다. 시연 약의 문장 15개가 맨 앞이고 나머지는 약이 많은 순서다.

### 12/30 결과

| 정상 허가 약 | 전체 | 일반 | 전문 |
|---|---|---|---|
| 문장 있음 | 12,247 | 1,775 | 10,472 |
| 글은 있으나 문장 없음 | 22,893 | 6,778 | 16,115 |
| 글이 없어 확인하지 못함 | 39 | 25 | 14 |
| 합계 | 35,179 | 8,578 | 26,601 |

- 문장 1,272개를 뽑았다. 약이 많은 순서로 200개를 보면 약과 문장의 연결 중 86.3%를 확인한다.
- '글은 있으나 문장 없음'은 규칙이 찾지 못했다는 뜻이다. 술과 함께 먹어도 된다는 뜻이 아니다.
- '글이 없어 확인하지 못함'은 주의사항이 '없음'(공캡슐 등)이거나 '<삭제>'인 약이다.
- 표본 확인 (Claude가 읽음, 검수 전에 확인): 규칙을 고칠 때 보지 않은 문장에서 100개씩 뽑았다. 뽑힌 문장 중 10개는 음주 주의로 보기 어려웠고, 뽑지 않은 문장 중 1개는 놓친 문장이었다. 놓친 문장은 그 뒤 규칙에 반영했다.

### 12/30 검수 결과

| `review_status` | 문장 | 약과 문장의 연결 중 비율 |
|---|---|---|
| `APPROVED` | 1,096 | 94.7% |
| `REJECTED` | 176 | 5.3% |

- 638개는 수민이 문장을 보거나 문장 종류별로 기준을 정해 판단했다. 634개는 Claude가 문장마다 의견과 이유를 달고 수민이 묶음으로 승인했다. 이 줄은 `review_note`가 `[의견: `으로 시작한다. 약사 등 전문가의 확인은 받지 않았다.
- 거절한 문장: 첨가제·소독용 알코올, 영향이 없다는 내용, 남용·과량 복용 사례, 영양소 결핍, 다른 병의 원인 등.
- 문장이 있는 약 12,247개 중 11,547개에 승인한 문장이 있다. 700개는 뽑힌 문장이 모두 거절됐다. 이 약들도 술과 함께 먹어도 된다는 뜻이 아니라 주의 문장을 확인하지 못한 것이다.
- 승인한 문장 중에는 "이는 특히 이 약을 알코올과 함께 복용할 때 적용된다"처럼 앞 문장이나 제목이 있어야 뜻이 통하는 것이 있다. 마지막에 묶음으로 검수한 문장에서는 34개였고 `review_note`에 적었다. 그대로 보여 주면 뜻을 알 수 없으므로 적재 전에 처리 방법을 정한다.

## 질환·수유 주의 문장 검수표 (data/load, 12/30, #184)

`drug_caution`(DISEASE, LACTATION)에 넣을 문장을 규칙으로 뽑아 `mapping/tables/disease_caution_reviewed.csv`를 만든다. DB는 읽기만 한다. 검수는 마쳤지만 DB에 넣는 스크립트는 없다.

```bash
cd data/load
python extract_disease_caution.py                          # 몇 초. 다시 실행해도 검수 결과는 그대로 둠
python extract_disease_caution.py --excluded 제외문장.csv   # 뽑지 않은 문장과 이유도 저장 (규칙 점검용, 커밋하지 않음)
```

- 대상: 시연 약 5개와 평가용 약봉투(`eval_envelope_drugs.csv`)의 약, 겹친 것을 빼면 44개.
- 재료와 줄 잇기, 문장 묶기는 음주 주의와 같다 (`alcohol_caution.py`를 같이 쓴다).
- 한 줄이 (문장, 질환) 하나다. 한 문장에 질환이 여러 개면 같은 `sentence_id`로 여러 줄이 되고 질환마다 따로 검수한다. 질환 코드는 `seed_common.sql`의 16개다. 수유는 `caution_type`이 `LACTATION`이고 `disease_code`가 비어 있다.
- 구분 (`kind`): `먹지 말 것`은 투여 금지라고 적힌 문장, `의사와 상의`는 상의·신중 투여·감량·관찰이다. "권장되지 않는다", "바람직하지 않다"는 금지라고 적은 것이 아니라서 `의사와 상의`에 넣었다. 목록 항목은 위 제목(`heading`)으로 정한다.
- 뽑지 않는 문장: 부작용으로 생기는 질환, 과량투여·임상시험 설명, 질환 이름이 든 약 이름(항고혈압약 등), 지시가 없는 설명.
- `is_in_efficacy`가 `Y`면 그 약이 치료하는 질환이다. 심부전 약의 "중증 심부전 환자"처럼 주의가 맞는 경우도 있어 빼지 않고 표시만 했다.
- 검수: `review_status`를 `APPROVED` 또는 `REJECTED`로 바꾸고 이유는 `review_note`에 적는다. `kind`가 틀린 줄도 거절하고 이유를 적는다. 다시 실행하면 `kind`는 규칙대로 되돌아간다.
- 검수한 줄이 규칙이나 원문이 바뀌어 사라지면 저장하지 않고 멈춘다.

### 12/30 결과

- 487줄, 문장 387개. `먹지 말 것` 171줄, `의사와 상의` 316줄.
- 약 44개 중 40개에서 문장이 나왔다. 베아제정, 삼아탄툼액, 메디락디에스장용캡슐, 비오플250캡슐은 글은 있으나 문장이 없다. "주의 없음"이 아니라 "확인하지 못함"이다.
- 표본 확인 (Claude가 읽음): 44개 밖의 약 400개에서 규칙을 고칠 때 보지 않은 문장을 100개씩 뽑았다. 뽑힌 문장 중 5개 정도는 주의 문장으로 보기 어려웠다. 뽑지 않은 문장 중 분명히 놓친 것은 없었고 애매한 것이 2개 있었다. 이 확인 뒤에 "위험이 높은 환자"를 지시로 읽던 규칙 하나를 더 고쳤다.
- 검수하면서 구분 규칙 두 가지를 고쳐 8줄이 바뀌었다. 질환을 늘어놓고 "복용하지 마십시오"로 끝나는 문장은 `먹지 말 것`, 수유와 약 중 무엇을 중단할지 정하라는 문장은 `의사와 상의`다. 다른 약 1,000개에서는 29줄이 바뀌었고 모두 바뀐 쪽이 맞았다.

### 12/30 검수 결과

- 487줄 중 `APPROVED` 434줄, `REJECTED` 53줄. 시연 약 5개의 69줄은 승인 55줄, 거절 14줄이다. 문장이 나온 약 40개에 모두 승인한 줄이 있다.
- Claude가 줄마다 의견과 이유를 달고 수민이 묶음으로 승인했다. 약사 등 전문가의 확인은 받지 않았다.
- 거절한 줄: 임상시험·다른 약 이야기, 특정 약과 함께 먹을 때만 해당하는 내용, 약을 먹은 뒤 생긴 이상에 대한 대처, 구분이 틀린 줄 등.
- 니트로글리세린 설하정의 `caution_doc`에는 주사제와 경피흡수제의 주의사항도 함께 들어 있다. 설하정이 아닌 부분의 12줄을 거절했다. 44개 중 이런 약은 이것뿐이었다.
- 거절해서 승인한 줄이 하나도 남지 않은 약과 질환: 니트로글리세린 설하정의 신장·간·갑상선, 타미플루의 당뇨병, 플라빅스의 심장, 다이아벡스의 당뇨병. "주의 없음"이 아니라 "확인하지 못함"이다.
- 오구멘틴의 "이 약 또는 페니실린에 의한 간기능 장애" 금지와 아스피린 천식 금지는 승인했다. 질환 코드만 보면 원인이 다른 사람에게도 금지로 보이므로 원문을 함께 보여 줘야 한다.
- 다이아벡스의 "제1형 당뇨병" 금지도 거절했다. 질환 코드에 1형 구분이 없어 넣으면 당뇨병 환자 모두에게 금지로 보인다. 그래서 1형 당뇨병 환자에게는 이 금지를 알려 주지 못한다.
- 타이레놀 e약은요의 간·신장·심장 금지는 "심한"이 어디까지 걸리는지 분명하지 않아 거절했다. 허가사항의 "심한 간장애 환자" 등은 승인했다.

### 적재 전에 정할 것

- 질환 코드 하나에 1형 당뇨병처럼 일부 환자만 해당하는 금지를 어떻게 알릴지 정한다.
- 대상 약을 넓히기 전에, 여러 제형의 주의사항이 한 글에 있는 약에서 그 약의 제형 부분만 뽑는 방법을 정한다.
- `drug_caution`에는 `kind`와 `heading`을 넣을 칸이 없다. SAF-01 응답에도 구분 값이 없다.
- `source_field`에 `atpn_warn`을 쓸지 정한다. 테이블 정의서에는 `atpn`, `intrc`, `NB_DOC`만 있다.

## 12/11 결정 반영

- 질환은 칩 16개에서만 고른다 (직접 입력 없음 → `user_disease.custom_name` 삭제). 목업 12개에 e약은요 주의사항에 많이 나오는 통풍·혈액 질환·뇌혈관 질환·뇌전증을 더했다. 근거는 `seed/seed_common.sql` 머리말.
- 온보딩 알레르기 칩 → 저장 코드: `mapping/tables/allergy_chips.csv`. 식품 '갑각류(새우·게)'는 CRAB·SHRIMP 두 행, '굴'은 OYSTER(새 분류). 약 알레르기 같은 계열은 소염진통제=DUR 계열명, 항생제·조영제=ATC 앞자리, 페니실린은 세팔로스포린까지.
- 증상-효능 매핑표에서 제품 예시 칸을 뺐다 (증상 문의는 성분명만).
- 약 알레르기도 칩(소염진통제·페니실린계·세팔로스포린계·조영제)에서만 고른다. 직접 입력 없음 (12/11).

## 확인 필요

- (#51) 테스토스테론 에스터(에난테이트·운데카노에이트)처럼 같은 D코드에 묶인 성분을 같은 성분 중복으로 경고해도 되는지 (검증 담당 확인)

- (#102, 향후 과제) 바르는 약·점안액·흡입제·릴피비린 주사제에도 병용금기를 적용할지 (전문가 확인, 보완 연결 CSV의 `PENDING` 14행)
- 알레르기 반응 종류 칸 (12/14 논의).
