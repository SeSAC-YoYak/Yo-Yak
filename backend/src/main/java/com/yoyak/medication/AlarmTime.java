package com.yoyak.medication;

import com.fasterxml.jackson.annotation.JsonFormat;

import java.time.LocalTime;

public record AlarmTime (
    SlotType slotType,
    @JsonFormat(pattern = "HH:mm")
    LocalTime alarmTime
) {
}
