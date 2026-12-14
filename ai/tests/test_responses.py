"""공통 응답 형식과 공통 예외 처리 (git-convention 6.2, 8.1)."""

from app.schemas.common import ApiResponse, CamelModel


class Sample(CamelModel):
    item_seq: str
    is_otc: bool


def test_success_body_is_camel_case_without_error_code():
    body = ApiResponse.ok(Sample(item_seq="1", is_otc=True), "정상이에요.").model_dump(
        by_alias=True
    )

    assert body == {
        "success": True,
        "data": {"itemSeq": "1", "isOtc": True},
        "message": "정상이에요.",
    }


def test_failure_body_always_has_data_null_and_error_code():
    body = ApiResponse.fail("입력 값을 확인해 주세요.", "INVALID_INPUT").model_dump(
        by_alias=True
    )

    assert body == {
        "success": False,
        "data": None,
        "message": "입력 값을 확인해 주세요.",
        "errorCode": "INVALID_INPUT",
    }


def test_validation_error_is_400_invalid_input(client_factory):
    response = client_factory().get("/test/validate", params={"count": "not-a-number"})

    assert response.status_code == 400
    assert response.json() == {
        "success": False,
        "data": None,
        "message": "입력 값을 확인해 주세요.",
        "errorCode": "INVALID_INPUT",
    }
    # 잘못 들어온 값을 응답에 되돌려 주지 않는다
    assert "not-a-number" not in response.text


def test_missing_required_param_is_400_invalid_input(client_factory):
    response = client_factory().get("/test/validate")

    assert response.status_code == 400
    assert response.json()["errorCode"] == "INVALID_INPUT"


def test_app_exception_uses_error_code_status_and_message(client_factory):
    response = client_factory().get("/test/ai-unavailable")

    assert response.status_code == 503
    assert response.json() == {
        "success": False,
        "data": None,
        "message": "잠시 후 다시 시도해 주세요.",
        "errorCode": "AI_UNAVAILABLE",
    }


def test_unknown_path_is_404_common_format(client_factory):
    response = client_factory().get("/no-such-path")

    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "data": None,
        "message": "잠시 후 다시 시도해 주세요.",
        "errorCode": "NOT_FOUND",
    }


def test_wrong_method_is_405_common_format(client_factory):
    response = client_factory().post("/test/validate")

    assert response.status_code == 405
    assert response.json() == {
        "success": False,
        "data": None,
        "message": "잠시 후 다시 시도해 주세요.",
        "errorCode": "METHOD_NOT_ALLOWED",
    }
    # 공통 형식으로 바꿔도 HTTP 규칙상 필요한 Allow 헤더(허용 메서드)는 유지돼야 한다
    assert response.headers["allow"] == "GET"


def test_health_405_keeps_allow_header(client_factory):
    response = client_factory().delete("/ai/v1/health")

    assert response.status_code == 405
    assert response.json()["errorCode"] == "METHOD_NOT_ALLOWED"
    assert response.headers["allow"] == "GET"


def test_unexpected_error_is_500_without_internal_detail(client_factory, caplog):
    with caplog.at_level("ERROR"):
        response = client_factory().get("/test/boom")

    assert response.status_code == 500
    assert response.json() == {
        "success": False,
        "data": None,
        "message": "잠시 후 다시 시도해 주세요.",
        "errorCode": "INTERNAL_SERVER_ERROR",
    }
    assert "secret-detail" not in response.text
    # 로그에는 경로와 예외 종류만 남고 예외 메시지는 남지 않는다
    assert "path=/test/boom, type=RuntimeError" in caplog.text
    assert "secret-detail" not in caplog.text


def test_unexpected_error_log_has_diagnostics_only(client_factory, caplog):
    with caplog.at_level("ERROR"):
        client_factory().get("/test/boom", params={"q": "query-secret"})

    record = next(r for r in caplog.records if "처리되지 않은 오류" in r.getMessage())
    text = record.getMessage()
    assert "errorId=" in text
    assert "method=GET" in text
    # 발생 위치: 파일:줄:함수 (내 PC 전체 경로가 아닌 tests/... 형태)
    assert "at=tests/conftest.py:" in text
    assert ":boom" in text
    # 예외 메시지, 쿼리 문자열, 소스 코드 줄, traceback은 남기지 않는다
    assert "secret-detail" not in text
    assert "query-secret" not in text
    assert "raise RuntimeError" not in text
    assert record.exc_info is None


def test_unexpected_error_is_not_reraised_to_server(client_factory):
    # Starlette 기본 동작이면 예외가 서버로 다시 던져져 uvicorn이 메시지가 담긴 traceback을 찍는다.
    # raise_server_exceptions=True에서 예외가 올라오지 않으면 서버까지 가지 않은 것이다.
    client = client_factory()
    client.raise_server_exceptions = True

    response = client.get("/test/boom")

    assert response.status_code == 500


def test_describe_exception_includes_cause_types_not_messages():
    from app.core.exceptions import describe_exception

    try:
        try:
            raise ValueError("inner-secret")
        except ValueError as inner:
            raise RuntimeError("outer-secret") from inner
    except RuntimeError as exc:
        types, where = describe_exception(exc)

    assert types == "RuntimeError <- ValueError"
    assert "test_describe_exception_includes_cause_types_not_messages" in where
    assert "secret" not in types + where


def test_error_codes_with_same_status_and_message_stay_distinct():
    from app.core.exceptions import ErrorCode, StatusMessageEnum

    # 같은 (상태, 문구)를 가진 코드가 하나로 합쳐지지 않는지: 실제 클래스와 같은 방식으로 확인
    class Sample(StatusMessageEnum):
        A = (503, "같은 문구")
        B = (503, "같은 문구")

    assert Sample.A is not Sample.B
    assert Sample.B.name == "B"
    assert (Sample.B.status_code, Sample.B.message) == (503, "같은 문구")

    assert ErrorCode.INTERNAL_KEY_INVALID.status_code == 401
    assert ErrorCode.AI_UNAVAILABLE.status_code == 503
    assert ErrorCode.INVALID_INPUT.message == "입력 값을 확인해 주세요."


def test_other_http_status_has_null_error_code(client_factory):
    # 404·405·500 외의 프레임워크 HTTP 오류는 정해진 errorCode가 없어 null
    from fastapi import HTTPException

    client = client_factory()

    @client.app.get("/test/teapot")
    async def teapot() -> None:
        raise HTTPException(status_code=418)

    response = client.get("/test/teapot")

    assert response.status_code == 418
    assert response.json()["errorCode"] is None
    assert response.json()["success"] is False


def test_unhandled_error_logs_at_error_with_code(client_factory, caplog):
    with caplog.at_level("ERROR"):
        response = client_factory().get("/test/boom")

    assert response.json()["errorCode"] == "INTERNAL_SERVER_ERROR"
    assert any(r.levelname == "ERROR" for r in caplog.records)
