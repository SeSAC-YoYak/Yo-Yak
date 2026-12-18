package com.yoyak.guardian.dto;

import java.time.OffsetDateTime;

public record InviteCodeResponse(
    String code,
    boolean isFixed,
    OffsetDateTime expiresAt,
    boolean canShareWithGuardian
) {
}
