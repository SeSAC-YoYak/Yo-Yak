package com.yoyak.medication;

import jakarta.validation.constraints.NotNull;

public record ScheduleRequest (
    @NotNull
    TimingType timingType,
    @NotNull
    SlotType slotType,
    @NotNull
    Integer offsetMinutes
) {
}
