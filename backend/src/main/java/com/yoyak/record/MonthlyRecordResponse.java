package com.yoyak.record;

import java.time.LocalDate;
import java.util.List;

// REC-01 월간 복용 기록
public record MonthlyRecordResponse(
    String month,
    Summary summary,
    List<Day> days
) {

    // 복용률 0~1. 지난 예정이 없으면 null
    public record Summary(Double medicationRate, Double supplementRate) {
    }

    // status: ALL_TAKEN / PARTIAL_MISSED / NOT_TAKEN / NO_RECORD
    public record Day(LocalDate date, String status) {
    }
}
