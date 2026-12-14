from enum import StrEnum

from pydantic import Field

from app.schemas.common import CamelModel


class ComponentStatus(StrEnum):
    UP = "UP"
    DOWN = "DOWN"


class KeyStatus(StrEnum):
    CONFIGURED = "CONFIGURED"
    MISSING = "MISSING"


class HealthComponents(CamelModel):
    postgres: ComponentStatus
    # 자동 camelCase 변환은 'neo4J'로 만든다. 명세(SYS-01) 필드명 'neo4j'로 고정
    neo4j: ComponentStatus = Field(alias="neo4j")
    # 키 값은 돌려주지 않고 설정 여부만 (SYS-01)
    openai_key: KeyStatus


class HealthData(CamelModel):
    """SYS-01 응답 data. status는 postgres·neo4j 중 하나라도 DOWN이면 DOWN."""

    status: ComponentStatus
    components: HealthComponents
    version: str
