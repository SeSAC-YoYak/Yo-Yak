"""data/raw/dur_*의 DUR 성분정보를 dur_ingredient → dur_ingredient_map → dur_rule 순서로 적재.

data/load 폴더에서 실행 (DB가 떠 있어야 함):
    python load_dur.py            # 적재
    python load_dur.py --dry-run  # DB 없이 행 만들기와 건수만 확인

dur_ingredient는 ON CONFLICT로 갱신하고, dur_ingredient_map·dur_rule은 자연키가 없어
한 트랜잭션 안에서 지우고 다시 넣는다. 여러 번 실행해도 결과가 같다.
dur_ingredient_map에는 보완 연결 CSV(data/mapping/tables/dur_ingredient_map_extra.csv, #102)도 함께 넣는다.
review_status가 AUTO·APPROVED인 행만 넣고 PENDING·REJECTED는 넣지 않는다.
정제 규칙 R1~R13은 data/README.md의 "DUR 성분정보 적재 > 정제 규칙" 표에 정리했다.
"""
import argparse
import csv
import logging
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import psycopg

from config import DATABASE_URL, MAPPING_DIR
from fetch_dur import TARGETS
from load_drug import clean_text, iter_items, upsert

log = logging.getLogger(__name__)

# build_dur_map.py가 만들고 사람이 검수하는 보완 연결 (#102)
EXTRA_MAP_PATH = MAPPING_DIR / "dur_ingredient_map_extra.csv"
LOADED_STATUSES = {"AUTO", "APPROVED"}
SKIPPED_STATUSES = {"PENDING", "REJECTED"}

# fetch_dur.TARGETS 이름 → dur_rule.rule_type
RULE_TYPES = {
    "contraindication": "CONTRAINDICATION",
    "age": "AGE",
    "pregnancy": "PREGNANCY",
    "capacity": "CAPACITY",
    "period": "PERIOD",
    "elderly": "ELDERLY",
    "efficacy_dup": "EFFICACY_DUP",
}

M_CODE = re.compile(r"\[(M\d+)\]")        # R7: ORI의 [M083733]이름 → M083733 (A·C·I코드는 제품과 안 이어짐)
D_CODE = re.compile(r"\[(D\d+)\]")        # R10-b: MIX의 [D001266]이름 → D001266
AGE_BASE = re.compile(r"^\s*(\d+)\s*(세|개월|주|일)\s*(미만|이하|초과|이상)\s*$")
AGE_UNIT = {"세": "YEAR", "개월": "MONTH", "주": "WEEK", "일": "DAY"}
AGE_CONDITION = {"미만": "LT", "이하": "LTE", "초과": "GT", "이상": "GTE"}
PREGNANCY_GRADE = re.compile(r"^\s*([12])\s*등급\s*$")


@dataclass(frozen=True)
class Side:
    """규칙의 한쪽 성분. 병용금기는 본인(INGR_*)과 상대(MIXTURE_INGR_*) 두 개가 있다."""
    code: str
    name_kr: str | None
    name_en: str | None
    mix_type: str            # SINGLE / MIX
    mix_codes: str | None    # 함께 있어야 하는 성분 D코드, 쉼표 구분
    m_codes: tuple[str, ...]


def read_side(item: dict, prefix: str = "") -> Side | None:
    """R3: 병용금기(INGR_KOR_NAME·ORI·MIX)와 나머지 6종(INGR_NAME·ORI_INGR·MIX_INGR)의 칸 이름을 맞춘다."""
    code = clean_text(item.get(f"{prefix}INGR_CODE"))
    if not code:
        return None
    name_kr = clean_text(item.get(f"{prefix}INGR_KOR_NAME") or item.get(f"{prefix}INGR_NAME"))
    ori = item.get(f"{prefix}ORI") if prefix or "ORI" in item else item.get("ORI_INGR")
    mix = item.get(f"{prefix}MIX") if prefix or "MIX" in item else item.get("MIX_INGR")
    mix_codes = ",".join(D_CODE.findall(mix or "")) or None
    # R5: 복합인데 함께 있어야 하는 성분이 비어 있으면 단일로 본다 (발프로산 등 4건)
    is_mix = item.get(f"{prefix}MIX_TYPE") == "복합" and mix_codes is not None
    return Side(
        code=code,
        name_kr=name_kr,
        name_en=clean_text(item.get(f"{prefix}INGR_ENG_NAME")),
        mix_type="MIX" if is_mix else "SINGLE",
        mix_codes=mix_codes if is_mix else None,
        m_codes=tuple(M_CODE.findall(ori or "")),
    )


