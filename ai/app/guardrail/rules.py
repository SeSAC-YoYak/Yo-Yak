"""GRD-01 규칙 파일(data/guardrail/*.yaml)을 읽고 문장과 맞춰 본다.

규칙 내용은 YAML에 두고(GRD-01 명세 '위험 증상 목록은 /data의 YAML로 관리'), 여기는 읽기와 비교만 한다.
- 띄어쓰기를 빼고 비교한다. 70대 사용자는 "죽고싶어", "숨쉬기"처럼 붙여 쓰는 일이 많다.
- all_of의 묶음마다 단어가 하나씩 있어야 맞는다. window가 있으면 그 단어들이 window 글자 안에 모여 있어야 한다.
- near가 있으면 첫째·둘째 묶음 단어 사이가 near 글자 이하여야 맞는다
  ("약을 실수로 많이 먹었어"는 잡고 "약 먹고 밥을 많이 먹었어"는 안 잡음).
- ordered가 있으면 묶음 순서대로 나와야 맞는다 ("과자를 많이 먹었는데 약…"은 안 잡음).
- exclude 단어는 걸린 단어 근처(앞뒤 EXCLUDE_MARGIN 글자)에 있을 때만 빼 준다 (감정·관용 표현).
  문장 전체에서 찾으면 "죽고 싶어. 힘들어 죽겠어"처럼 다른 곳의 관용 표현이 진짜 위험을 끈다.
- overlap_exclude 단어는 걸린 단어와 겹칠 때만 그 자리를 빼 준다 ("발목이"의 '목', "두통약"의 '두통').
  근처만 봐서 빼면 "손목이랑 입술이 부었어"처럼 옆의 진짜 증상까지 꺼진다.
"""

import itertools
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

RULES_DIR = Path(__file__).resolve().parents[3] / "data" / "guardrail"
DANGER_FILE = RULES_DIR / "danger_symptoms.yaml"
REFUSAL_FILE = RULES_DIR / "refusal_questions.yaml"

# 위험 등급. 한 문장에 여러 개가 걸리면 앞쪽 등급으로 답한다 (A > S > B)
LEVEL_PRIORITY = ("A", "S", "B")
# 제외어를 볼 범위: 걸린 단어들의 앞뒤 이 글자 수 (띄어쓰기를 뺀 글자 수)
# "손주 생각에 가슴이 아파"처럼 제외어는 보통 걸린 단어 바로 앞뒤에 붙어 나온다
EXCLUDE_MARGIN = 4
REFUSAL_REASONS = ("DIAGNOSIS", "RX_DOSE_CHANGE", "RX_STOP_DECISION")

_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """띄어쓰기를 빼고, 전각 물음표를 반각으로 바꾼다."""
    return _SPACES.sub("", text).replace("？", "?").lower()


@dataclass(frozen=True)
class Pattern:
    groups: tuple[tuple[str, ...], ...]  # 묶음마다 단어 하나씩 있어야 맞는다
    window: int | None = None
    exclude: tuple[str, ...] = ()
    level: str | None = None  # 위험 증상만 쓴다
    near: int | None = None  # 첫째·둘째 묶음 단어 사이 최대 글자 수
    ordered: bool = False  # 묶음 순서대로 나와야 맞는다
    overlap_exclude: tuple[str, ...] = ()

    def matches(
        self,
        text: str,
        exclude: tuple[str, ...] = (),
        overlap_exclude: tuple[str, ...] = (),
    ) -> bool:
        """text는 normalize를 거친 문장이다. exclude·overlap_exclude는 규칙 전체의 제외어."""
        masks = _spans(text, self.overlap_exclude + overlap_exclude)
        spans = [
            [span for span in _spans(text, group) if not _overlaps(span, masks)]
            for group in self.groups
        ]
        if not all(spans):
            return False
        excluded = _spans(text, self.exclude + exclude)
        # 묶음마다 하나씩 골라, 처음 단어 시작부터 마지막 단어 끝까지를 본다
        for combo in itertools.product(*spans):
            if self.near is not None and _gap(combo[0], combo[1]) > self.near:
                continue
            starts = [start for start, _ in combo]
            if self.ordered and starts != sorted(starts):
                continue
            start = min(starts)
            end = max(end for _, end in combo)
            too_far = self.window is not None and end - start > self.window
            if too_far or _near(excluded, start, end):
                continue
            return True
        return False


