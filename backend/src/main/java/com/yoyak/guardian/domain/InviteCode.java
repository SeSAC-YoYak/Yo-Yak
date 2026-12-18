package com.yoyak.guardian.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.OffsetDateTime;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

@Getter
@Entity
@Table(name = "invite_code")
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class InviteCode {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "owner_id", nullable = false)
    private Long ownerId;

    @Column(name = "code", nullable = false, unique = true, length = 8)
    private String code;

    @Column(name = "is_fixed", nullable = false)
    private boolean isFixed;

    @Column(name = "expires_at")
    private OffsetDateTime expiresAt;

    @Column(name = "revoked_at")
    private OffsetDateTime revokedAt;

    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    // GDN-02 새 코드 (고정 코드 아님, 만료 일시 있음)
    public static InviteCode issue(Long ownerId, String code, OffsetDateTime now, OffsetDateTime expiresAt) {
        InviteCode inviteCode = new InviteCode();
        inviteCode.ownerId = ownerId;
        inviteCode.code = code;
        inviteCode.isFixed = false;
        inviteCode.expiresAt = expiresAt;
        inviteCode.createdAt = now;
        return inviteCode;
    }

    // GDN-02 새 코드를 만들면 기존 코드는 폐기한다. 이미 연결된 보호자는 영향 없음
    public void revoke(OffsetDateTime now) {
        if (revokedAt == null) {
            revokedAt = now;
        }
    }

    // 폐기되지 않았고, 만료 일시가 없거나(고정 코드) 아직 지나지 않음
    public boolean isUsableAt(OffsetDateTime now) {
        return revokedAt == null && (expiresAt == null || expiresAt.isAfter(now));
    }
}