def parse_age(text: str | None) -> tuple[int, str, str] | None:
    """R10-a: '30개월 이하' → (30, 'MONTH', 'LTE'). 형식이 다르면 None."""
    match = AGE_BASE.match(text or "")
    if not match:
        return None
    value, unit, condition = match.groups()
    return int(value), AGE_UNIT[unit], AGE_CONDITION[condition]


def parse_grade(text: str | None) -> int | None:
    """R12: '1등급' → 1."""
    match = PREGNANCY_GRADE.match(text or "")
    return int(match.group(1)) if match else None


def build_rows() -> tuple[list[tuple], list[tuple], list[tuple]]:
    """원본 7종을 읽어 (성분 행, 성분-주성분 매핑 행, 규칙 행)을 만든다.

    보완 연결 CSV는 여기서 합치지 않는다. fetch_dur_product.py·build_dur_map.py가 이 결과로
    'M코드가 없는 성분'을 찾으므로, 합치면 이미 보완한 성분이 다음 추출 대상에서 빠진다.
    """
    ingredients: dict[str, list] = {}       # D코드 → [name_kr, name_en, series_name]
    mappings: set[tuple[str, str]] = set()  # (D코드, M코드)
    rules: dict[tuple, None] = {}           # 순서를 지키는 중복 제거용 (R2)
    skipped: Counter = Counter()

    for name, (_, folder) in TARGETS.items():
        rule_type = RULE_TYPES[name]
        for item in iter_items(folder):
            # R1: 삭제 표시 행 제외 (정책 5번)
            if item.get("DEL_YN") == "삭제":
                skipped[f"{name} 삭제 표시"] += 1
                continue

            sides = [read_side(item)]
            if rule_type == "CONTRAINDICATION":
                sides.append(read_side(item, "MIXTURE_"))
            if any(side is None or not side.name_kr for side in sides):
                skipped[f"{name} 성분 코드·이름 없음"] += 1
                continue

            for side in sides:
                # R8: 성분은 본인·상대 모두 넣는다. 이름이 D코드마다 하나뿐이라 처음 값을 쓴다
                ingredients.setdefault(side.code, [side.name_kr, side.name_en, None])
                # R6: 성분 매핑은 단일 행의 ORI만 (복합 행 ORI에는 복합제의 다른 성분 코드가 섞여 있음)
                if side.mix_type == "SINGLE":
                    mappings.update((side.code, m) for m in side.m_codes)

            # R9: 계열명은 효능군중복에만 있다
            if rule_type == "EFFICACY_DUP":
                ingredients[sides[0].code][2] = clean_text(item.get("SERS_NAME"))

            age = None
            if rule_type == "AGE":
                age = parse_age(item.get("AGE_BASE"))
                if age is None:
                    skipped[f"연령 기준 형식 다름 {item.get('AGE_BASE')!r}"] += 1
                    continue

            own = sides[0]
            partner = sides[1] if len(sides) > 1 else None
            row = (
                rule_type,
                own.code,
                partner.code if partner else None,
                own.mix_type,
                own.mix_codes,
                *(age or (None, None, None)),
                clean_text(item.get("AGE_BASE")) if age else None,
                clean_text(item.get("MAX_QTY")),
                clean_text(item.get("MAX_DOSAGE_TERM")),
                clean_text(item.get("EFFECT_CODE")),
                clean_text(item.get("PROHBT_CONTENT")),
                clean_text(item.get("REMARK")),
                clean_text(item.get("FORM_NAME")),                                    # R11
                parse_grade(item.get("GRADE")) if rule_type == "PREGNANCY" else None,  # R12
                partner.mix_codes if partner else None,  # R13: 상대가 복합제일 때만 금기 (MIXTURE_MIX)
            )
            if row in rules:
                skipped[f"{name} 같은 규칙 중복"] += 1   # R2
            rules[row] = None

    if skipped:
        log.warning("건너뛰거나 정리한 행: %s", dict(skipped))
    ingredient_rows = [(code, *values) for code, values in ingredients.items()]
    return ingredient_rows, sorted(mappings), list(rules)


