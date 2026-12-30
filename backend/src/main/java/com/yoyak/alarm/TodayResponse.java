package com.yoyak.alarm;

import com.yoyak.medication.MedicationType;
import com.yoyak.medication.SlotType;
import com.yoyak.medication.TimingType;
import com.yoyak.record.DoseStatus;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

// TDY-01 응답
public record TodayResponse(
    LocalDate date,
    boolean hasMedication,
    int remainingCount,
    Progress progress,
    ActiveAlarm activeAlarm,
    List<PastMissed> pastMissed,
    List<Slot> slots,
    List<AsNeededMedication> asNeededMedications,
    List<EndedMedication> endedToday
) {

    public record Progress(Count medication, Count supplement) {
    }

    public record Count(int taken, int total) {
    }

    // alarmId는 [미룰게요]로 응답할 수 있는 알림이 있을 때만 있다
    public record ActiveAlarm(
        Long alarmId,
        Long slotId,
        SlotType slotType,
        OffsetDateTime scheduledAt,
        int alarmStep,
        OffsetDateTime nextAlarmAt,
        boolean canSnooze,
        SlotState slotState
    ) {
    }

    // 다음 알림 / 알림 중·미룸 / 미복용 기록됨
    public enum SlotState {
        UPCOMING,
        REMINDING,
        MISSED
    }

    public record PastMissed(
        Long doseRecordId,
        LocalDate slotDate,
        SlotType slotType,
        String displayName,
        DoseStatus doseStatus
    ) {
    }

    public record Slot(
        Long slotId,
        SlotType slotType,
        OffsetDateTime scheduledAt,
        List<Item> items
    ) {
    }

    // prescriptionName은 처방약만 있다. 화면에서 이 이름으로 묶는다
    public record Item(
        Long doseRecordId,
        Long medicationId,
        MedicationType medicationType,
        String displayName,
        String prescriptionName,
        BigDecimal doseAmount,
        String doseUnit,
        TimingType timingType,
        DoseStatus doseStatus
    ) {
    }

    public record AsNeededMedication(Long medicationId, String displayName, int takenTodayCount) {
    }

    public record EndedMedication(Long medicationId, String displayName) {
    }
}
