"""외부 의존 실패 예외 (DependencyUnavailableError)의 공통 처리."""

import pytest

from app.core.exceptions import AppException, DependencyUnavailableError, ErrorCode
from app.graph.adapters import base


def test_is_app_exception_with_ai_unavailable():
    exc = DependencyUnavailableError("openai")

    assert isinstance(exc, AppException)
    assert exc.error_code is ErrorCode.AI_UNAVAILABLE
    assert exc.message == ErrorCode.AI_UNAVAILABLE.message
    assert exc.dependency == "openai"


def test_old_import_path_is_same_class():
    # 다른 클래스가 되면 상담 서비스의 except가 공통 모듈의 예외를 잡지 못한다
    assert base.DependencyUnavailableError is DependencyUnavailableError


@pytest.mark.parametrize("dependency", ["openai", "search"])
def test_uncaught_error_is_503_common_format(client_factory, caplog, dependency):
    client = client_factory()

    @client.app.get("/test/dependency-unavailable")
    async def dependency_unavailable() -> None:
        raise DependencyUnavailableError(dependency)

    with caplog.at_level("ERROR"):
        response = client.get("/test/dependency-unavailable")

    assert response.status_code == 503
    assert response.json() == {
        "success": False,
        "data": None,
        "message": "잠시 후 다시 시도해 주세요.",
        "errorCode": "AI_UNAVAILABLE",
    }
    # 어떤 외부 의존이 실패했는지는 응답에 드러내지 않고, 500(처리되지 않은 오류)으로도 보지 않는다
    assert dependency not in response.text
    assert "처리되지 않은 오류" not in caplog.text