def read_extra_map(path: Path = EXTRA_MAP_PATH) -> list[tuple[str, str]]:
    """보완 연결 CSV에서 적재할 (D코드, M코드)만 읽는다. 검수 상태나 코드 형식이 잘못된 행이 있으면 ValueError."""
    rows = []
    with path.open(encoding="utf-8", newline="") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            status = row["review_status"]
            if status not in LOADED_STATUSES | SKIPPED_STATUSES:
                # 오타(예: approved)를 넘기면 검수한 연결이 조용히 빠진다
                raise ValueError(f"{path.name} {line_no}행: 알 수 없는 review_status {status!r}")
            code, mtral_code = row["ingredient_code"], row["mtral_code"]
            if not re.fullmatch(r"D\d+", code) or not re.fullmatch(r"M\d+", mtral_code):
                raise ValueError(f"{path.name} {line_no}행: 코드 형식이 다름 {code!r}, {mtral_code!r}")
            if status in LOADED_STATUSES:
                rows.append((code, mtral_code))
    return rows


def merge_extra_map(
    map_rows: list[tuple[str, str]], extra_rows: list[tuple[str, str]], ingredient_codes: set[str]
) -> list[tuple[str, str]]:
    """원본 매핑에 보완 연결을 합친다. 원본에도 있는 쌍은 하나로 합친다.

    dur_ingredient에 없는 D코드(원본에서 삭제된 성분)는 외래 키 오류로 적재 전체가 실패하므로 빼고 알린다.
    """
    if unknown := sorted({code for code, _ in extra_rows} - ingredient_codes):
        log.warning("보완 연결 중 dur_ingredient에 없어 뺀 성분 %d개: %s", len(unknown), ", ".join(unknown))
    return sorted({*map_rows, *(row for row in extra_rows if row[0] in ingredient_codes)})


def build_load_rows() -> tuple[list[tuple], list[tuple], list[tuple]]:
    """적재할 행. build_rows 결과의 매핑에 보완 연결 CSV를 더한다."""
    ingredient_rows, map_rows, rule_rows = build_rows()
    merged = merge_extra_map(map_rows, read_extra_map(), {row[0] for row in ingredient_rows})
    log.info("매핑: 원본 %d건 + 보완 %d건", len(map_rows), len(merged) - len(map_rows))
    return ingredient_rows, merged, rule_rows


INGREDIENT_SQL = """
INSERT INTO dur_ingredient (ingredient_code, name_kr, name_en, series_name)
VALUES (%s, %s, %s, %s)
ON CONFLICT (ingredient_code) DO UPDATE SET
    name_kr = EXCLUDED.name_kr, name_en = EXCLUDED.name_en, series_name = EXCLUDED.series_name
"""

MAP_SQL = "INSERT INTO dur_ingredient_map (ingredient_code, mtral_code) VALUES (%s, %s)"

RULE_SQL = """
INSERT INTO dur_rule (
    rule_type, ingredient_code, partner_ingredient_code, mix_type, mix_ingredients,
    age_value, age_unit, age_condition, age_base_text,
    max_daily_qty, max_dosage_term, effect_code, prohibit_content, remark,
    form_name, pregnancy_grade, partner_mix_ingredients
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


def dry_run() -> None:
    """DB 없이 행 만들기만 해서 건수를 확인한다."""
    ingredient_rows, map_rows, rule_rows = build_load_rows()
    log.info("dur_ingredient %d건, dur_ingredient_map %d건, dur_rule %d건",
             len(ingredient_rows), len(map_rows), len(rule_rows))
    log.info("규칙 종류별: %s", dict(Counter(row[0] for row in rule_rows)))


def load() -> None:
    ingredient_rows, map_rows, rule_rows = build_load_rows()
    with psycopg.connect(DATABASE_URL) as conn:
        upsert(conn, INGREDIENT_SQL, ingredient_rows)
        log.info("dur_ingredient %d건 적재", len(ingredient_rows))

        # 매핑·규칙은 지우고 다시 넣기. with 블록 하나가 트랜잭션이라 중간에 실패하면 이전 상태로 돌아간다
        with conn.transaction(), conn.cursor() as cur:
            cur.execute("DELETE FROM dur_rule")
            cur.execute("DELETE FROM dur_ingredient_map")
            cur.executemany(MAP_SQL, map_rows)
            cur.executemany(RULE_SQL, rule_rows)
        log.info("dur_ingredient_map %d건, dur_rule %d건 적재", len(map_rows), len(rule_rows))


def main() -> None:
    parser = argparse.ArgumentParser(description="DUR 성분정보 적재")
    parser.add_argument("--dry-run", action="store_true", help="DB 없이 건수만 확인")
    args = parser.parse_args()
    dry_run() if args.dry_run else load()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
