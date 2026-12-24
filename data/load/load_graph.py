"""PostgreSQL의 DUR 성분·병용금기 규칙과 의약품 제품을 Neo4j 그래프로 옮긴다 (이슈 #50, #51, #102).

data/load 폴더에서 실행 (PostgreSQL에 load_drug.py·load_dur.py 적재가 끝나 있고, Neo4j가 떠 있어야 함):
    python load_graph.py            # 적재 후 노드·관계 수 확인
    python load_graph.py --dry-run  # Neo4j에 쓰지 않고 PostgreSQL에서 읽은 건수만 확인

그래프 모델
    (:Ingredient {code, nameKr, nameEn})                              dur_ingredient 한 행, code UNIQUE
    (:Series {name})                                                   계열명, name UNIQUE
    (:Ingredient)-[:IN_SERIES]->(:Series)
    (:Ingredient)-[:CONTRAINDICATED {ruleId, selfMix, partnerMix, prohibitContent}]->(:Ingredient)
        dur_rule 병용금기 한 행 = 관계 하나. 방향은 원본(ingredient_code → partner_ingredient_code) 그대로
    (:Drug {itemSeq, itemName, etcOtc, atcCode, permitStatus, mtralCodes})  drug 한 행, itemSeq UNIQUE
        허가가 끝난 약(취하·유효기간만료 등)도 넣고 permitStatus로 구분한다 (#102)
        mtralCodes는 drug_ingredient의 M코드 목록 (없으면 []). DUR 성분과 이어지지 않는 약도 노드를 만든다
    (:Drug)-[:CONTAINS {mtralCodes}]->(:Ingredient)
        drug_ingredient의 M코드를 dur_ingredient_map으로 D코드에 이은 것. 약·성분 쌍마다 하나.
        mtralCodes는 이 D코드로 이어진 그 약의 M코드들 (염이 다른 M코드 둘이 한 D코드로 갈 수 있음)

같은 성분 중복은 둘 다 본다 (12/22): D코드가 있으면 CONTAINS로 염·표기 차이까지 묶고,
없으면 mtralCodes로 비교한다. M코드만 쓰면 염만 다른 같은 성분을 놓치고(D코드 하나에 M코드 여럿인 경우 533개),
D코드만 쓰면 DUR 성분과 이어지지 않는 정상 약(약 10,600개)을 판정하지 못한다.

노드는 MERGE로 갱신하고 원본에 없는 노드는 지운다. 관계는 한 트랜잭션 안에서 모두 지우고 다시 만든다.
여러 번 실행해도 결과가 같다. 원본이 비어 있으면 쓰지 않고, 적재 후 수가 원본과 다르면 종료 코드 1로 끝난다.
dur_rule.id는 load_dur.py를 다시 돌리면 바뀌므로 ruleId는 추적용으로만 두고 MERGE 열쇠로 쓰지 않는다.
"""
import argparse
import logging
import sys
from dataclasses import dataclass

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

# 허가 상태로 거르지 않는다. 허가가 끝난 약도 성분은 확인할 수 있어야 한다 (#102).
# 성분 행이 없는 약도 노드는 만든다 → LEFT JOIN.
# LEFT JOIN에서 성분이 없으면 mtral_code가 NULL인 행 하나가 되어 array_agg가 {NULL}을 만든다.
# FILTER로 NULL을 빼면 남는 행이 없어 NULL이 되므로 COALESCE로 빈 배열로 바꾼다
DRUG_SQL = """
SELECT d.item_seq AS "itemSeq",
       d.item_name AS "itemName",
       d.etc_otc AS "etcOtc",
       d.atc_code AS "atcCode",
       d.permit_status AS "permitStatus",
       COALESCE(
           array_agg(i.mtral_code ORDER BY i.mtral_code) FILTER (WHERE i.mtral_code IS NOT NULL),
           '{}'
       ) AS "mtralCodes"
FROM drug d
LEFT JOIN drug_ingredient i USING (item_seq)
GROUP BY d.item_seq
ORDER BY d.item_seq
"""

