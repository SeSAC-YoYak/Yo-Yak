package com.yoyak.record;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.BDDMockito.given;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.SlotType;
import com.yoyak.record.RecordReader.SlotRecordRow;
import com.yoyak.record.RecordReader.SupplementRow;
import com.yoyak.record.RecordReader.SupplementTakeRow;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.junit.jupiter.MockitoSettings;
import org.mockito.quality.Strictness;

@ExtendWith(MockitoExtension.class)
@MockitoSettings(strictness = Strictness.LENIENT)
class RecordServiceTest {

    private static final Long USER_ID = 1L;
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    // 2026-12-16(수) 13:40
    private static final OffsetDateTime NOW = OffsetDateTime.of(2026, 12, 16, 13, 40, 0, 0, KST);

    @Mock
    private RecordReader recordReader;

    @InjectMocks
    private RecordService recordService;

    private final List<SlotRecordRow> rows = new ArrayList<>();
    private final List<SupplementRow> supplements = new ArrayList<>();
    private final List<SupplementTakeRow> takes = new ArrayList<>();
    private long nextSlotId = 100;

    @BeforeEach
    void setUp() {
        given(recordReader.findSlotRecords(anyLong(), any(), any())).willAnswer(invocation -> {
            LocalDate from = invocation.getArgument(1);
            LocalDate to = invocation.getArgument(2);
            return rows.stream()
                .filter(row -> !row.slotDate().isBefore(from) && !row.slotDate().isAfter(to))
                .toList();
        });
        given(recordReader.findSupplements(anyLong())).willAnswer(invocation -> List.copyOf(supplements));
        given(recordReader.findSupplementTakes(anyLong(), any(), any())).willAnswer(invocation -> {
            OffsetDateTime from = invocation.getArgument(1);
            OffsetDateTime to = invocation.getArgument(2);
            return takes.stream()
                .filter(take -> !take.takenAt().isBefore(from) && take.takenAt().isBefore(to))
                .toList();
        });
    }

    // ---- REC-01 ----

    @Test
    @DisplayName("날짜 색: 모두 먹음 / 일부 놓침 / 못 먹음 / 예정 없음")
    void dayStatuses() {
        LocalDate d1 = LocalDate.of(2026, 12, 1);
        add(d1, SlotType.BREAKFAST, "08:30", medication(1, DoseStatus.TAKEN));
        add(d1, SlotType.DINNER, "19:00", medication(2, DoseStatus.TAKEN));
        LocalDate d2 = LocalDate.of(2026, 12, 2);
        add(d2, SlotType.BREAKFAST, "08:30", medication(1, DoseStatus.TAKEN), medication(2, DoseStatus.MISSED));
        LocalDate d3 = LocalDate.of(2026, 12, 3);
        add(d3, SlotType.BREAKFAST, "08:30", medication(1, DoseStatus.NOT_TAKEN));

        MonthlyRecordResponse response = recordService.getMonthlyRecords(USER_ID, "2026-12", NOW);

        assertThat(response.month()).isEqualTo("2026-12");
        assertThat(statusOf(response, d1)).isEqualTo("ALL_TAKEN");
        assertThat(statusOf(response, d2)).isEqualTo("PARTIAL_MISSED");
        assertThat(statusOf(response, d3)).isEqualTo("NOT_TAKEN");
        assertThat(statusOf(response, LocalDate.of(2026, 12, 4))).isEqualTo("NO_RECORD");
    }

    @Test
    @DisplayName("이번 달은 오늘까지만 날짜를 넣고, 오늘은 예정 시각이 지난 회차만 본다")
    void currentMonthStopsAtTodayAndCountsElapsedOnly() {
        LocalDate today = NOW.toLocalDate();
        add(today, SlotType.BREAKFAST, "08:30", medication(1, DoseStatus.TAKEN));
        // 아직 안 온 저녁 회차는 색·복용률에 넣지 않는다
        add(today, SlotType.DINNER, "19:00", medication(1, DoseStatus.SCHEDULED));

        MonthlyRecordResponse response = recordService.getMonthlyRecords(USER_ID, null, NOW);

        assertThat(response.month()).isEqualTo("2026-12");
        assertThat(response.days()).hasSize(16);
        assertThat(response.days().get(15).date()).isEqualTo(today);
        assertThat(statusOf(response, today)).isEqualTo("ALL_TAKEN");
        assertThat(response.summary().medicationRate()).isEqualTo(1.0);
    }

