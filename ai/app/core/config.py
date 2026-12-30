from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# ai/.env (실행 위치와 상관없이 ai 폴더 기준). 루트 .env(docker compose용)와는 다른 파일이다.
AI_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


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
    openai_embedding_model: str = "text-embedding-3-large"
    # schema.sql doc_chunk.embedding VECTOR(1536)과 같아야 한다 (12/14 결정)
    openai_embedding_dimensions: int = 1536

    # Claude 호출 모듈 (GPT·Claude 비교 실험용, #156). 키·예산은 팀 확인 전
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str | None = None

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
