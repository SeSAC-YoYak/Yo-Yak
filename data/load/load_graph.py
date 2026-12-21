"""PostgreSQL의 DUR 성분·병용금기 규칙을 Neo4j 그래프로 옮긴다 (이슈 #50).

data/load 폴더에서 실행 (PostgreSQL에 load_dur.py 적재가 끝나 있고, Neo4j가 떠 있어야 함):
    python load_graph.py            # 적재 후 노드·관계 수 확인
    python load_graph.py --dry-run  # Neo4j에 쓰지 않고 PostgreSQL에서 읽은 건수만 확인

그래프 모델
    (:Ingredient {code, nameKr, nameEn})                              dur_ingredient 한 행, code UNIQUE
    (:Series {name})                                                   계열명, name UNIQUE
    (:Ingredient)-[:IN_SERIES]->(:Series)
    (:Ingredient)-[:CONTRAINDICATED {ruleId, selfMix, partnerMix, prohibitContent}]->(:Ingredient)
        dur_rule 병용금기 한 행 = 관계 하나. 방향은 원본(ingredient_code → partner_ingredient_code) 그대로

노드는 MERGE로 갱신하고 원본에 없는 노드는 지운다. 관계는 한 트랜잭션 안에서 모두 지우고 다시 만든다.
여러 번 실행해도 결과가 같다. 원본이 비어 있으면 쓰지 않고, 적재 후 수가 원본과 다르면 종료 코드 1로 끝난다.
dur_rule.id는 load_dur.py를 다시 돌리면 바뀌므로 ruleId는 추적용으로만 두고 MERGE 열쇠로 쓰지 않는다.
"""
import argparse
import logging
import sys

import psycopg
from neo4j import Driver, GraphDatabase, ManagedTransaction
from psycopg.rows import dict_row

from config import DATABASE_URL, NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 1) PostgreSQL에서 읽을 SQL
# ---------------------------------------------------------------------------
# 성분·계열은 칸 이름만 Neo4j 속성 이름으로 바꾸면 되므로 AS로 처리한다.
# 대문자가 섞인 별칭은 큰따옴표가 없으면 PostgreSQL이 소문자로 바꾼다 (nameKr → namekr).
INGREDIENT_SQL = """
SELECT ingredient_code AS code,
       name_kr AS "nameKr",
       name_en AS "nameEn"
FROM dur_ingredient
ORDER BY ingredient_code
"""

# data/README.md R9: 계열명은 효능군중복에서만 채워져 일부 성분(397개)에만 있다
SERIES_SQL = """
SELECT ingredient_code AS code,
       series_name AS "seriesName"
FROM dur_ingredient
WHERE series_name IS NOT NULL
ORDER BY ingredient_code
"""

# 규칙은 to_rule_row가 원래 칸 이름으로 받아 바꾼다
RULE_SQL = """
SELECT id, ingredient_code, partner_ingredient_code,
       mix_ingredients, partner_mix_ingredients, prohibit_content
FROM dur_rule
WHERE rule_type = 'CONTRAINDICATION'
ORDER BY id
"""


# ---------------------------------------------------------------------------
# 2) Python에서 모양 바꾸기 (DB 없이 테스트할 수 있는 순수 함수)
# ---------------------------------------------------------------------------
def split_codes(text: str | None) -> list[str]:
    """쉼표로 이어진 D코드 문자열을 리스트로 바꾼다. 비어 있으면 []."""
    if not text:
        return []
    return text.split(",")


def to_rule_row(record: dict) -> dict:
    """dur_rule 한 행을 Neo4j 파라미터 dict로 바꾼다."""
    return {
        "ruleId": record["id"],
        "ingredientCode": record["ingredient_code"],
        "partnerCode": record["partner_ingredient_code"],
        "selfMix": split_codes(record["mix_ingredients"]),
        "partnerMix": split_codes(record["partner_mix_ingredients"]),
        "prohibitContent": record["prohibit_content"],
    }


