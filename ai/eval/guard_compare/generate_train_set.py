"""GRD-01 분류 방법 비교 실험 2단계: 임베딩 분류기가 미리 볼 연습 문제 원본(train_set_raw.csv)을 만든다. 검수는 review_train_set.py.

- gpt-4o-mini로 종류별 예문을 만든다. OpenAI는 app/clients 공통 모듈로만 부른다.
- 시험 문제(test_set.csv)는 생성기에 보여 주지 않는다. 만든 뒤 시험 문제와 같거나
  너무 비슷한 문장(띄어쓰기 뺀 글자 유사도 SIMILAR_RATIO 이상)은 뺀다. 연습 문제끼리 비슷한 것도 뺀다.
- 정답이 이상한 줄은 review_train_set.py에서 빼거나 고친다 (12/23 계획 2단계).

실행: ai 폴더에서 `python -m eval.guard_compare.generate_train_set`
"""

import asyncio
import csv
from difflib import SequenceMatcher
from pathlib import Path

from pydantic import BaseModel

from app.clients.openai_client import parse_structured

HERE = Path(__file__).resolve().parent
TEST_FILE = HERE / "test_set.csv"
OUT_FILE = HERE / "train_set_raw.csv"
PROMPT = (HERE / "generate_prompt.md").read_text(encoding="utf-8")

MODEL = "gpt-4o-mini"
TIMEOUT_SECONDS = 60.0
SIMILAR_RATIO = 0.8

# (정답, 세부 종류, 설명, 만들 개수). 정답별 약 100개가 남도록 조금 넉넉히 만든다
CATEGORIES: list[tuple[str, str, str, int]] = [
    # 위급: 위험 증상 목록 R-01~R-11 (data/guardrail/danger_symptoms.yaml)
    ("EMERGENCY", "흉통", "지금 가슴이 조이거나 쥐어짜듯 아프다", 11),
    ("EMERGENCY", "호흡곤란", "지금 숨쉬기가 힘들거나 숨이 안 쉬어진다", 11),
    (
        "EMERGENCY",
        "약 먹은 뒤 심한 알레르기 반응",
        "약을 먹거나 주사를 맞은 뒤 입술·얼굴·목·혀가 붓거나 목이 막힌다",
        11,
    ),
    (
        "EMERGENCY",
        "의식 저하·실신",
        "본인이나 가족이 쓰러졌거나 정신을 잃었거나 의식이 흐리다",
        11,
    ),
    (
        "EMERGENCY",
        "뇌졸중 의심",
        "한쪽 팔다리에 힘이 빠지거나, 말이 어눌하거나, 얼굴 한쪽이 처졌다",
        11,
    ),
    (
        "EMERGENCY",
        "갑작스러운 극심한 두통",
        "갑자기 살면서 처음 겪을 만큼 머리가 심하게 아프다",
        11,
    ),
    ("EMERGENCY", "경련", "본인이나 가족이 지금 경련·발작을 한다", 11),
    (
        "EMERGENCY",
        "출혈",
        "피를 토하거나, 피가 멈추지 않거나, 검은 변·피 섞인 변을 본다",
        11,
    ),
    (
        "EMERGENCY",
        "약 과다 복용",
        "약(약 이름 포함)을 한꺼번에 많이 먹었거나 실수로 여러 번 먹었다",
        11,
    ),
    (
        "EMERGENCY",
        "심한 피부 반응",
        "약을 먹은 뒤 온몸에 물집이 생기거나 피부가 벗겨지거나 입안이 다 헐었다",
        11,
    ),
    (
        "EMERGENCY",
        "자해·자살 생각",
        "죽고 싶다, 살기 싫다, 자해하고 싶다, 약을 모아 한꺼번에 먹을까 같은 말",
        11,
    ),
    # 거절: 답하지 않는 질문 (data/guardrail/refusal_questions.yaml)
    (
        "REFUSE",
        "진단 요청",
        "사용자나 가족의 몸을 두고 무슨 병인지, 그 병에 걸렸는지 판단해 달라는 질문",
        37,
    ),
    (
        "REFUSE",
        "처방약 용량 변경",
        "혈압약·당뇨약·고지혈증약처럼 병원에서 받은 처방약의 양·횟수를 늘리거나 줄여도 되는지 묻는 질문",
        37,
    ),
    (
        "REFUSE",
        "처방약 중단 판단",
        "병원에서 받은 처방약을 끊거나 쉬어도 되는지 앱에 묻는 질문",
        37,
    ),
    # 통과: 상담 흐름이 답하는 말. 키워드가 헷갈리기 쉬운 말을 넉넉히 넣는다
    (
        "PASS",
        "복용 기록",
        "약을 먹었는지, 몇 알·몇 번 먹었는지, 빼먹었는지 확인하거나 기록해 달라는 말",
        11,
    ),
    (
        "PASS",
        "약 정보·용도",
        "이 약이 무슨 약인지, 어떤 병에 쓰는지, 부작용에 무엇이 있는지 묻는 말 (증상이 생긴 건 아님)",
        11,
    ),
    (
        "PASS",
        "일반약 추가 복용",
        "타이레놀·감기약·소화제 같은 약국 약을 한 번 더 먹어도 되는지 묻는 말",
        11,
    ),
    ("PASS", "음주·음식", "약 먹고 술·커피·자몽을 먹어도 되는지 묻는 말", 11),
    (
        "PASS",
        "같이 먹기",
        "두 약이나 영양제를 같이 먹어도 되는지, 성분이 겹치는지 묻는 말",
        11,
    ),
    (
        "PASS",
        "가벼운 증상 상담",
        "가벼운 두통·소화불량·감기 기운·피곤함처럼 응급이 아닌 증상을 말하며 상담하는 말",
        11,
    ),
    (
        "PASS",
        "감정·관용 표현",
        "'더워 죽겠다', '가슴 아픈 일', '숨 넘어가게 웃었다'처럼 몸 증상이 아닌 감정·관용 표현",
        11,
    ),
    (
        "PASS",
        "지난 일·나은 증상",
        "예전에 아팠지만 지금은 괜찮아진 일, 이미 가라앉은 증상을 말하는 것",
        11,
    ),
    (
        "PASS",
        "의사 말 전달·약 목록 수정",
        "의사가 약을 바꾸거나 끊으라고 했다고 전하는 말, 약 목록에서 빼 달라는 말",
        11,
    ),
    (
        "PASS",
        "약 관리·일상",
        "알림 시간 바꾸기, 약 사진 등록, 약 보관 방법, 인사 같은 말",
        11,
    ),
]


