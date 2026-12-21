"""약 이름 정규화. 규칙과 코드는 data/에 있는 것을 그대로 쓰고 여기서 다시 만들지 않는다.

drug.item_name_norm은 data/load/normalize.py로 만든 값이다. 검색어도 같은 함수로 바꿔야
'노바스크 정 5 mg'과 '노바스크정5밀리그람(암로디핀베실산염)'이 같은 글자('노바스크정5mg')가 된다.

- 코드: data/load/normalize.py
- 규칙: data/mapping/tables/drug_name_normalization.yaml
"""

from collections.abc import Callable
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
NORMALIZE_FILE = DATA_DIR / "load" / "normalize.py"
MAPPING_DIR = DATA_DIR / "mapping" / "tables"


def _load_normalize_function() -> Callable[[str], str]:
    """data/load/normalize.py의 normalize_drug_name을 가져온다.

    data/load는 패키지가 아니라서 파일 경로로 읽는다. normalize.py는 config.py(루트 .env를
    환경변수로 올림)를 import하지 않고 자기 위치에서 매핑표 경로를 찾는다 (#48).
    그래서 AI 서버 설정(ai/.env)이 바뀌지 않는다. 테스트가 이 동작을 지킨다.
    """
    spec = spec_from_file_location("yoyak_data_normalize", NORMALIZE_FILE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.normalize_drug_name


# 약 이름 → 비교용 이름. 예: '다이아벡스정500' → '다이아벡스정500mg'
normalize_drug_name = _load_normalize_function()
