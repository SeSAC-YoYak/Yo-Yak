package com.yoyak.record;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.record.RecordReader.SlotRecordRow;
import com.yoyak.record.RecordReader.SupplementRow;
import com.yoyak.record.RecordReader.SupplementTakeRow;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.YearMonth;
import java.time.ZoneId;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// REC-01·02 본인의 복용 기록 (SCR-050 캘린더, SCR-051 날짜 상세).
// 계산 기준 (정책정의서 6번, 12/9 결정): 시간이 지난 회차(예정 시각이 지난 회차)만 색과 복용률에 넣는다.
// 날짜 색은 약(처방약·일반의약품) 기준이고, 영양제 복용률은 따로 계산한다.
// 약 복용률은 회차 기준이다 (보호자 주간 복용률 GDN-06과 같은 단위, PR #70 리뷰).
// 영양제는 회차가 없어서, 예정 = 먹는 기간의 날마다 하루 횟수, 복용 = 그날 '먹었음' 기록 수로 센다.
// 하루 2번 중 1번만 먹은 날은 복용률에 1/2로 들어가고, 날짜 상세에도 "1/2"로 보이도록 횟수를 같이 준다 (PR #70 리뷰).
// 오늘은 하루가 끝나지 않았으므로 먹은 만큼만 예정에 넣는다 (안 먹었다고 복용률이 내려가지 않게).
@Service
@RequiredArgsConstructor
public class RecordService {

    private static final ZoneId KST = ZoneId.of("Asia/Seoul");

    private final RecordReader recordReader;

    // REC-01
    @Transactional(readOnly = true)
    public MonthlyRecordResponse getMonthlyRecords(Long deviceUserId, String rawMonth) {
        return getMonthlyRecords(deviceUserId, rawMonth, OffsetDateTime.now(KST));
    }

    MonthlyRecordResponse getMonthlyRecords(Long deviceUserId, String rawMonth, OffsetDateTime now) {
        LocalDate today = now.atZoneSameInstant(KST).toLocalDate();
        YearMonth month = parseMonth(rawMonth, today);
        LocalDate first = month.atDay(1);
        // 오늘 이후 날짜는 넣지 않는다
        LocalDate last = month.atEndOfMonth().isAfter(today) ? today : month.atEndOfMonth();
        if (last.isBefore(first)) {
            return new MonthlyRecordResponse(month.toString(), new MonthlyRecordResponse.Summary(null, null), List.of());
        }

        List<SlotRecordRow> medications = recordReader.findSlotRecords(deviceUserId, first, last).stream()
            .filter(row -> !row.isSupplement() && row.isElapsed(now))
            .toList();
        Map<LocalDate, List<SlotRecordRow>> medicationsByDate = medications.stream()
            .collect(Collectors.groupingBy(SlotRecordRow::slotDate));

        List<MonthlyRecordResponse.Day> days = new ArrayList<>();
        for (LocalDate date = first; !date.isAfter(last); date = date.plusDays(1)) {
            days.add(new MonthlyRecordResponse.Day(date, dayStatus(medicationsByDate.getOrDefault(date, List.of()))));
        }
        return new MonthlyRecordResponse(
            month.toString(),
            new MonthlyRecordResponse.Summary(rate(medications), supplementRate(deviceUserId, first, last, today)),
            days);
    }

    // REC-02
    @Transactional(readOnly = true)
    public DayRecordResponse getDayRecord(Long deviceUserId, String rawDate) {
        return getDayRecord(deviceUserId, rawDate, OffsetDateTime.now(KST));
    }

    DayRecordResponse getDayRecord(Long deviceUserId, String rawDate, OffsetDateTime now) {
        LocalDate date = parseDate(rawDate);
        LocalDate today = now.atZoneSameInstant(KST).toLocalDate();
        List<SlotRecordRow> rows = recordReader.findSlotRecords(deviceUserId, date, date);

        Map<Long, List<SlotRecordRow>> medicationsBySlot = rows.stream()
            .filter(row -> !row.isSupplement())
            .collect(Collectors.groupingBy(SlotRecordRow::slotId, LinkedHashMap::new, Collectors.toList()));
        List<DayRecordResponse.Slot> slots = medicationsBySlot.values().stream()
            .map(RecordService::toSlot)
            .sorted(Comparator.comparing(DayRecordResponse.Slot::scheduledAt))
            .toList();

        return new DayRecordResponse(date, slots, daySupplements(deviceUserId, date, today));
    }

