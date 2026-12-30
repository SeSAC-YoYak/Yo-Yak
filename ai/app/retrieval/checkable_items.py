"""성분을 모두 확인할 수 있는 일반의약품과 그 성분 구성 (증상 문의 검색용).

증상 문의는 SAF-01이 성분을 모두 확인한 약만 안내한다. DUR 성분과 이어지지 않은 성분이 하나라도 있으면
PARTIALLY_CHECKED로 빠지므로, 처음부터 확인할 수 있는 약 안에서 찾는다.
브랜드·성분명 사전처럼 서버 시작 때 한 번 읽는다. DUR 연결을 다시 적재하면 서버를 다시 띄워야 반영된다.
"""

import re

import psycopg

from app.retrieval.safety_data import ACTIVE_PERMIT_STATUS, load_pending_codes
from app.services.drug_search_service import EXPORT_ONLY_PATTERN

# SAF-01의 unlinked_names·has_pending_ingredient(safety_data.py)와 같은 기준이다
CHECKABLE_SQL = """
SELECT i.item_seq, d.item_name, array_agg(DISTINCT m.ingredient_code)
FROM drug_ingredient i
JOIN drug d USING (item_seq)
LEFT JOIN dur_ingredient_map m ON m.mtral_code = i.mtral_code
WHERE d.etc_otc = 'OTC' AND d.permit_status = %(permit_status)s
GROUP BY i.item_seq, d.item_name
HAVING bool_and(m.ingredient_code IS NOT NULL)
   AND NOT bool_or(i.mtral_code = ANY(%(pending)s::text[]))
"""


def load_checkable_items(conn: psycopg.Connection) -> dict[str, frozenset[str]]:
    """{품목기준코드: DUR 성분 코드 구성}. 국내에서 팔지 않는 수출용은 뺀다."""
    params = {
        "permit_status": ACTIVE_PERMIT_STATUS,
        "pending": sorted(load_pending_codes()),
    }
    return {
        item_seq: frozenset(codes)
        for item_seq, item_name, codes in conn.execute(CHECKABLE_SQL, params)
        if not re.search(EXPORT_ONLY_PATTERN, item_name)
    }
