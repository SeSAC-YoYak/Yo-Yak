package com.yoyak.medication;

import java.time.LocalDate;
import java.time.temporal.ChronoUnit;

// 약 서랍(DRW-01)·약 상세(DRW-02)의 남은 기간과 총 일수.
// 화면은 남은 기간 막대를 (총 일수 - 남은 기간) / 총 일수로 그리므로 둘은 같은 기준(날짜)으로 센다
final class MedicationPeriod {

    private MedicationPeriod() {
    }

    // 끝나는 날이 있는 약인지. CONTINUOUS·AS_NEEDED는 끝나는 날이 없다
    static boolean hasEnd(Medication medication) {
        return medication.getEndDate() != null
            && medication.getDurationType() != DurationType.CONTINUOUS
            && medication.getDurationType() != DurationType.AS_NEEDED;
    }

    // D-n: 오늘부터 끝나는 날까지. 오늘 끝나면 0.
    // 끝나는 날이 없거나, 이미 끝났거나(끝나는 날 < 오늘), 복용 중이 아닌 약(COMPLETED·STOPPED)은 null.
    // 화면은 0을 "오늘까지"로 보여 주므로, 끝난 약에 0을 주면 오늘까지 먹는 약처럼 보인다 (DRW-02 상세)
    static Integer remainingDays(Medication medication, LocalDate today) {
        if (!hasEnd(medication)
            || medication.getMedicationStatus() != MedicationStatus.ACTIVE
            || medication.getEndDate().isBefore(today)) {
            return null;
        }
        return (int) ChronoUnit.DAYS.between(today, medication.getEndDate());
    }

    // 시작일부터 끝나는 날까지 일수 (양 끝 포함). 약봉투에 적힌 투약 일수(total_days)와는 다를 수 있다
    static Integer totalDays(Medication medication) {
        if (!hasEnd(medication)) {
            return null;
        }
        return (int) ChronoUnit.DAYS.between(medication.getStartDate(), medication.getEndDate()) + 1;
    }
}
