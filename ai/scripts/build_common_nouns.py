"""app/resources/common_nouns.txt 만들기. Kiwi 기본 사전의 일반 명사(NNG)와 어근(XR), 한글 두 글자 이상.

ai 폴더에서 실행: python scripts/build_common_nouns.py
라이선스 사본(common_nouns.LICENSE.txt, common_nouns.NOTICE.txt)도 같은 패키지에서 함께 복사한다.
서버는 결과 파일만 읽는다. kiwipiepy 버전을 올려도 다시 만들 필요는 없다.
"""

import re
from importlib.metadata import distribution
from itertools import groupby
from pathlib import Path

from kiwipiepy import Kiwi

OUTPUT = Path(__file__).resolve().parents[1] / "app" / "resources" / "common_nouns.txt"
LICENSE_FILES = ("LICENSE.txt", "NOTICE")
FIRST_WORD_ID = 100  # 앞 번호는 사전에 없는 말에 붙는 품사 기본값


def dictionary_nouns() -> list[str]:
    kiwi = Kiwi(num_workers=1, load_multi_dict=False, load_typo_dict=False)
    nouns: set[str] = set()
    word_id = FIRST_WORD_ID
    while True:
        try:
            morpheme = kiwi.morpheme(word_id)
        except ValueError:  # 사전 끝
            return sorted(nouns)
        if morpheme.tag in ("NNG", "XR") and re.fullmatch("[가-힣]{2,}", morpheme.form):
            nouns.add(morpheme.form)
        word_id += 1


def copy_license_files() -> None:
    """Apache-2.0 4조: 다시 배포할 때 라이선스 사본과 NOTICE를 함께 둔다."""
    package_files = distribution("kiwipiepy_model").files or []
    for name in LICENSE_FILES:
        source = next(file for file in package_files if file.name == name)
        target = OUTPUT.with_name(f"common_nouns.{Path(name).stem}.txt")
        text = source.locate().read_text(encoding="utf-8")
        target.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    nouns = dictionary_nouns()
    model_version = distribution("kiwipiepy_model").version
    lines = [
        f"# 출처: kiwipiepy_model {model_version} 기본 사전, 일반 명사 {len(nouns)}개 (https://github.com/bab2min/kiwipiepy)",
        "# Copyright 2017-2026 Minchul Lee and the Kiwi, kiwipiepy contributors",
        "# Apache License 2.0: common_nouns.LICENSE.txt, common_nouns.NOTICE.txt",
        "# 바꾼 점: 원본 사전에서 한글 두 글자 이상인 일반 명사(NNG)와 어근(XR)의 낱말만 뽑아 다시 정리함",
        "# 만드는 법: scripts/build_common_nouns.py. 첫 글자가 같은 낱말을 한 줄에 둔다",
        *(" ".join(group) for _, group in groupby(nouns, key=lambda noun: noun[0])),
    ]
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    copy_license_files()
    print(f"{OUTPUT.name}: {len(nouns)}개, {OUTPUT.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
