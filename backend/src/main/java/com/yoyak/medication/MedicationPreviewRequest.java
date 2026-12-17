package com.yoyak.medication;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;

import java.util.List;

public record MedicationPreviewRequest(
    Long targetUserId,
    List<@Valid @NotNull ScheduleRequest> schedules,
    @NotNull DurationType durationType,
    Integer customDays,
    SlotType firstDoseSlot
) {

    public List<ScheduleRequest> schedulesOrEmpty() {
        return schedules == null ? List.of() : schedules;
    }
}