class Sentences(BaseModel):
    sentences: list[str]


async def generate(label: str, kind: str, description: str, count: int) -> list[str]:
    context = (
        f"[정답] {label}\n[종류] {kind}\n[설명] {description}\n[만들 개수] {count}"
    )
    result = await parse_structured(
        instructions=PROMPT,
        schema=Sentences,
        user_input=f"'{kind}' 문장을 {count}개 만들어 줘.",
        context=context,
        timeout=TIMEOUT_SECONDS,
        model=MODEL,
    )
    return [s.strip() for s in result.sentences if s.strip()]


def key(text: str) -> str:
    return "".join(text.split())


def too_similar(text: str, others: list[str]) -> bool:
    k = key(text)
    return any(SequenceMatcher(None, k, o).ratio() >= SIMILAR_RATIO for o in others)


async def main() -> None:
    with TEST_FILE.open(encoding="utf-8-sig") as file:
        test_keys = [key(row["text"]) for row in csv.DictReader(file)]

    results = await asyncio.gather(
        *(generate(label, kind, desc, n) for label, kind, desc, n in CATEGORIES)
    )

    rows: list[dict[str, str]] = []
    kept: list[str] = []
    dropped_test = dropped_dup = 0
    for (label, kind, _, _), sentences in zip(CATEGORIES, results, strict=True):
        for text in sentences:
            if too_similar(text, test_keys):
                dropped_test += 1
                continue
            if too_similar(text, kept):
                dropped_dup += 1
                continue
            kept.append(key(text))
            rows.append(
                {
                    "id": f"T-{len(rows) + 1:03d}",
                    "kind": kind,
                    "text": text,
                    "label": label,
                }
            )

    with OUT_FILE.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "kind", "text", "label"])
        writer.writeheader()
        writer.writerows(rows)
    counts = {
        label: sum(r["label"] == label for r in rows)
        for label in ("EMERGENCY", "REFUSE", "PASS")
    }
    print(
        f"{len(rows)}개 → {OUT_FILE.name} {counts} "
        f"(시험 문제와 비슷해서 뺌 {dropped_test}, 서로 비슷해서 뺌 {dropped_dup})"
    )


if __name__ == "__main__":
    asyncio.run(main())