    @Test
    @DisplayName("약 복용률은 회차 기준: 약을 하나라도 안 먹은 회차는 못 먹은 회차. 영양제는 섞지 않는다")
    void medicationRatePerSlot() {
        LocalDate d1 = LocalDate.of(2026, 12, 1);
        add(d1, SlotType.BREAKFAST, "08:30",
            medication(1, DoseStatus.TAKEN), medication(2, DoseStatus.TAKEN), medication(3, DoseStatus.MISSED),
            supplement(9, DoseStatus.MISSED));
        add(d1, SlotType.LUNCH, "12:30", medication(1, DoseStatus.TAKEN), supplement(9, DoseStatus.MISSED));
        add(d1, SlotType.DINNER, "19:00", medication(1, DoseStatus.TAKEN), medication(2, DoseStatus.TAKEN));

        MonthlyRecordResponse response = recordService.getMonthlyRecords(USER_ID, "2026-12", NOW);

        // 회차 3개 중 2개 (약 하나하나로 세면 5/6 = 0.83). 점심의 영양제 MISSED는 영향 없음
        assertThat(response.summary().medicationRate()).isEqualTo(0.67);
        assertThat(statusOf(response, d1)).isEqualTo("PARTIAL_MISSED");
    }

    @Test
    @DisplayName("영양제 복용률: 회차 없는 '먹었음' 기록 ÷ 먹는 기간의 날 수. 오늘은 먹은 것만 넣는다")
    void supplementRateFromTakes() {
        // 12/13부터 하루 1번. 12/13·14 먹음, 15 못 먹음, 오늘(16)은 아직 안 먹음
        supplements.add(new SupplementRow(9L, "오메가3", 1, LocalDate.of(2026, 12, 13), null));
        take(9, LocalDate.of(2026, 12, 13), "08:40");
        take(9, LocalDate.of(2026, 12, 14), "08:40");

        MonthlyRecordResponse response = recordService.getMonthlyRecords(USER_ID, "2026-12", NOW);

        assertThat(response.summary().supplementRate()).isEqualTo(0.67);
        // 영양제는 날짜 색에 넣지 않는다
        assertThat(statusOf(response, LocalDate.of(2026, 12, 14))).isEqualTo("NO_RECORD");

        // 오늘 먹으면 3/4가 아니라 예정·복용 둘 다 1 늘어서 3/4 = 0.75
        take(9, NOW.toLocalDate(), "09:00");
        assertThat(recordService.getMonthlyRecords(USER_ID, "2026-12", NOW).summary().supplementRate())
            .isEqualTo(0.75);
    }

    @Test
    @DisplayName("영양제를 그만둔 뒤의 날은 예정에 넣지 않고, 하루 두 번이면 두 개로 센다")
    void supplementPlanWindowAndFrequency() {
        supplements.add(new SupplementRow(9L, "칼슘", 2, LocalDate.of(2026, 12, 1), LocalDate.of(2026, 12, 2)));
        take(9, LocalDate.of(2026, 12, 1), "08:40");
        take(9, LocalDate.of(2026, 12, 1), "20:10");
        take(9, LocalDate.of(2026, 12, 2), "08:40");

        MonthlyRecordResponse response = recordService.getMonthlyRecords(USER_ID, "2026-12", NOW);

        // 12/1 2번 + 12/2 1번 = 4번 중 3번 (날짜 상세의 12/2 "1/2"와 같은 기준)
        assertThat(response.summary().supplementRate()).isEqualTo(0.75);
    }

    @Test
    @DisplayName("날짜 상세 영양제: 하루 2번 중 1번만 먹은 날은 MISSED에 먹은 횟수 1/2와 먹은 시각을 준다")
    void daySupplementPartiallyTaken() {
        supplements.add(new SupplementRow(9L, "칼슘", 2, LocalDate.of(2026, 12, 1), null));
        take(9, LocalDate.of(2026, 12, 2), "08:40");
        take(9, LocalDate.of(2026, 12, 3), "08:40");
        take(9, LocalDate.of(2026, 12, 3), "20:10");

        DayRecordResponse.Supplement partial = recordService.getDayRecord(USER_ID, "2026-12-02", NOW).supplements().get(0);
        assertThat(partial.doseStatus()).isEqualTo("MISSED");
        assertThat(partial.takenCount()).isEqualTo(1);
        assertThat(partial.plannedCount()).isEqualTo(2);
        assertThat(partial.takenAt()).isEqualTo(OffsetDateTime.of(2026, 12, 2, 8, 40, 0, 0, KST));

        DayRecordResponse.Supplement done = recordService.getDayRecord(USER_ID, "2026-12-03", NOW).supplements().get(0);
        assertThat(done.doseStatus()).isEqualTo("TAKEN");
        assertThat(done.takenCount()).isEqualTo(2);
        assertThat(done.takenAt()).isEqualTo(OffsetDateTime.of(2026, 12, 3, 20, 10, 0, 0, KST));

        // 오늘 1번 먹음: 아직 하루가 안 끝나서 SCHEDULED, 1/2
        take(9, NOW.toLocalDate(), "08:40");
        DayRecordResponse.Supplement today = recordService.getDayRecord(USER_ID, NOW.toLocalDate().toString(), NOW)
            .supplements().get(0);
        assertThat(today.doseStatus()).isEqualTo("SCHEDULED");
        assertThat(today.takenCount()).isEqualTo(1);
    }

