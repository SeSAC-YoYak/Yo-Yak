package com.yoyak.alarm;

import com.yoyak.medication.MedicationType;
import com.yoyak.medication.SlotType;
import com.yoyak.medication.TimingType;
import com.yoyak.record.DoseStatus;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.List;

public record SlotDetailResponse (
    Long slotId,
    SlotType slotType,
    OffsetDateTime scheduledAt,
    int alarmStep,
    boolean hasAfterMeal,
    boolean hasBeforeMeal,
    List<Group> groups
){
    public record Group (
        MedicationType groupType,
        Long prescriptionId,
        String prescriptionName,
        List<Item> items
    ) {
    }

    public record Item(
        Long doseRecordId,
        String displayName,
        BigDecimal doseAmount,
        String doseUnit,
        TimingType timingType,
        DoseStatus doseStatus
    ) {
    }
}

