# data

공공 데이터 적재 스크립트, 매핑표, 시드 데이터. 담당: 한수민

```
schema/schema.sql     DB 설계 v2.2 DDL (12/11 매핑표 변경 반영). 모든 테이블의 원본. 원본 문서: DB 설계 페이지
schema/docker-init.sh docker compose의 postgres가 처음 뜰 때 아래 1~5를 자동 실행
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

# 3) 공공 데이터 적재 (작성 예정: drug, drug_easy_info, dur_*, ...)
#    적재 전이라면 대신: psql -d yoyak -f data/seed/seed_test_prereq.sql
#    (적재 스크립트는 data/load/에 둘 예정. 생기면 schema/docker-init.sh의 이 단계도 바꾼다)

# 4) 매핑표 (CSV를 상대 경로로 읽으므로 폴더 안에서 실행)
cd data/mapping/db && psql -d yoyak -f load_mappings.sql && cd -

# 5) 시연 영양제 → 시연 페르소나 (영양제 함량은 4)의 nutrient가 있어야 들어감)
psql -d yoyak -f data/seed/seed_supplement_products.sql
psql -d yoyak -f data/seed/seed_persona.sql
```

- 로컬 DB는 이 스키마로 만든다. 서비스 테이블은 JPA 엔티티와 이름·타입이 같아야 하고, 개발은 `ddl-auto=update`, 배포는 `validate`로 맞는지 확인한다 (노션 개발 환경 기준). 스키마를 바꾸면 DB 설계 페이지·노션 테이블 정의서·이 파일을 같이 고친다.
- 매핑표를 다시 만들 때: `python3 data/mapping/scripts/build_*.py <seed_source 폴더> data/mapping` (seed_source는 API 응답 원본이라 저장소에 없음)
- 12/11 확인: 빈 PostgreSQL 16에 1 → 2 → 3(테스트 행) → 4 → 5 순서로 실행해 오류 없음. 2~5를 한 번 더 실행해도 같은 결과. 질환 16개, nutrient 810행, 영양제 함량 22행, 시연 약 8개. 영양제-약 주의는 오메가-3 ↔ 노바스크(C08) 1건, 비타민 D 하루 20µg / 상한 100µg.

## 12/11 결정 반영

- 질환은 칩 16개에서만 고른다 (직접 입력 없음 → `user_disease.custom_name` 삭제). 목업 12개에 e약은요 주의사항에 많이 나오는 통풍·혈액 질환·뇌혈관 질환·뇌전증을 더했다. 근거는 `seed/seed_common.sql` 머리말.
- 온보딩 알레르기 칩 → 저장 코드: `mapping/tables/allergy_chips.csv`. 식품 '갑각류(새우·게)'는 CRAB·SHRIMP 두 행, '굴'은 OYSTER(새 분류). 약 알레르기 같은 계열은 소염진통제=DUR 계열명, 항생제·조영제=ATC 앞자리, 페니실린은 세팔로스포린까지.
- 증상-효능 매핑표에서 제품 예시 칸을 뺐다 (증상 문의는 성분명만).
- 약 알레르기도 칩(소염진통제·페니실린계·세팔로스포린계·조영제)에서만 고른다. 직접 입력 없음 (12/11).

## 확인 필요

- 알레르기 반응 종류 칸 (12/14 논의).
