package com.yoyak.guardian.repository;

import java.util.Optional;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

// device_user·user_consent는 기기 계정 담당(정종일) 엔티티가 생기기 전이라 읽기만 SQL로 한다.
// 엔티티가 나오면 그쪽 Repository로 바꾼다.
@Repository
@RequiredArgsConstructor
public class GuardianUserReader {

    private final JdbcClient jdbcClient;

    public Optional<String> findName(Long userId) {
        return jdbcClient.sql("SELECT name FROM device_user WHERE id = :id")
            .param("id", userId)
            .query(String.class)
            .optional();
    }

    // 가장 최근 GUARDIAN_SHARE 동의 행이 동의(true)인지
    public boolean hasAgreedGuardianShare(Long userId) {
        return jdbcClient.sql("""
                SELECT is_agreed FROM user_consent
                WHERE device_user_id = :id AND consent_type = 'GUARDIAN_SHARE'
                ORDER BY agreed_at DESC
                LIMIT 1
                """)
            .param("id", userId)
            .query(Boolean.class)
            .optional()
            .orElse(false);
    }
}
