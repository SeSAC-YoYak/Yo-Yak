"""서버 간 인증 (X-Internal-Api-Key).

헤더 없음·키 다름: 401 INTERNAL_KEY_INVALID (12/11 결정)
AI 서버에 키 미설정: 500 INTERNAL_SERVER_ERROR, 우회 없음 (12/14 백엔드 협의)
"""

import pytest

from tests.conftest import TEST_INTERNAL_KEY

HEADER = "X-Internal-Api-Key"


def assert_rejected(response) -> None:
    assert response.status_code == 401
    assert response.json() == {
        "success": False,
        "data": None,
        "message": "잠시 후 다시 시도해 주세요.",
        "errorCode": "INTERNAL_KEY_INVALID",
    }


def assert_server_misconfigured(response) -> None:
    assert response.status_code == 500
    assert response.json() == {
        "success": False,
        "data": None,
        "message": "잠시 후 다시 시도해 주세요.",
        "errorCode": "INTERNAL_SERVER_ERROR",
    }


def test_valid_key_passes(client_factory):
    response = client_factory().get(
        "/test/internal", headers={HEADER: TEST_INTERNAL_KEY}
    )

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": {"itemSeq": "200000001"},
        "message": "정상이에요.",
    }


@pytest.mark.parametrize(
    "sent_key",
    ["wrong-key", TEST_INTERNAL_KEY + "x", TEST_INTERNAL_KEY.upper(), "", " "],
)
def test_wrong_key_rejected(client_factory, sent_key):
    response = client_factory().get("/test/internal", headers={HEADER: sent_key})

    assert_rejected(response)


def test_missing_header_rejected(client_factory):
    response = client_factory().get("/test/internal")

    assert_rejected(response)


def test_server_key_not_configured_rejects_even_without_header(client_factory):
    # 서버에 INTERNAL_API_KEY가 없을 때 '검사 생략'으로 통과되면 안 된다
    response = client_factory(internal_api_key=None).get("/test/internal")

    assert_server_misconfigured(response)


@pytest.mark.parametrize("sent_key", [TEST_INTERNAL_KEY, "", "None", "null"])
def test_server_key_not_configured_rejects_any_header(client_factory, sent_key):
    response = client_factory(internal_api_key=None).get(
        "/test/internal", headers={HEADER: sent_key}
    )

    assert_server_misconfigured(response)


@pytest.mark.parametrize(
    ("server_key", "headers", "reason", "status", "error_code"),
    [
        (
            None,
            {HEADER: "probe-value"},
            "SERVER_KEY_NOT_CONFIGURED",
            500,
            "INTERNAL_SERVER_ERROR",
        ),
        (TEST_INTERNAL_KEY, {}, "HEADER_MISSING", 401, "INTERNAL_KEY_INVALID"),
        (
            TEST_INTERNAL_KEY,
            {HEADER: "probe-value"},
            "KEY_MISMATCH",
            401,
            "INTERNAL_KEY_INVALID",
        ),
    ],
)
def test_failure_reason_is_logged_without_key_values(
    client_factory, caplog, server_key, headers, reason, status, error_code
):
    with caplog.at_level("WARNING"):
        response = client_factory(internal_api_key=server_key).get(
            "/test/internal?token=query-value", headers=headers
        )

    # 헤더 없음·키 다름은 같은 응답이고, 원인은 로그에서만 구분한다
    assert response.status_code == status
    assert response.json()["errorCode"] == error_code
    assert (
        f"서버 간 인증 실패: reason={reason}, method=GET, path=/test/internal"
        in caplog.text
    )
    assert "probe-value" not in caplog.text
    assert TEST_INTERNAL_KEY not in caplog.text
    assert "query-value" not in caplog.text


def test_success_is_not_logged_as_failure(client_factory, caplog):
    with caplog.at_level("WARNING"):
        client_factory().get("/test/internal", headers={HEADER: TEST_INTERNAL_KEY})

    assert "서버 간 인증 실패" not in caplog.text


def test_rejection_does_not_echo_sent_key(client_factory):
    response = client_factory().get(
        "/test/internal", headers={HEADER: "leak-check-value"}
    )

    assert "leak-check-value" not in response.text
    assert TEST_INTERNAL_KEY not in response.text


def test_server_key_not_configured_is_logged_as_error(client_factory, caplog):
    with caplog.at_level("WARNING"):
        client_factory(internal_api_key=None).get("/test/internal")

    records = [
        r for r in caplog.records if "SERVER_KEY_NOT_CONFIGURED" in r.getMessage()
    ]
    assert records and records[0].levelname == "ERROR"