# 한 약의 M코드 둘이 같은 D코드로 이어질 수 있어 약·D코드로 묶고 M코드는 배열로 모은다.
# 같은 성분 중복을 볼 때 D코드로 이미 비교된 M코드를 M코드 쪽에서 다시 세지 않으려고 M코드를 남긴다.
CONTAINS_SQL = """
SELECT i.item_seq AS "itemSeq",
       m.ingredient_code AS "ingredientCode",
       array_agg(DISTINCT i.mtral_code ORDER BY i.mtral_code) AS "mtralCodes"
FROM drug_ingredient i
JOIN dur_ingredient_map m USING (mtral_code)
GROUP BY i.item_seq, m.ingredient_code
ORDER BY "itemSeq", "ingredientCode"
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
    (
        "CREATE CONSTRAINT drug_item_seq_unique IF NOT EXISTS "
        "FOR (d:Drug) REQUIRE d.itemSeq IS UNIQUE"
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

DRUG_QUERY = """
UNWIND $rows AS row
MERGE (d:Drug {itemSeq: row.itemSeq})
SET d.itemName = row.itemName,
    d.etcOtc = row.etcOtc,
    d.atcCode = row.atcCode,
    d.permitStatus = row.permitStatus,
    d.mtralCodes = row.mtralCodes
"""

# drug 테이블에서 빠진 약만 지운다. 허가 상태가 바뀐 약은 DRUG_QUERY가 permitStatus를 갱신한다
DELETE_STALE_DRUGS_QUERY = """
MATCH (d:Drug)
WHERE NOT d.itemSeq IN $itemSeqs
DETACH DELETE d
"""

DELETE_RELATIONSHIPS_QUERY = """
MATCH ()-[r:IN_SERIES|CONTRAINDICATED|CONTAINS]->()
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

CONTAINS_QUERY = """
UNWIND $rows AS row
MATCH (d:Drug {itemSeq: row.itemSeq})
MATCH (i:Ingredient {code: row.ingredientCode})
CREATE (d)-[:CONTAINS {mtralCodes: row.mtralCodes}]->(i)
"""

DELETE_EMPTY_SERIES_QUERY = """
MATCH (s:Series)
WHERE NOT EXISTS { (s)<-[:IN_SERIES]-() }
DELETE s
"""


# ---------------------------------------------------------------------------
# 4) 실행
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class GraphSource:
    """PostgreSQL에서 읽어 Neo4j용으로 바꾼 행 묶음."""

    ingredients: list[dict]
    series: list[dict]
    rules: list[dict]
    drugs: list[dict]
    contains: list[dict]

    def summary(self) -> str:
        return (
            f"성분 {len(self.ingredients)}, 계열 연결 {len(self.series)}, 병용금기 {len(self.rules)}, "
            f"약 {len(self.drugs)}, 약-성분 연결 {len(self.contains)}"
        )


