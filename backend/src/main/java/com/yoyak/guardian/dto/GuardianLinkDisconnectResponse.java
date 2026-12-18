package com.yoyak.guardian.dto;

import com.yoyak.guardian.domain.GuardianLinkStatus;
import java.time.OffsetDateTime;

public record GuardianLinkDisconnectResponse(
    Long linkId,
    GuardianLinkStatus linkStatus,
    OffsetDateTime disconnectedAt
) {
}