    // ---- 영양제 ----

    private Double supplementRate(Long deviceUserId, LocalDate first, LocalDate last, LocalDate today) {
        List<SupplementRow> supplements = recordReader.findSupplements(deviceUserId);
        if (supplements.isEmpty()) {
            return null;
        }
        Map<Long, Map<LocalDate, Long>> takeCounts = recordReader
            .findSupplementTakes(deviceUserId, startOf(first), startOf(last.plusDays(1))).stream()
            .collect(Collectors.groupingBy(
                SupplementTakeRow::medicationId,
                Collectors.groupingBy(take -> toKstDate(take.takenAt()), Collectors.counting())));

        long planned = 0;
        long taken = 0;
        for (SupplementRow supplement : supplements) {
            Map<LocalDate, Long> counts = takeCounts.getOrDefault(supplement.medicationId(), Map.of());
            for (LocalDate date = first; !date.isAfter(last); date = date.plusDays(1)) {
                if (!supplement.isPlannedOn(date)) {
                    continue;
                }
                long took = Math.min(counts.getOrDefault(date, 0L), supplement.dailyFrequency());
                planned += date.isBefore(today) ? supplement.dailyFrequency() : took;
                taken += took;
            }
        }
        return ratio(taken, planned);
    }

    // 그날 먹을 영양제마다 하나: 다 먹음 TAKEN / 지난 날 못 먹음 MISSED / 오늘·앞날 아직 SCHEDULED.
    // 일부만 먹었으면(하루 2번 중 1번) 상태는 MISSED·SCHEDULED 그대로, 먹은 횟수와 마지막 복용 시각을 같이 준다
    private List<DayRecordResponse.Supplement> daySupplements(Long deviceUserId, LocalDate date, LocalDate today) {
        Map<Long, List<SupplementTakeRow>> takes = recordReader
            .findSupplementTakes(deviceUserId, startOf(date), startOf(date.plusDays(1))).stream()
            .collect(Collectors.groupingBy(SupplementTakeRow::medicationId));

        List<DayRecordResponse.Supplement> result = new ArrayList<>();
        for (SupplementRow supplement : recordReader.findSupplements(deviceUserId)) {
            List<SupplementTakeRow> took = takes.getOrDefault(supplement.medicationId(), List.of());
            boolean planned = supplement.isPlannedOn(date);
            if (!planned && took.isEmpty()) {
                continue;
            }
            int needed = planned ? supplement.dailyFrequency() : 1;
            int takenCount = Math.min(took.size(), needed);
            OffsetDateTime lastTakenAt = took.isEmpty() ? null : toKst(took.get(took.size() - 1).takenAt());
            DoseStatus status = takenCount >= needed ? DoseStatus.TAKEN
                : date.isBefore(today) ? DoseStatus.MISSED : DoseStatus.SCHEDULED;
            result.add(new DayRecordResponse.Supplement(
                supplement.displayName(), status.name(), lastTakenAt, takenCount, needed));
        }
        return result;
    }

    // ---- 캘린더 ----

    // 지난 예정 약이 모두 TAKEN / 일부만 / 하나도 없음 / 지난 예정 없음
    static String dayStatus(List<SlotRecordRow> elapsedMedications) {
        if (elapsedMedications.isEmpty()) {
            return "NO_RECORD";
        }
        long taken = elapsedMedications.stream().filter(row -> row.doseStatus() == DoseStatus.TAKEN).count();
        if (taken == elapsedMedications.size()) {
            return "ALL_TAKEN";
        }
        return taken == 0 ? "NOT_TAKEN" : "PARTIAL_MISSED";
    }

    // 복용률 = 약을 모두 먹은 회차 ÷ 시간이 지난 회차 (회차 기준, 보호자 주간 복용률 GDN-06과 같은 단위).
    // 한 회차에 약이 여러 개면 하나라도 안 먹은 회차는 먹지 않은 회차로 센다. 소수 둘째 자리까지
    static Double rate(List<SlotRecordRow> elapsed) {
        if (elapsed.isEmpty()) {
            return null;
        }
        Map<Long, List<SlotRecordRow>> bySlot = elapsed.stream()
            .collect(Collectors.groupingBy(SlotRecordRow::slotId));
        long taken = bySlot.values().stream()
            .filter(rows -> rows.stream().allMatch(row -> row.doseStatus() == DoseStatus.TAKEN))
            .count();
        return ratio(taken, bySlot.size());
    }

