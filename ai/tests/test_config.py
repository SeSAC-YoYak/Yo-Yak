"""환경변수 설정 (pydantic-settings). OpenAI 키 없이도 앱이 떠야 한다."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AI_ENV_FILE, DEFAULT_JUDGE_MODEL, Settings
from app.main import create_app
from tests.conftest import make_settings


def test_defaults_without_any_env():
    settings = make_settings()

    assert settings.internal_api_key is None
    assert settings.openai_api_key is None
    assert settings.database_url is None
    assert settings.neo4j_uri == "bolt://localhost:7687"
    assert settings.neo4j_user == "neo4j"
    assert settings.openai_embedding_model == "text-embedding-3-large"
    assert settings.openai_embedding_dimensions == 1536


def test_reads_environment_variables(monkeypatch):
    monkeypatch.setenv("INTERNAL_API_KEY", "env-test-key")
    monkeypatch.setenv("OPENAI_EMBEDDING_DIMENSIONS", "1536")

    settings = make_settings()

    assert settings.internal_api_key is not None
    assert settings.internal_api_key.get_secret_value() == "env-test-key"


def test_blank_values_from_env_example_mean_not_set(monkeypatch):
    # .env.example을 그대로 복사하면 'INTERNAL_API_KEY=' 처럼 빈 값이 된다
    monkeypatch.setenv("INTERNAL_API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "   ")

    settings = make_settings()

    assert settings.internal_api_key is None
    assert settings.openai_api_key is None


def test_judge_model_defaults_match_experiments():
    # 위험 판정·근거 검증 비교 실험과 같은 값. 설정을 안 해도 동작이 바뀌지 않는다
    settings = make_settings()

    assert settings.openai_judge_model == DEFAULT_JUDGE_MODEL == "gpt-6-luna"
    assert settings.openai_judge_temperature == 0
    assert settings.openai_judge_reasoning_effort == "none"


def test_judge_settings_from_env(monkeypatch):
    monkeypatch.setenv("OPENAI_JUDGE_MODEL", "judge-test-model")
    monkeypatch.setenv("OPENAI_JUDGE_TEMPERATURE", "0.2")
    monkeypatch.setenv("OPENAI_JUDGE_REASONING_EFFORT", "low")

    settings = make_settings()

    assert settings.openai_judge_model == "judge-test-model"
    assert settings.openai_judge_temperature == 0.2
    assert settings.openai_judge_reasoning_effort == "low"


def test_blank_judge_temperature_means_not_sent(monkeypatch):
    # temperature를 받지 않는 모델로 바꿀 때 'OPENAI_JUDGE_TEMPERATURE='로 비운다
    monkeypatch.setenv("OPENAI_JUDGE_TEMPERATURE", "")

    assert make_settings().openai_judge_temperature is None


def test_blank_judge_reasoning_effort_means_not_sent(monkeypatch):
    # reasoning을 받지 않는 모델로 바꿀 때 'OPENAI_JUDGE_REASONING_EFFORT='로 비운다
    monkeypatch.setenv("OPENAI_JUDGE_REASONING_EFFORT", "")

    assert make_settings().openai_judge_reasoning_effort is None


def test_blank_judge_model_falls_back_to_default(monkeypatch):
    # 비우면 상담용 OPENAI_MODEL로 넘어가지 않고 기본 판정 모델을 쓴다
    monkeypatch.setenv("OPENAI_JUDGE_MODEL", " ")
    monkeypatch.setenv("OPENAI_MODEL", "chat-test-model")

    assert make_settings().openai_judge_model == DEFAULT_JUDGE_MODEL


def test_reads_ai_env_file(tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "INTERNAL_API_KEY=file-test-key\nNEO4J_URI=bolt://example:7687\n"
    )

    settings = Settings(_env_file=env_file)

    assert settings.internal_api_key.get_secret_value() == "file-test-key"
    assert settings.neo4j_uri == "bolt://example:7687"


def test_secrets_are_hidden_in_repr():
    settings = make_settings(
        internal_api_key="repr-test-key", openai_api_key="sk-test-dummy"
    )

    assert "repr-test-key" not in repr(settings)
    assert "sk-test-dummy" not in repr(settings)


def test_env_file_is_ai_folder_not_repo_root():
    assert AI_ENV_FILE.name == ".env"
    assert AI_ENV_FILE.parent.name == "ai"


def test_app_starts_without_openai_key(monkeypatch):
    # OpenAI 키가 없는 설정으로 앱을 만들고 문서 경로가 뜨는지 본다
    monkeypatch.setattr("app.main.get_settings", make_settings)

    client = TestClient(create_app())

    assert make_settings().openai_api_key is None
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200


def test_setup_logging_adds_single_formatted_handler():
    import logging

    from app.core.logging_config import setup_logging

    setup_logging()
    setup_logging()
    create_app()

    handlers = [
        h for h in logging.getLogger("app").handlers if getattr(h, "_yoyak", False)
    ]
    assert len(handlers) == 1
    assert "%(levelname)s" in handlers[0].formatter._fmt


def test_access_log_drops_query_string():
    import logging

    from app.core.logging_config import DropQueryStringFilter, setup_logging

    setup_logging()
    setup_logging()
    access_logger = logging.getLogger("uvicorn.access")
    filters = [f for f in access_logger.filters if isinstance(f, DropQueryStringFilter)]
    assert len(filters) == 1

    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", "/ai/v1/drugs/search?q=약이름", "1.1", 200),
        None,
    )
    filters[0].filter(record)

    assert record.getMessage() == '127.0.0.1:1 - "GET /ai/v1/drugs/search HTTP/1.1" 200'
