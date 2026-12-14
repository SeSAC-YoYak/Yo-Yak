#!/bin/sh
# 로컬 DB 자동 초기화 (docker compose의 postgres가 빈 볼륨으로 처음 뜰 때 한 번 실행)
# 순서는 data/README.md '로컬 DB 만드는 순서'와 같다.
# 다시 처음부터: docker compose down -v && docker compose up -d
set -e

DATA_DIR="${YOYAK_DATA_DIR:-/yoyak-data}"
DB="${POSTGRES_DB:-yoyak}"
DB_USER="${POSTGRES_USER:-postgres}"

run_sql() {
  echo "[yoyak-init] $1"
  psql -v ON_ERROR_STOP=1 -q --username "$DB_USER" --dbname "$DB" -f "$1"
}

run_sql "$DATA_DIR/schema/schema.sql"
run_sql "$DATA_DIR/seed/seed_common.sql"
# 공공 의약품 데이터(data/load/)는 API를 수십 분 호출하므로 여기서는 테스트 행 5개만 넣는다. 적재 방법: data/README.md '의약품 데이터 적재'
run_sql "$DATA_DIR/seed/seed_test_prereq.sql"
# 매핑표는 CSV를 상대 경로로 읽으므로 그 폴더에서 실행
(cd "$DATA_DIR/mapping/db" && run_sql load_mappings.sql)
run_sql "$DATA_DIR/seed/seed_supplement_products.sql"
run_sql "$DATA_DIR/seed/seed_persona.sql"

echo "[yoyak-init] 완료"