    @Test
    @DisplayName("지난 예정이 없으면 복용률은 null")
    void rateIsNullWithoutElapsed() {
        MonthlyRecordResponse response = recordService.getMonthlyRecords(USER_ID, "2026-11", NOW);

        assertThat(response.days()).hasSize(30);
        assertThat(response.summary().medicationRate()).isNull();
        assertThat(response.summary().supplementRate()).isNull();
    }

    @Test
    @DisplayName("다음 달 이후는 날짜를 넣지 않고 DB도 읽지 않는다")
    void futureMonthIsEmpty() {
        MonthlyRecordResponse response = recordService.getMonthlyRecords(USER_ID, "2027-01", NOW);

        assertThat(response.days()).isEmpty();
        verify(recordReader, never()).findSlotRecords(anyLong(), any(), any());
    }

    @Test
    @DisplayName("month 형식이 틀리면 INVALID_INPUT")
    void invalidMonth() {
        assertThatThrownBy(() -> recordService.getMonthlyRecords(USER_ID, "2026-13", NOW))
            .isInstanceOf(BusinessException.class)
            .extracting("errorCode").isEqualTo(ErrorCode.INVALID_INPUT);
        assertThatThrownBy(() -> recordService.getMonthlyRecords(USER_ID, "202612", NOW))
            .isInstanceOf(BusinessException.class);
    }

    // ---- REC-02 ----

    @Test
    @DisplayName("날짜 상세: 회차마다 약 개수·알림 경과, 처방약은 처방 이름으로 묶는다")
    void dayRecordGroupsPrescription() {
        LocalDate date = LocalDate.of(2026, 12, 8);
        add(date, SlotType.LUNCH, "13:00", 2,
            prescribed(1, 50, "감기약", DoseStatus.TAKEN, "13:12", CheckedVia.CHECKLIST),
            prescribed(2, 50, "감기약", DoseStatus.TAKEN, "13:17", CheckedVia.CHECKLIST),
            medication(3, DoseStatus.MISSED));

        DayRecordResponse response = recordService.getDayRecord(USER_ID, "2026-12-08", NOW);

        assertThat(response.date()).isEqualTo(date);
        assertThat(response.slots()).hasSize(1);
        DayRecordResponse.Slot slot = response.slots().get(0);
        assertThat(slot.slotType()).isEqualTo("LUNCH");
        assertThat(slot.medicationCount()).isEqualTo(3);
        assertThat(slot.maxAlarmStep()).isEqualTo(2);
        assertThat(slot.items()).extracting(DayRecordResponse.Item::displayName)
            .containsExactly("감기약", "약3");
        DayRecordResponse.Item cold = slot.items().get(0);
        assertThat(cold.doseStatus()).isEqualTo("TAKEN");
        assertThat(cold.takenAt()).isEqualTo(OffsetDateTime.of(2026, 12, 8, 13, 17, 0, 0, KST));
        assertThat(cold.checkedVia()).isEqualTo("CHECKLIST");
        DayRecordResponse.Item missed = slot.items().get(1);
        assertThat(missed.doseStatus()).isEqualTo("MISSED");
        assertThat(missed.takenAt()).isNull();
        assertThat(missed.checkedVia()).isNull();
    }

    @Test
    @DisplayName("처방 묶음에 못 먹은 약이 섞이면 묶음은 미복용")
    void partialPrescriptionIsMissed() {
        LocalDate date = LocalDate.of(2026, 12, 8);
        add(date, SlotType.LUNCH, "13:00",
            prescribed(1, 50, "감기약", DoseStatus.TAKEN, "13:12", CheckedVia.CHECKLIST),
            prescribed(2, 50, "감기약", DoseStatus.MISSED, null, null));

        DayRecordResponse.Item item = recordService.getDayRecord(USER_ID, "2026-12-08", NOW).slots().get(0).items().get(0);

        assertThat(item.doseStatus()).isEqualTo("MISSED");
        assertThat(item.takenAt()).isNull();
    }

