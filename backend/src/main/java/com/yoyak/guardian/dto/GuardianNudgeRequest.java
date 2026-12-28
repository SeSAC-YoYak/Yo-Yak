package com.yoyak.guardian.dto;

import jakarta.validation.constraints.NotNull;

// GDN-07 요청. slotId는 GDN-06 statusCard의 회차 ID
public record GuardianNudgeRequest(
    @NotNull Long slotId
) {
}
