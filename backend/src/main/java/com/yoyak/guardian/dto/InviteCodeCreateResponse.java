package com.yoyak.guardian.dto;

import java.time.OffsetDateTime;

public record InviteCodeCreateResponse(
    String code,
    boolean isFixed,
    OffsetDateTime expiresAt
) {
}