@dataclass(frozen=True)
class DangerSymptom:
    code: str
    name: str
    patterns: tuple[Pattern, ...]
    exclude: tuple[str, ...] = ()
    overlap_exclude: tuple[str, ...] = ()

    def match_level(self, text: str) -> str | None:
        """맞은 패턴 중 가장 높은 등급. 안 맞으면 None."""
        levels = {
            p.level
            for p in self.patterns
            if p.matches(text, self.exclude, self.overlap_exclude)
        }
        return next((level for level in LEVEL_PRIORITY if level in levels), None)


@dataclass(frozen=True)
class RefusalRule:
    reason: str
    patterns: tuple[Pattern, ...]
    exclude: tuple[str, ...] = ()
    overlap_exclude: tuple[str, ...] = ()

    def matches(self, text: str) -> bool:
        return any(
            p.matches(text, self.exclude, self.overlap_exclude) for p in self.patterns
        )


@dataclass(frozen=True)
class DangerRules:
    replies: dict[str, str]  # 등급 → 안내 문구
    symptoms: tuple[DangerSymptom, ...]


@dataclass(frozen=True)
class RefusalRules:
    reply: str
    rules: tuple[RefusalRule, ...]


def _spans(text: str, words: tuple[str, ...]) -> list[tuple[int, int]]:
    return [
        (match.start(), match.start() + len(word))
        for word in words
        for match in re.finditer(re.escape(word), text)
    ]


def _near(excluded: list[tuple[int, int]], start: int, end: int) -> bool:
    """제외어가 start~end 앞뒤 EXCLUDE_MARGIN 글자 안에 겹치는지"""
    return any(
        ex_start < end + EXCLUDE_MARGIN and ex_end > start - EXCLUDE_MARGIN
        for ex_start, ex_end in excluded
    )


def _overlaps(span: tuple[int, int], masks: list[tuple[int, int]]) -> bool:
    """걸린 단어 자리가 overlap_exclude 단어 자리와 한 글자라도 겹치는지"""
    return any(m_start < span[1] and m_end > span[0] for m_start, m_end in masks)


def _gap(a: tuple[int, int], b: tuple[int, int]) -> int:
    """두 단어 사이 글자 수 (붙어 있거나 겹치면 0 이하)"""
    return max(a[0], b[0]) - min(a[1], b[1])


def _words(raw: Any) -> tuple[str, ...]:
    return tuple(normalize(str(word)) for word in raw or ())


def _pattern(raw: dict[str, Any], *, needs_level: bool) -> Pattern:
    groups = tuple(_words(group) for group in raw["all_of"])
    if not groups or not all(groups):
        raise ValueError(f"all_of가 비었다: {raw}")
    level = raw.get("level")
    if needs_level and level not in LEVEL_PRIORITY:
        raise ValueError(f"알 수 없는 등급: {level}")
    window = raw.get("window")
    near = raw.get("near")
    return Pattern(
        groups=groups,
        window=int(window) if window is not None else None,
        exclude=_words(raw.get("exclude")),
        level=level,
        near=int(near) if near is not None else None,
        ordered=bool(raw.get("ordered", False)),
        overlap_exclude=_words(raw.get("overlap_exclude")),
    )


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


@lru_cache
def load_danger_rules(path: Path = DANGER_FILE) -> DangerRules:
    raw = _load_yaml(path)
    replies = {level: str(raw["replies"][level]) for level in LEVEL_PRIORITY}
    symptoms = tuple(
        DangerSymptom(
            code=item["code"],
            name=item["name"],
            exclude=_words(item.get("exclude")),
            overlap_exclude=_words(item.get("overlap_exclude")),
            patterns=tuple(_pattern(p, needs_level=True) for p in item["patterns"]),
        )
        for item in raw["symptoms"]
    )
    return DangerRules(replies=replies, symptoms=symptoms)


@lru_cache
def load_refusal_rules(path: Path = REFUSAL_FILE) -> RefusalRules:
    raw = _load_yaml(path)
    rules = []
    for item in raw["rules"]:
        if item["reason"] not in REFUSAL_REASONS:
            raise ValueError(f"알 수 없는 거절 사유: {item['reason']}")
        rules.append(
            RefusalRule(
                reason=item["reason"],
                exclude=_words(item.get("exclude")),
                overlap_exclude=_words(item.get("overlap_exclude")),
                patterns=tuple(
                    _pattern(p, needs_level=False) for p in item["patterns"]
                ),
            )
        )
    return RefusalRules(reply=str(raw["reply"]), rules=tuple(rules))
