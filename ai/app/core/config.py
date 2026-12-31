from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# ai/.env (실행 위치와 상관없이 ai 폴더 기준). 루트 .env(docker compose용)와는 다른 파일이다.
AI_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

# 위험 판정(GRD-01)·근거 검증(GRD-02) 판정 모델. gpt-4o-mini가 2027-01-14에 종료되어 바꿨다
# (비교 결과: docs/experiments/judge-model-compare.md)
DEFAULT_JUDGE_MODEL = "gpt-6-luna"

# OpenAI reasoning effort 값 (Responses API reasoning.effort)
ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]

# Claude effort 값 (Anthropic API output_config.effort)
ClaudeEffort = Literal["low", "medium", "high", "xhigh", "max"]
DEFAULT_CLAUDE_EFFORT: ClaudeEffort = "low"


class Settings(BaseSettings):
    """AI 서버 환경변수. 목록은 docs/dev-environment.md 9번 'AI 서버 — .env' + INTERNAL_API_KEY.

    키·비밀번호는 SecretStr로 받아 로그·repr에 값이 찍히지 않게 한다.
    값이 없거나 빈 문자열이면 None으로 두고, 그 값이 필요한 기능에서 확인한다.
    """

    model_config = SettingsConfigDict(
        env_file=AI_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_version: str = "0.1.0"

    # 서버 간 호출(backend → ai) 키. 헤더 X-Internal-Api-Key와 비교한다 (git-convention 8.1, 12/11).
    internal_api_key: SecretStr | None = None

    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    # 위험 판정·근거 검증이 같이 쓰는 판정 모델. 상담용 OPENAI_MODEL을 바꿔도 판정이 바뀌지 않게
    # 따로 둔다. 비어 있으면 기본 모델을 쓴다.
    openai_judge_model: str = DEFAULT_JUDGE_MODEL
    # 비어 있으면 temperature를 보내지 않는다 (temperature를 받지 않는 모델로 바꿀 때)
    openai_judge_temperature: float | None = 0
    # gpt-6-luna는 "none"일 때만 temperature=0을 받는다 (12/30 확인). 비어 있으면 보내지 않는다
    openai_judge_reasoning_effort: ReasoningEffort | None = "none"
    openai_embedding_model: str = "text-embedding-3-large"
    # schema.sql doc_chunk.embedding VECTOR(1536)과 같아야 한다 (12/14 결정)
    openai_embedding_dimensions: int = 1536

    # Claude 호출 모듈 (GPT·Claude 비교 실험용, #156). 키·예산은 팀 확인 전
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str | None = None
    # 생각하는 양. Opus 5.5는 생각을 끌 수 없고 effort로만 줄인다 (모델 기본값 medium).
    # 상담 에이전트 호출 제한이 4초(AGENT_TIMEOUT_SECONDS)라 low로 둔다. 비교 실험에서 다시 정한다 (#161)
    anthropic_effort: ClaudeEffort = DEFAULT_CLAUDE_EFFORT

    database_url: SecretStr | None = None
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: SecretStr | None = None

    data_go_kr_service_key: SecretStr | None = None
    foodsafety_api_key: SecretStr | None = None

    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_host: str | None = None

    @field_validator(
        "internal_api_key",
        "openai_api_key",
        "openai_model",
        "openai_judge_temperature",
        "openai_judge_reasoning_effort",
        "anthropic_api_key",
        "anthropic_model",
        "database_url",
        "neo4j_password",
        "data_go_kr_service_key",
        "foodsafety_api_key",
        "langfuse_public_key",
        "langfuse_secret_key",
        "langfuse_host",
        mode="before",
    )
    @classmethod
    def blank_to_none(cls, value: object) -> object:
        # .env.example을 복사하면 'OPENAI_API_KEY=' 처럼 빈 값이 들어온다. 설정 안 함으로 본다.
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("openai_judge_model", mode="before")
    @classmethod
    def blank_judge_model_to_default(cls, value: object) -> object:
        # 비워 두면 OPENAI_MODEL로 넘어가지 않고 기본 판정 모델을 쓴다
        if isinstance(value, str) and not value.strip():
            return DEFAULT_JUDGE_MODEL
        return value

    @field_validator("anthropic_effort", mode="before")
    @classmethod
    def blank_effort_to_default(cls, value: object) -> object:
        # .env.example을 복사해 비워 두면 기본값(low). 오타는 Literal 검사에서 서버 시작 때 막힌다
        if isinstance(value, str) and not value.strip():
            return DEFAULT_CLAUDE_EFFORT
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
