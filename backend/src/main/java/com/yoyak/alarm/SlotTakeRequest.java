package com.yoyak.alarm;

import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;

import java.util.List;

public record SlotTakeRequest (
    Long alarmId,
    @NotNull
    Boolean mealTaken,
    @NotEmpty
    List<@NotNull Long> doseRecordIds
) {
}
