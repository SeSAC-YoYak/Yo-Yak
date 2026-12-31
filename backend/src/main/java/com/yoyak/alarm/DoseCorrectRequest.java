package com.yoyak.alarm;

import com.yoyak.record.DoseStatus;
import jakarta.validation.constraints.NotNull;

import java.time.OffsetDateTime;

public record DoseCorrectRequest (
    @NotNull
    DoseStatus result,
    OffsetDateTime takenAt
) {
}
