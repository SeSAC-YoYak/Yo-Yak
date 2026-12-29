"""모델이 도구를 고르는 호출의 공통 형식. 모델 회사가 달라도 같은 입력과 출력을 쓴다.

- 보낼 때: 각 호출 모듈(openai_client 등)이 ToolSpec을 그 회사의 도구 형식으로 바꾼다
- 받을 때: 응답을 ToolTurn으로 바꾼다. SDK의 응답 객체는 모듈 밖으로 내보내지 않는다
- 이어 부를 때: 실행 결과를 ToolStep에 담아 다시 넘긴다
"""

from dataclasses import dataclass
from typing import Any, Literal

from openai import pydantic_function_tool
from pydantic import BaseModel

# required: 도구를 꼭 고른다 / auto: 도구를 고르거나 답을 쓴다 / none: 답만 쓴다
ToolChoice = Literal["required", "auto", "none"]


@dataclass(frozen=True)
class ToolSpec:
    """도구 정의 하나. parameters는 회사와 관계없는 JSON Schema다."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """모델이 고른 도구 하나. arguments는 JSON 문자열이고, 형식 확인은 부르는 쪽이 한다."""

    call_id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ToolTurn:
    """모델 응답 한 번. calls가 비어 있으면 text가 답변이다."""

    text: str = ""
    calls: tuple[ToolCall, ...] = ()
    # 이어 부를 때 같은 호출 모듈에 그대로 돌려줄 값 (모델의 추론 내용 등). 회사마다 모양이 달라
    # 부르는 쪽은 읽지 않는다. 대화 내용이 들어 있으니 로그에도 남기지 않는다
    provider_items: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class ToolStep:
    """도구를 고른 응답과 그 실행 결과. outputs는 turn.calls와 같은 순서다."""

    turn: ToolTurn
    outputs: tuple[str, ...]


def to_tool_spec(name: str, schema: type[BaseModel]) -> ToolSpec:
    """도구 입력 모델을 JSON Schema로 바꾼다. 설명은 schema의 docstring이다.

    schema의 모든 칸을 필수로 두고, 없을 수 있는 값은 None을 허용하는 타입으로 표시한다.
    """
    function = pydantic_function_tool(schema, name=name)["function"]
    return ToolSpec(
        function["name"], function.get("description", ""), function["parameters"]
    )