# ---------------------------------------------------------------------------
# 3) Neo4j에 보낼 Cypher
# ---------------------------------------------------------------------------
# 제약조건(스키마) 명령은 데이터 쓰기와 같은 트랜잭션에 넣을 수 없어 따로 실행한다
CONSTRAINT_QUERIES = [
    (
        "CREATE CONSTRAINT ingredient_code_unique IF NOT EXISTS "
        "FOR (i:Ingredient) REQUIRE i.code IS UNIQUE"
    ),
    (
        "CREATE CONSTRAINT series_name_unique IF NOT EXISTS "
        "FOR (s:Series) REQUIRE s.name IS UNIQUE"
    ),
]

# 데이터 쿼리는 write_graph에서 이 순서대로 한 트랜잭션으로 실행한다
INGREDIENT_QUERY = """
UNWIND $rows AS row
MERGE (i:Ingredient {code: row.code})
SET i.nameKr = row.nameKr,
    i.nameEn = row.nameEn
"""

# 원본에서 빠진 성분은 그래프에서도 지운다. 남아 있으면 이미 없어진 성분의 금기는 없지만 노드 수가 어긋난다
DELETE_STALE_INGREDIENTS_QUERY = """
MATCH (i:Ingredient)
WHERE NOT i.code IN $codes
DETACH DELETE i
"""

DELETE_RELATIONSHIPS_QUERY = """
MATCH ()-[r:IN_SERIES|CONTRAINDICATED]->()
DELETE r
"""

SERIES_QUERY = """
UNWIND $rows AS row
MATCH (i:Ingredient {code: row.code})
MERGE (s:Series {name: row.seriesName})
CREATE (i)-[:IN_SERIES]->(s)
"""

RULE_QUERY = """
UNWIND $rows AS row
MATCH (a:Ingredient {code: row.ingredientCode})
MATCH (b:Ingredient {code: row.partnerCode})
CREATE (a)-[r:CONTRAINDICATED]->(b)
SET r.ruleId = row.ruleId,
    r.selfMix = row.selfMix,
    r.partnerMix = row.partnerMix,
    r.prohibitContent = row.prohibitContent
"""

DELETE_EMPTY_SERIES_QUERY = """
MATCH (s:Series)
WHERE NOT EXISTS { (s)<-[:IN_SERIES]-() }
DELETE s
"""


