import hmac
import logging
from typing import Annotated

from fastapi import Depends, Header, Request

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException, ErrorCode

logger = logging.getLogger(__name__)


def _reject(
    request: Request,
    reason: str,
    error_code: ErrorCode = ErrorCode.INTERNAL_KEY_INVALID,
    level: int = logging.WARNING,
) -> AppException:
    # 헤더 없음·키 다름은 같은 401 응답, 원인은 서버 로그에서만 구분한다.
    # 보낸 키·설정된 키 값은 어떤 형태로도(일부·길이 포함) 남기지 않는다.
    logger.log(
        level,
        "서버 간 인증 실패: reason=%s, method=%s, path=%s",
        reason,
        request.method,
        request.url.path,
    )
    return AppException(error_code)


async def verify_internal_api_key(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    x_internal_api_key: Annotated[
        str | None, Header(alias="X-Internal-Api-Key")
    ] = None,
) -> None:
    """서버 간 호출(backend → ai) 인증. 키가 없거나 다르면 401 INTERNAL_KEY_INVALID (12/11 결정).

    AI 서버에 INTERNAL_API_KEY가 설정되지 않았으면 서버 설정 오류로 보고
    500 INTERNAL_SERVER_ERROR로 모든 요청을 거부한다 (12/14 백엔드 협의). 인증을 건너뛰지 않는다.
    로그 reason: SERVER_KEY_NOT_CONFIGURED(서버 설정 누락) / HEADER_MISSING(헤더 없음) / KEY_MISMATCH(값 다름)
    """
    expected = settings.internal_api_key
    if expected is None:
        raise _reject(
            request,
            "SERVER_KEY_NOT_CONFIGURED",
            ErrorCode.INTERNAL_SERVER_ERROR,
            logging.ERROR,
        )

    if x_internal_api_key is None:
        raise _reject(request, "HEADER_MISSING")

    if not hmac.compare_digest(
        x_internal_api_key.encode("utf-8"),
        expected.get_secret_value().encode("utf-8"),
    ):
        raise _reject(request, "KEY_MISMATCH")


# 서버 간 라우터에 붙인다: APIRouter(prefix="/ai/v1", dependencies=[InternalApiKey])
InternalApiKey = Depends(verify_internal_api_key)
