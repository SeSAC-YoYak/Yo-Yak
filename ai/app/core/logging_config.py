import logging

LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"


class DropQueryStringFilter(logging.Filter):
    """uvicorn 접근 로그('GET /path?q=... 200')에서 쿼리 문자열을 지운다.

    검색어 등 쿼리에 약 이름 같은 건강 정보가 들어갈 수 있다 (코드 컨벤션 8번).
    uvicorn.access 레코드의 args는 (client, method, path, http_version, status) 순서다.
    """

    _yoyak = True

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


def _install_access_log_filter() -> None:
    access_logger = logging.getLogger("uvicorn.access")
    if not any(getattr(f, "_yoyak", False) for f in access_logger.filters):
        access_logger.addFilter(DropQueryStringFilter())


def setup_logging(level: int = logging.INFO) -> None:
    """app.* 로거에 출력 형식을 붙인다. uvicorn은 자기 로거만 설정해서, 이게 없으면
    앱 로그가 시간·수준·모듈 없이 찍히고 INFO는 아예 안 나온다.

    루트 로거는 건드리지 않는다 (uvicorn·pytest 설정 유지). 여러 번 불려도 핸들러는 하나만 둔다.
    로그 내용 규칙은 코드 컨벤션 8번: 식별자와 처리 결과만, 건강 정보·요청 본문·키는 남기지 않는다.
    """
    app_logger = logging.getLogger("app")
    app_logger.setLevel(level)
    if not any(getattr(h, "_yoyak", False) for h in app_logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        handler._yoyak = True  # type: ignore[attr-defined]
        app_logger.addHandler(handler)
    _install_access_log_filter()
