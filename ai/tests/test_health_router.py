"""SYS-01 GET /ai/v1/health 응답 형식·상태 코드·인증 없음."""

from app.routers.health import get_health_service
from app.schemas.health import ComponentStatus, HealthComponents, HealthData, KeyStatus
from app.services.health_service import HealthService
from tests.conftest import make_settings

URL = "/ai/v1/health"


class FakeHealthService:
    def __init__(self, postgres, neo4j, openai_key=KeyStatus.MISSING):
        self.data = HealthData(
            status=ComponentStatus.UP
            if postgres == neo4j == ComponentStatus.UP
            else ComponentStatus.DOWN,
            components=HealthComponents(
                postgres=postgres, neo4j=neo4j, openai_key=openai_key
            ),
            version="0.1.0",
        )

    async def check(self) -> HealthData:
        return self.data


def client_with(client_factory, service, **factory_kwargs):
    client = client_factory(**factory_kwargs)
    client.app.dependency_overrides[get_health_service] = lambda: service
    return client


def test_all_up_returns_200_spec_body(client_factory):
    service = FakeHealthService(
        ComponentStatus.UP, ComponentStatus.UP, KeyStatus.CONFIGURED
    )

    response = client_with(client_factory, service).get(URL)

    assert response.status_code == 200
    # SYS-01 명세의 Response Body와 같은 모양
    assert response.json() == {
        "success": True,
        "message": "정상이에요.",
        "data": {
            "status": "UP",
            "components": {"postgres": "UP", "neo4j": "UP", "openaiKey": "CONFIGURED"},
            "version": "0.1.0",
        },
    }


def test_openai_key_missing_still_200(client_factory):
    service = FakeHealthService(
        ComponentStatus.UP, ComponentStatus.UP, KeyStatus.MISSING
    )

    response = client_with(client_factory, service).get(URL)

    assert response.status_code == 200
    assert response.json()["data"]["components"]["openaiKey"] == "MISSING"


def test_postgres_down_returns_503_with_components(client_factory):
    service = FakeHealthService(ComponentStatus.DOWN, ComponentStatus.UP)

    response = client_with(client_factory, service).get(URL)

    assert response.status_code == 503
    assert response.json() == {
        "success": False,
        "message": "잠시 후 다시 시도해 주세요.",
        "errorCode": "AI_UNAVAILABLE",
        "data": {
            "status": "DOWN",
            "components": {"postgres": "DOWN", "neo4j": "UP", "openaiKey": "MISSING"},
            "version": "0.1.0",
        },
    }


def test_neo4j_down_returns_503(client_factory):
    service = FakeHealthService(ComponentStatus.UP, ComponentStatus.DOWN)

    response = client_with(client_factory, service).get(URL)

    assert response.status_code == 503
    assert response.json()["data"]["components"]["neo4j"] == "DOWN"


def test_no_internal_key_needed_even_when_server_key_unset(client_factory):
    # SYS-01은 인증 불필요. 서버 간 키가 없어도 401이 나면 안 된다.
    service = FakeHealthService(ComponentStatus.UP, ComponentStatus.UP)

    response = client_with(client_factory, service, internal_api_key=None).get(URL)

    assert response.status_code == 200


def test_real_failure_body_has_no_connection_details(client_factory):
    # 실제 HealthService + 닫힌 포트 설정. 응답에 주소·계정·비밀번호·키·예외 내용이 없어야 한다.
    settings = make_settings(
        database_url="postgresql://leakuser:leak-pg-pw@127.0.0.1:1/leakdb",
        neo4j_uri="bolt://127.0.0.1:1",
        neo4j_user="leak-neo-user",
        neo4j_password="leak-neo-pw",
        openai_api_key="sk-leak-check",
    )
    service = HealthService(settings, timeout_seconds=1.0)

    response = client_with(client_factory, service).get(URL)

    assert response.status_code == 503
    body = response.json()
    assert body["data"]["components"] == {
        "postgres": "DOWN",
        "neo4j": "DOWN",
        "openaiKey": "CONFIGURED",
    }
    for secret in (
        "leakuser",
        "leak-pg-pw",
        "leakdb",
        "127.0.0.1",
        "leak-neo-user",
        "leak-neo-pw",
        "sk-leak-check",
        "Error",
        "Exception",
    ):
        assert secret not in response.text


def test_health_is_listed_in_openapi(client_factory):
    spec = client_factory().get("/openapi.json").json()

    operation = spec["paths"][URL]["get"]
    assert "200" in operation["responses"]
    assert "503" in operation["responses"]
    # 인증 헤더 파라미터가 없어야 한다
    assert all(
        p["name"] != "X-Internal-Api-Key" for p in operation.get("parameters", [])
    )
