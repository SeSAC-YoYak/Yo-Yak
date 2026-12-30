"""DUR 복합제 규칙의 조건 성분을 약의 성분 코드와 맞춘다 (#151). SAF-01과 DRG-02가 함께 쓴다."""

from collections.abc import Iterable

# 조건에만 나오고 dur_ingredient에는 없는 코드 → 같은 성분이 약에서 이어지는 코드.
# 약의 성분이 모두 이어져 있으면 확인하지 못했다는 안내도 없이 규칙이 빠진다.
# 그런 약을 모두 찾아 결과가 달라지는 것만 넣었다 (12/30). 이소니코틴산히드라짓·침강탄산칼슘·
# 테노포비르디소프록실은 조건 없는 규칙이 이미 같은 약을 경고한다
_LINKED_CODES = {"D001266": "D000852"}  # 카페인무수물 → 카페인


def to_linked_codes(mix_codes: Iterable[str]) -> set[str]:
    return {_LINKED_CODES.get(code, code) for code in mix_codes}