    // 소수 둘째 자리까지. 예정이 없으면 null
    private static Double ratio(long taken, long planned) {
        return planned == 0 ? null : Math.round((double) taken / planned * 100) / 100.0;
    }

    // ---- 날짜 상세 ----

    private static DayRecordResponse.Slot toSlot(List<SlotRecordRow> records) {
        SlotRecordRow first = records.get(0);
        return new DayRecordResponse.Slot(
            first.slotType().name(),
            toKst(first.scheduledAt()),
            records.size(),
            first.alarmStep(),
            toItems(records));
    }

    // 처방약은 처방 이름으로 묶고(예: "감기약"), 일반의약품은 약마다 하나
    static List<DayRecordResponse.Item> toItems(List<SlotRecordRow> records) {
        Map<String, List<SlotRecordRow>> groups = new LinkedHashMap<>();
        for (SlotRecordRow record : records) {
            String key = record.prescriptionId() != null
                ? "RX:" + record.prescriptionId()
                : "MED:" + record.medicationId();
            groups.computeIfAbsent(key, ignored -> new ArrayList<>()).add(record);
        }
        return groups.values().stream().map(RecordService::toItem).toList();
    }

    private static DayRecordResponse.Item toItem(List<SlotRecordRow> group) {
        SlotRecordRow first = group.get(0);
        String displayName = first.prescriptionName() != null ? first.prescriptionName() : shortName(first.displayName());
        DoseStatus status = groupStatus(group);
        if (status != DoseStatus.TAKEN) {
            return new DayRecordResponse.Item(displayName, status.name(), null, null);
        }
        // 묶음을 다 먹었으면 마지막으로 먹은 시각과 그때의 기록 방법
        SlotRecordRow lastTaken = group.stream()
            .filter(row -> row.takenAt() != null)
            .max(Comparator.comparing(SlotRecordRow::takenAt))
            .orElse(first);
        return new DayRecordResponse.Item(
            displayName, status.name(), toKst(lastTaken.takenAt()), checkedVia(lastTaken.checkedVia()));
    }

    // 묶음 상태: 모두 TAKEN이면 TAKEN. 아니면 알림 중 → 예정 → 미복용 → 못 먹음 순서로 하나
    static DoseStatus groupStatus(List<SlotRecordRow> group) {
        List<DoseStatus> statuses = group.stream().map(SlotRecordRow::doseStatus).toList();
        if (statuses.stream().allMatch(DoseStatus.TAKEN::equals)) {
            return DoseStatus.TAKEN;
        }
        for (DoseStatus status : List.of(DoseStatus.REMINDING, DoseStatus.SCHEDULED, DoseStatus.MISSED)) {
            if (statuses.contains(status)) {
                return status;
            }
        }
        return DoseStatus.NOT_TAKEN;
    }

    // SEED(시드 데이터)는 기록 방법을 보이지 않는다
    private static String checkedVia(CheckedVia checkedVia) {
        return checkedVia == null || checkedVia == CheckedVia.SEED ? null : checkedVia.name();
    }

    // 허가 이름 뒤의 괄호(성분명)를 뺀다. 예: "노바스크정5밀리그람(암로디핀베실산염)" → "노바스크정5밀리그람"
    private static String shortName(String displayName) {
        int bracket = displayName.indexOf('(');
        return bracket > 0 ? displayName.substring(0, bracket).trim() : displayName;
    }

    // ---- 입력 ----

    private static YearMonth parseMonth(String rawMonth, LocalDate today) {
        if (rawMonth == null || rawMonth.isBlank()) {
            return YearMonth.from(today);
        }
        try {
            return YearMonth.parse(rawMonth);
        } catch (DateTimeParseException e) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
    }

    private static LocalDate parseDate(String rawDate) {
        try {
            return LocalDate.parse(rawDate);
        } catch (DateTimeParseException e) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
    }

    private static OffsetDateTime startOf(LocalDate date) {
        return date.atStartOfDay(KST).toOffsetDateTime();
    }

    private static LocalDate toKstDate(OffsetDateTime time) {
        return time.atZoneSameInstant(KST).toLocalDate();
    }

    private static OffsetDateTime toKst(OffsetDateTime time) {
        return time == null ? null : time.atZoneSameInstant(KST).toOffsetDateTime();
    }
}
