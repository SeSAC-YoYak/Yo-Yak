package com.yoyak.guardian.dto;

import java.time.OffsetDateTime;

// GDN-07 응답
public record GuardianNudgeResponse(
    Long alarmId,
    OffsetDateTime deliverAt
) {
}
