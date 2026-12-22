package com.yoyak.record;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

// REC-02 날짜 상세 기록. 식사 여부, 상담 내역, 보호자 알림 기록은 넣지 않는다
public record DayRecordResponse(
    LocalDate date,
    List<Slot> slots,
    List<Supplement> supplements
) {

    public record Slot(
        String slotType,
        OffsetDateTime scheduledAt,
        int medicationCount,
        int maxAlarmStep,
        List<Item> items
    ) {
    }

    // 처방약은 처방 이름 하나로 묶고, 일반의약품은 약마다 하나
    public record Item(String displayName, String doseStatus, OffsetDateTime takenAt, String checkedVia) {
    }

    // takenAt: 마지막으로 먹은 시각 (일부만 먹었어도 채움). takenCount/plannedCount: 그날 먹은 횟수/먹을 횟수
    public record Supplement(
        String displayName,
        String doseStatus,
        OffsetDateTime takenAt,
        int takenCount,
        int plannedCount
    ) {
    }
}