def read_source(conn: psycopg.Connection) -> GraphSource:
    """PostgreSQL에서 성분·계열·금기·약·약-성분 행을 읽어 Neo4j용으로 바꿔 돌려준다."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(INGREDIENT_SQL)
        ingredients = cur.fetchall()
        cur.execute(SERIES_SQL)
        series = cur.fetchall()
        cur.execute(RULE_SQL)
        rules = [to_rule_row(record) for record in cur.fetchall()]
        cur.execute(DRUG_SQL)
        drugs = cur.fetchall()
        cur.execute(CONTAINS_SQL)
        contains = cur.fetchall()
    return GraphSource(ingredients, series, rules, drugs, contains)


def write_graph(driver: Driver, source: GraphSource) -> None:
    """노드는 MERGE하고 원본에 없는 노드는 지운다. 관계는 한 트랜잭션에서 지우고 다시 만든다."""
    for query in CONSTRAINT_QUERIES:
        driver.execute_query(query)

    # 순서가 바뀌면 관계가 빠지거나 지워진다. 관계를 만드는 MATCH는 노드가 없으면 에러 없이 건너뛴다:
    # 성분 → 없어진 성분 지우기 → 약 → 없어진 약 지우기 → 관계 지우기 → 계열 → 금기 → 약-성분 → 빈 계열 정리
    def write_all(tx: ManagedTransaction) -> None:
        tx.run(INGREDIENT_QUERY, rows=source.ingredients)
        tx.run(DELETE_STALE_INGREDIENTS_QUERY, codes=[row["code"] for row in source.ingredients])
        tx.run(DRUG_QUERY, rows=source.drugs)
        tx.run(DELETE_STALE_DRUGS_QUERY, itemSeqs=[row["itemSeq"] for row in source.drugs])
        tx.run(DELETE_RELATIONSHIPS_QUERY)
        tx.run(SERIES_QUERY, rows=source.series)
        tx.run(RULE_QUERY, rows=source.rules)
        tx.run(CONTAINS_QUERY, rows=source.contains)
        tx.run(DELETE_EMPTY_SERIES_QUERY)

    with driver.session() as session:
        session.execute_write(write_all)

    log.info("그래프 적재: %s", source.summary())


COUNT_QUERIES = {
    "Ingredient": "MATCH (n:Ingredient) RETURN count(n) AS c",
    "Series": "MATCH (n:Series) RETURN count(n) AS c",
    "IN_SERIES": "MATCH ()-[r:IN_SERIES]->() RETURN count(r) AS c",
    "CONTRAINDICATED": "MATCH ()-[r:CONTRAINDICATED]->() RETURN count(r) AS c",
    "SELF_LOOP": "MATCH (a)-[r:CONTRAINDICATED]->(a) RETURN count(r) AS c",
    "Drug": "MATCH (n:Drug) RETURN count(n) AS c",
    "CONTAINS": "MATCH ()-[r:CONTAINS]->() RETURN count(r) AS c",
    # DUR 성분과 이어지는 약 수 (이슈 #51 '연결 범위')
    "DRUG_WITH_INGREDIENT": "MATCH (d:Drug) WHERE EXISTS { (d)-[:CONTAINS]->() } RETURN count(d) AS c",
}


def count_graph(driver: Driver) -> dict[str, int]:
    """적재 후 노드·관계 수를 센다."""
    counts = {}
    for name, query in COUNT_QUERIES.items():
        records, _summary, _keys = driver.execute_query(query)
        counts[name] = records[0]["c"]
    return counts


def find_empty_sources(source: GraphSource) -> list[str]:
    """비어 있는 원본 이름. 하나라도 있으면 쓰지 않는다.

    빈 목록으로 쓰면 기존 노드·관계를 모두 지우고 정상 종료한다 (DUR·허가정보 적재 전, DATABASE_URL 오입력 등).
    """
    sources = {
        "성분": source.ingredients,
        "계열 연결": source.series,
        "병용금기": source.rules,
        "약": source.drugs,
        "약-성분 연결": source.contains,
    }
    return [name for name, rows in sources.items() if not rows]


def find_count_mismatches(counts: dict[str, int], source: GraphSource) -> list[str]:
    """적재 후 노드·관계 수가 원본과 다른 항목을 '이름: 그래프 != 원본' 문장으로 돌려준다."""
    expected = {
        "Ingredient": len(source.ingredients),
        "Series": len({row["seriesName"] for row in source.series}),
        "IN_SERIES": len(source.series),
        "CONTRAINDICATED": len(source.rules),
        "SELF_LOOP": 0,
        "Drug": len(source.drugs),
        "CONTAINS": len(source.contains),
        "DRUG_WITH_INGREDIENT": len({row["itemSeq"] for row in source.contains}),
    }
    return [
        f"{name}: 그래프 {counts.get(name)} != 원본 {value}"
        for name, value in expected.items()
        if counts.get(name) != value
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="DUR 병용금기·약 성분 그래프 적재 (PostgreSQL → Neo4j)")
    parser.add_argument("--dry-run", action="store_true", help="Neo4j에 쓰지 않고 읽은 건수만 확인")
    args = parser.parse_args()

    # ① PostgreSQL에서 읽기
    with psycopg.connect(DATABASE_URL) as conn:
        source = read_source(conn)
    log.info("PostgreSQL: %s", source.summary())
    if args.dry_run:
        return
    if empty := find_empty_sources(source):
        log.error("원본이 비어 있어 그래프를 쓰지 않습니다: %s "
                  "(load_drug.py·load_dur.py 적재와 DATABASE_URL을 확인하세요)", ", ".join(empty))
        sys.exit(1)

    # ② Neo4j에 쓰고 세기
    with GraphDatabase.driver(
        NEO4J_URI,
        auth=(NEO4J_USER, NEO4J_PASSWORD),
        notifications_min_severity="WARNING",  # 제약조건 '이미 있음' 같은 안내 알림은 받지 않는다
    ) as driver:
        driver.verify_connectivity()
        write_graph(driver, source)
        counts = count_graph(driver)
    log.info("Neo4j: %s", counts)

    # ③ 원본과 다르면 실패로 끝낸다 (배포 때 놓치지 않게)
    if mismatches := find_count_mismatches(counts, source):
        for mismatch in mismatches:
            log.error("그래프 수가 원본과 다릅니다: %s", mismatch)
        sys.exit(1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