# ---------------------------------------------------------------------------
# 4) 실행
# ---------------------------------------------------------------------------
def read_rows(conn: psycopg.Connection) -> tuple[list[dict], list[dict], list[dict]]:
    """PostgreSQL에서 성분·계열·금기 행을 읽어 Neo4j용으로 바꿔 돌려준다."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(INGREDIENT_SQL)
        ingredient_rows = cur.fetchall()
        cur.execute(SERIES_SQL)
        series_rows = cur.fetchall()
        cur.execute(RULE_SQL)
        rule_rows = [to_rule_row(record) for record in cur.fetchall()]
    return ingredient_rows, series_rows, rule_rows


def write_graph(
    driver: Driver,
    ingredient_rows: list[dict],
    series_rows: list[dict],
    rule_rows: list[dict],
) -> None:
    """성분 노드는 MERGE하고, 관계는 한 트랜잭션에서 지우고 다시 만든다."""
    for query in CONSTRAINT_QUERIES:
        driver.execute_query(query)

    # 순서가 바뀌면 관계가 빠지거나 지워진다:
    # 성분 → 없어진 성분 지우기 → 관계 지우기 → 계열 → 금기 → 빈 계열 정리
    def write_all(tx: ManagedTransaction) -> None:
        tx.run(INGREDIENT_QUERY, rows=ingredient_rows)
        tx.run(DELETE_STALE_INGREDIENTS_QUERY, codes=[row["code"] for row in ingredient_rows])
        tx.run(DELETE_RELATIONSHIPS_QUERY)
        tx.run(SERIES_QUERY, rows=series_rows)
        tx.run(RULE_QUERY, rows=rule_rows)
        tx.run(DELETE_EMPTY_SERIES_QUERY)

    with driver.session() as session:
        session.execute_write(write_all)

    log.info("그래프 적재: 성분 %d, 계열 연결 %d, 병용금기 %d",
             len(ingredient_rows), len(series_rows), len(rule_rows))


COUNT_QUERIES = {
    "Ingredient": "MATCH (n:Ingredient) RETURN count(n) AS c",
    "Series": "MATCH (n:Series) RETURN count(n) AS c",
    "IN_SERIES": "MATCH ()-[r:IN_SERIES]->() RETURN count(r) AS c",
    "CONTRAINDICATED": "MATCH ()-[r:CONTRAINDICATED]->() RETURN count(r) AS c",
    "SELF_LOOP": "MATCH (a)-[r:CONTRAINDICATED]->(a) RETURN count(r) AS c",
}


def count_graph(driver: Driver) -> dict[str, int]:
    """적재 후 노드·관계 수를 센다."""
    counts = {}
    for name, query in COUNT_QUERIES.items():
        records, _summary, _keys = driver.execute_query(query)
        counts[name] = records[0]["c"]
    return counts


def find_empty_sources(
    ingredient_rows: list[dict], series_rows: list[dict], rule_rows: list[dict]
) -> list[str]:
    """비어 있는 원본 이름. 하나라도 있으면 쓰지 않는다.

    빈 목록으로 쓰면 기존 금기 관계를 모두 지우고 정상 종료한다 (DUR 적재 전, DATABASE_URL 오입력 등).
    """
    sources = {"성분": ingredient_rows, "계열 연결": series_rows, "병용금기": rule_rows}
    return [name for name, rows in sources.items() if not rows]


def find_count_mismatches(
    counts: dict[str, int],
    ingredient_rows: list[dict],
    series_rows: list[dict],
    rule_rows: list[dict],
) -> list[str]:
    """적재 후 노드·관계 수가 원본과 다른 항목을 '이름: 그래프 != 원본' 문장으로 돌려준다."""
    expected = {
        "Ingredient": len(ingredient_rows),
        "Series": len({row["seriesName"] for row in series_rows}),
        "IN_SERIES": len(series_rows),
        "CONTRAINDICATED": len(rule_rows),
        "SELF_LOOP": 0,
    }
    return [
        f"{name}: 그래프 {counts.get(name)} != 원본 {value}"
        for name, value in expected.items()
        if counts.get(name) != value
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="DUR 병용금기 그래프 적재 (PostgreSQL → Neo4j)")
    parser.add_argument("--dry-run", action="store_true", help="Neo4j에 쓰지 않고 읽은 건수만 확인")
    args = parser.parse_args()

    # ① PostgreSQL에서 읽기
    with psycopg.connect(DATABASE_URL) as conn:
        ingredient_rows, series_rows, rule_rows = read_rows(conn)
    log.info("PostgreSQL: 성분 %d, 계열 연결 %d, 병용금기 %d",
             len(ingredient_rows), len(series_rows), len(rule_rows))
    if args.dry_run:
        return
    if empty := find_empty_sources(ingredient_rows, series_rows, rule_rows):
        log.error("원본이 비어 있어 그래프를 쓰지 않습니다: %s (load_dur.py 적재와 DATABASE_URL을 확인하세요)",
                  ", ".join(empty))
        sys.exit(1)

    # ② Neo4j에 쓰고 세기
    with GraphDatabase.driver(
        NEO4J_URI,
        auth=(NEO4J_USER, NEO4J_PASSWORD),
        notifications_min_severity="WARNING",  # 제약조건 '이미 있음' 같은 안내 알림은 받지 않는다
    ) as driver:
        driver.verify_connectivity()
        write_graph(driver, ingredient_rows, series_rows, rule_rows)
        counts = count_graph(driver)
    log.info("Neo4j: %s", counts)

    # ③ 원본과 다르면 실패로 끝낸다 (배포 때 놓치지 않게)
    if mismatches := find_count_mismatches(counts, ingredient_rows, series_rows, rule_rows):
        for mismatch in mismatches:
            log.error("그래프 수가 원본과 다릅니다: %s", mismatch)
        sys.exit(1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
