package com.yoyak.guardian.dto;

import java.time.OffsetDateTime;

public record GuardianLinkCreateResponse(
    Long linkId,
    Patient patient,
    OffsetDateTime connectedAt
) {
    public record Patient(String name) {
    }
}
