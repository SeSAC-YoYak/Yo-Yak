package com.yoyak.guardian.auth;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Component;

// TODO(임시): 기기 토큰 인증 공통 필터(정종일, 기기 계정·온보딩 API)가 나오면 이 클래스를 지우고
//  컨트롤러에서 공통 방식으로 현재 사용자 ID를 받는다.
@Component
@RequiredArgsConstructor
public class TempDeviceTokenResolver {

    private final JdbcClient jdbcClient;

    public Long resolveUserId(String deviceToken) {
        if (deviceToken == null || deviceToken.isBlank()) {
            throw new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID);
        }
        return jdbcClient.sql("SELECT id FROM device_user WHERE device_token_hash = :hash")
            .param("hash", sha256Hex(deviceToken))
            .query(Long.class)
            .optional()
            .orElseThrow(() -> new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID));
    }

    private static String sha256Hex(String value) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(digest);
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
