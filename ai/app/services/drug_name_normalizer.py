"""약 이름 정규화. 규칙과 코드는 data/에 있는 것을 그대로 쓰고 여기서 다시 만들지 않는다.

drug.item_name_norm은 data/load/normalize.py로 만든 값이다. 검색어도 같은 함수로 바꿔야
'노바스크 정 5 mg'과 '노바스크정5밀리그람(암로디핀베실산염)'이 같은 글자('노바스크정5mg')가 된다.

- 코드: data/load/normalize.py
- 규칙: data/mapping/tables/drug_name_normalization.yaml
"""

import sys
from collections.abc import Callable
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
NORMALIZE_FILE = DATA_DIR / "load" / "normalize.py"
MAPPING_DIR = DATA_DIR / "mapping" / "tables"


def _load_normalize_function() -> Callable[[str], str]:
    """data/load/normalize.py의 normalize_drug_name을 가져온다.

    normalize.py는 `from config import MAPPING_DIR`로 data/load/config.py를 읽는데, 그 파일은 루트 .env를
    환경변수로 올려 ai/.env 값을 덮을 수 있다. 그래서 읽는 동안에만 MAPPING_DIR만 있는 config로 바꿔 둔다.
    """
    spec = spec_from_file_location("yoyak_data_normalize", NORMALIZE_FILE)
    module = module_from_spec(spec)

    config = ModuleType("config")
    config.MAPPING_DIR = MAPPING_DIR
    previous = sys.modules.get("config")
    sys.modules["config"] = config
    try:
        spec.loader.exec_module(module)
    finally:
        if previous is None:
            del sys.modules["config"]
        else:
            sys.modules["config"] = previous
    return module.normalize_drug_name


# 약 이름 → 비교용 이름. 예: '다이아벡스정500' → '다이아벡스정500mg'
normalize_drug_name = _load_normalize_function()
