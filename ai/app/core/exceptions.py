import logging
import traceback
import uuid
from enum import Enum
from pathlib import PurePath
from typing import Self

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.schemas.common import ApiResponse

logger = logging.getLogger(__name__)

# 진단 로그에 남길 호출 위치 개수 (가장 안쪽부터)
MAX_TRACE_FRAMES = 8

# 정책정의서 8번 / 코드 컨벤션 5번 공통 실패 문구
RETRY_LATER_MESSAGE = "잠시 후 다시 시도해 주세요."


class StatusMessageEnum(Enum):
    """값이 (HTTP 상태, 안내 문구)인 Enum. 멤버가 없는 부모라 상속해서 쓴다.

    Enum은 값이 같은 멤버를 하나로 합친다. (503, 같은 문구)인 코드를 새로 추가해도
    다른 코드로 바뀌지 않도록 멤버마다 고유 번호를 값으로 쓴다.
    """

    status_code: int
    message: str

    def __new__(cls, status_code: int, message: str) -> Self:
        member = object.__new__(cls)
        member._value_ = len(cls.__members__) + 1
        member.status_code = status_code
        member.message = message
        return member


class ErrorCode(StatusMessageEnum):
    """AI 서버 errorCode (git-convention 8.1). 새 코드는 API 명세서 확인 후 추가한다."""

    # JPG·PNG가 아님, 10MB 초과, 장수 초과 (REG-01·REG-09, 메인 서버 ErrorCode와 같은 문구)
    INVALID_IMAGE = (400, "사진 파일(JPG, PNG)만 올릴 수 있어요.")
    INVALID_INPUT = (400, "입력 값을 확인해 주세요.")
    # 사진에서 약 이름을 하나도 읽지 못함 (REG-09)
    RECOGNITION_FAILED = (400, "약 이름을 읽지 못했어요. 이름으로 검색해 주세요.")
    # 사용자에게 보이지 않는다. 메인 서버가 AI_UNAVAILABLE로 바꿔 안내한다 (8.1).
    INTERNAL_KEY_INVALID = (401, RETRY_LATER_MESSAGE)
    # DB에 없는 약 (DRG-01·DRG-02, 문구는 정책정의서 8번 '의약품 DB에 없는 약')
    DRUG_NOT_FOUND = (
        404,
        "의약품 정보에서 찾지 못했어요. 약사에게 확인해 주세요.",
    )
    # 없는 경로·허용 안 된 메서드·서버 내부 오류 (12/14 백엔드 협의).
    # 약·일정이 없는 경우처럼 자원 단위 404는 각 API 명세의 errorCode를 쓴다.
    NOT_FOUND = (404, RETRY_LATER_MESSAGE)
    METHOD_NOT_ALLOWED = (405, RETRY_LATER_MESSAGE)
    INTERNAL_SERVER_ERROR = (500, RETRY_LATER_MESSAGE)
    AI_UNAVAILABLE = (503, RETRY_LATER_MESSAGE)


# 프레임워크가 내는 HTTP 오류(라우팅 단계)를 errorCode로 바꾼다
HTTP_STATUS_ERROR_CODES = {
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    500: ErrorCode.INTERNAL_SERVER_ERROR,
}


class AppException(Exception):
    """서비스·라우터에서 errorCode가 있는 실패를 낼 때 쓴다."""

    def __init__(self, error_code: ErrorCode, message: str | None = None) -> None:
        super().__init__(error_code.name)
        self.error_code = error_code
        self.message = message or error_code.message


class DependencyUnavailableError(AppException):
    """OpenAI·DB·Neo4j 같은 외부 의존 실패. 잡지 않으면 503 AI_UNAVAILABLE로 응답한다.

    대체 동작이 있는 기능은 서비스에서 이 예외를 잡아 처리한다.
    dependency에는 "openai", "search" 같은 고정된 이름만 넣는다.
    요청 값·접속 문자열·원래 예외 메시지는 넣지 않는다 (코드 컨벤션 8번).
    """

    def __init__(self, dependency: str) -> None:
        super().__init__(ErrorCode.AI_UNAVAILABLE)
        self.dependency = dependency


def _error_response(
    status_code: int,
    message: str,
    error_code: str | None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ApiResponse.fail(message=message, error_code=error_code)
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(by_alias=True),
        headers=headers,
    )


async def handle_app_exception(request: Request, exc: AppException) -> JSONResponse:
    return _error_response(exc.error_code.status_code, exc.message, exc.error_code.name)


async def handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # 어떤 값이 틀렸는지(요청 내용)는 응답·로그에 남기지 않는다 (코드 컨벤션 8번)
    code = ErrorCode.INVALID_INPUT
    return _error_response(code.status_code, code.message, code.name)


async def handle_http_exception(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    # 없는 경로(404)·허용 안 된 메서드(405) 등. 405의 Allow 헤더는 그대로 넘긴다.
    # 표에 없는 상태 코드는 정해진 errorCode가 없어 null로 둔다.
    code = HTTP_STATUS_ERROR_CODES.get(exc.status_code)
    return _error_response(
        exc.status_code,
        RETRY_LATER_MESSAGE,
        code.name if code else None,
        exc.headers,
    )


def _short_path(filename: str) -> str:
    # 내 PC 경로(사용자 이름 등)를 빼고 app/... 또는 패키지/... 형태로 줄인다
    parts = PurePath(filename).parts
    for anchor in ("app", "site-packages", "tests"):
        if anchor in parts:
            return "/".join(parts[parts.index(anchor) :])
    return PurePath(filename).name


def describe_exception(exc: BaseException) -> tuple[str, str]:
    """예외 종류와 발생 위치만 뽑는다. 예외 메시지·변수 값·소스 코드 줄은 넣지 않는다.

    예외 메시지에는 요청 값, DB 접속 문자열, 키가 섞일 수 있다 (코드 컨벤션 8번).
    """
    types = [type(exc).__name__]
    cause = exc.__cause__ or exc.__context__
    while cause is not None and len(types) < 5:
        types.append(type(cause).__name__)
        cause = cause.__cause__ or cause.__context__

    frames = traceback.extract_tb(exc.__traceback__)[-MAX_TRACE_FRAMES:]
    where = " <- ".join(
        f"{_short_path(f.filename)}:{f.lineno}:{f.name}" for f in reversed(frames)
    )
    return " <- ".join(types), where


class UnhandledErrorMiddleware:
    """처리되지 않은 예외를 500 공통 응답으로 바꾸고 안전한 진단 로그만 남긴다.

    FastAPI의 Exception 핸들러를 쓰면 Starlette가 응답 후 예외를 서버로 다시 던져
    uvicorn이 예외 메시지·소스 줄이 담긴 traceback을 그대로 찍는다. 여기서 먼저 잡아 막는다.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:  # noqa: BLE001 - 어떤 예외든 500 공통 응답으로 바꾼다
            error_id = uuid.uuid4().hex[:12]
            exc_types, where = describe_exception(exc)
            # 쿼리 문자열·요청 본문·헤더는 남기지 않는다
            logger.error(
                "처리되지 않은 오류: errorId=%s, method=%s, path=%s, type=%s, at=%s",
                error_id,
                scope.get("method"),
                scope.get("path"),
                exc_types,
                where,
            )
            if response_started:
                return
            code = ErrorCode.INTERNAL_SERVER_ERROR
            response = _error_response(code.status_code, code.message, code.name)
            await response(scope, receive, send)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppException, handle_app_exception)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.add_middleware(UnhandledErrorMiddleware)
