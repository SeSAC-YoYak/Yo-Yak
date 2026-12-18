package com.yoyak.medication;

import jakarta.validation.Valid;
import jakarta.validation.constraints.*;

import java.math.BigDecimal;
import java.util.List;

public record MedicationItemRequest (
    @NotNull
    MedicationType medicationType,
    String itemSeq,
    @NotBlank @Size(max = 200)
    String displayName,
    @Size(max = 200)
    String recognizedName,
    Boolean isNameCorrected,
    @NotNull
    @Positive
    @Digits(integer = 4, fraction = 2)
    BigDecimal doseAmount,
    @NotBlank
    @Size(max = 20)
    String doseUnit,
    @Positive
    Integer dailyFrequency,
    @Positive
    Integer totalDays,
    @NotNull
    DurationType durationType,
    Integer customDays,
    SlotType firstDoseSlot,
    List<@Valid @NotNull ScheduleRequest> schedules
) {

    public List<ScheduleRequest> schedulesOrEmpty() {
        return schedules == null ? List.of() : schedules;
    }

}
