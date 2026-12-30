"""약 상자 사진 인식(REG-08) 스키마.

- ExtractedBox: OpenAI가 사진에서 읽은 값. 서버 안에서만 쓴다
- BoxRecognitionResult: 상담(CHT-06)에 돌려주는 결과. 의약품 DB 대조 결과가 들어간다

사람 이름·약국 이름 칸을 두지 않는다 (NFR-002).
"""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import CamelModel
from app.schemas.prescription import DrugCandidate, NameStatus

# Structured Outputs strict 모드라 모든 칸을 필수로 두고, 못 읽은 값은 null로 받는다.


class ExtractedBox(BaseModel):
    recognized_name: str | None = Field(
        description="약 상자에 적힌 제품 이름 그대로. 못 읽거나 하나로 정할 수 없으면 null"
    )
    strength: str | None = Field(
        description="제품 이름과 떨어져 따로 적힌 함량 그대로. 없으면 null"
    )


class BoxRecognitionResult(CamelModel):
    """docs/api/REG-08.md 출력. 대조하지 못한 칸은 null이다."""

    recognized_name: str | None
    name_status: NameStatus
    item_seq: str | None
    item_name: str | None
    etc_otc: Literal["OTC", "ETC"] | None
    candidates: list[DrugCandidate]
