from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    SerializerFunctionWrapHandler,
    model_serializer,
)
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """요청·응답 DTO 공통 부모. 파이썬은 snake_case, JSON은 camelCase (코드 컨벤션 4번)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ApiResponse[T](CamelModel):
    """메인 서버·AI 서버 공통 응답 (git-convention 6.2).

    성공: {"success": true, "data": {...}, "message": "..."}
    실패: {"success": false, "data": null, "message": "...", "errorCode": "..."}
    """

    success: bool
    data: T | None = None
    message: str
    error_code: str | None = None

    @model_serializer(mode="wrap")
    def drop_error_code_on_success(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        # 성공 응답 예시에는 errorCode가 없다. 실패 응답에는 null이어도 항상 넣는다.
        body = handler(self)
        if self.success:
            body.pop("errorCode", None)
            body.pop("error_code", None)
        return body

    @classmethod
    def ok(cls, data: T, message: str) -> "ApiResponse[T]":
        return cls(success=True, data=data, message=message)

    @classmethod
    def fail(cls, message: str, error_code: str | None) -> "ApiResponse[None]":
        return ApiResponse[None](
            success=False, data=None, message=message, error_code=error_code
        )