    @Test
    @DisplayName("날짜 상세 영양제: 먹음 TAKEN, 지난 날 못 먹음 MISSED, 시작 전 날은 안 나온다")
    void daySupplements() {
        supplements.add(new SupplementRow(9L, "오메가3", 1, LocalDate.of(2026, 12, 1), null));
        supplements.add(new SupplementRow(10L, "칼슘", 1, LocalDate.of(2026, 12, 1), null));
        supplements.add(new SupplementRow(11L, "새 비타민", 1, LocalDate.of(2026, 12, 10), null));
        take(9, LocalDate.of(2026, 12, 8), "08:40");

        DayRecordResponse response = recordService.getDayRecord(USER_ID, "2026-12-08", NOW);

        assertThat(response.slots()).isEmpty();
        assertThat(response.supplements()).extracting(DayRecordResponse.Supplement::displayName)
            .containsExactly("오메가3", "칼슘");
        assertThat(response.supplements().get(0).doseStatus()).isEqualTo("TAKEN");
        assertThat(response.supplements().get(0).takenAt())
            .isEqualTo(OffsetDateTime.of(2026, 12, 8, 8, 40, 0, 0, KST));
        assertThat(response.supplements().get(1).doseStatus()).isEqualTo("MISSED");
        assertThat(response.supplements().get(1).takenAt()).isNull();
        assertThat(response.supplements().get(1).takenCount()).isZero();

        // 오늘 아직 안 먹은 영양제는 SCHEDULED
        DayRecordResponse today = recordService.getDayRecord(USER_ID, "2026-12-16", NOW);
        assertThat(today.supplements()).extracting(DayRecordResponse.Supplement::doseStatus)
            .containsOnly("SCHEDULED");
    }

    @Test
    @DisplayName("시드 데이터 기록 방법(SEED)은 보이지 않는다")
    void seedCheckedViaHidden() {
        LocalDate date = LocalDate.of(2026, 12, 8);
        add(date, SlotType.BREAKFAST, "08:30",
            prescribed(1, null, null, DoseStatus.TAKEN, "08:40", CheckedVia.SEED));

        DayRecordResponse.Item item = recordService.getDayRecord(USER_ID, "2026-12-08", NOW).slots().get(0).items().get(0);

        assertThat(item.checkedVia()).isNull();
    }

    @Test
    @DisplayName("기록이 없으면 빈 배열, 날짜 형식이 틀리면 INVALID_INPUT")
    void emptyAndInvalidDate() {
        DayRecordResponse response = recordService.getDayRecord(USER_ID, "2026-12-08", NOW);
        assertThat(response.slots()).isEmpty();
        assertThat(response.supplements()).isEmpty();

        assertThatThrownBy(() -> recordService.getDayRecord(USER_ID, "2026-12-32", NOW))
            .isInstanceOf(BusinessException.class)
            .extracting("errorCode").isEqualTo(ErrorCode.INVALID_INPUT);
    }

    // ---- 도우미 ----

    private static String statusOf(MonthlyRecordResponse response, LocalDate date) {
        return response.days().stream()
            .filter(day -> day.date().equals(date))
            .findFirst()
            .orElseThrow()
            .status();
    }

    private void add(LocalDate date, SlotType slotType, String time, Dose... doses) {
        add(date, slotType, time, 1, doses);
    }

    private void add(LocalDate date, SlotType slotType, String time, int alarmStep, Dose... doses) {
        long slotId = nextSlotId++;
        OffsetDateTime scheduledAt = OffsetDateTime.of(date, LocalTime.parse(time), KST);
        for (Dose dose : doses) {
            OffsetDateTime takenAt = dose.takenTime() == null
                ? null
                : OffsetDateTime.of(date, LocalTime.parse(dose.takenTime()), KST);
            rows.add(new SlotRecordRow(
                slotId, date, slotType, scheduledAt, alarmStep,
                dose.medicationId(), dose.displayName(), dose.type(),
                dose.prescriptionId(), dose.prescriptionName(),
                dose.status(), takenAt, dose.checkedVia()));
        }
    }

    private void take(long medicationId, LocalDate date, String time) {
        takes.add(new SupplementTakeRow(medicationId, OffsetDateTime.of(date, LocalTime.parse(time), KST)));
    }

    private static Dose medication(long id, DoseStatus status) {
        String taken = status == DoseStatus.TAKEN ? "08:40" : null;
        CheckedVia via = status == DoseStatus.TAKEN ? CheckedVia.CHECKLIST : null;
        return new Dose(id, "약" + id + "(성분)", MedicationType.OTC, null, null, status, taken, via);
    }

    private static Dose supplement(long id, DoseStatus status) {
        return new Dose(id, "영양제" + id, MedicationType.SUPPLEMENT, null, null, status, null, null);
    }

    private static Dose prescribed(
        long id, Integer prescriptionId, String prescriptionName, DoseStatus status, String takenTime, CheckedVia via
    ) {
        return new Dose(id, "처방약" + id, MedicationType.PRESCRIPTION,
            prescriptionId == null ? null : prescriptionId.longValue(), prescriptionName, status, takenTime, via);
    }

    private record Dose(
        long medicationId,
        String displayName,
        MedicationType type,
        Long prescriptionId,
        String prescriptionName,
        DoseStatus status,
        String takenTime,
        CheckedVia checkedVia
    ) {
    }
}
