package com.yoyak.common.response;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.yoyak.common.exception.ErrorCode;

public record ApiResponse<T> (
    boolean success,
    T data,
    String message,
    @JsonInclude(JsonInclude.Include.NON_NULL) String errorCode
) {
    public static <T> ApiResponse<T> success(T data, String message) {
        return new ApiResponse<>(true, data, message, null);
    }

    public static ApiResponse<Void> fail(ErrorCode errorCode) {
        return new ApiResponse<>(false, null, errorCode.getMessage(), errorCode.name());
    }

    // 주소 X, 서버 내부 오류
    public static ApiResponse<Void> fail(String message) {
        return new ApiResponse<>(false, null, message, null);
    }
}
