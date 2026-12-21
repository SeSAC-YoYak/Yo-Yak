package com.yoyak.guardian.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.BDDMockito.given;
import static org.mockito.BDDMockito.willAnswer;
import static org.mockito.Mockito.mock;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.domain.GuardianLinkStatus;
import com.yoyak.guardian.dto.GuardianDashboardResponse;
import com.yoyak.guardian.dto.GuardianDayRecordResponse;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.guardian.repository.GuardianRecordReader;
import com.yoyak.guardian.repository.GuardianRecordReader.MedicationRow;
import com.yoyak.guardian.repository.GuardianRecordReader.SlotRecordRow;
import com.yoyak.health.AllergyType;
import com.yoyak.health.Disease;
import com.yoyak.health.DiseaseRepository;
import com.yoyak.health.UserAllergy;
import com.yoyak.health.UserAllergyRepository;
import com.yoyak.health.UserDisease;
import com.yoyak.health.UserDiseaseRepository;
import com.yoyak.health.UserSurgeryRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.SlotType;
import com.yoyak.record.CheckedVia;
import com.yoyak.record.DoseStatus;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.junit.jupiter.MockitoSettings;
import org.mockito.quality.Strictness;

@ExtendWith(MockitoExtension.class)
@MockitoSettings(strictness = Strictness.LENIENT)
class GuardianDashboardServiceTest {

    private static final Long PATIENT_ID = 1L;
    private static final Long GUARDIAN_ID = 2L;
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    // 2026-12-16(수) 13:40. 이번 주는 12/13(일) ~ 12/19(토)
    private static final OffsetDateTime NOW = OffsetDateTime.of(2026, 12, 16, 13, 40, 0, 0, KST);
    private static final LocalDate SUN = LocalDate.of(2026, 12, 13);
    private static final LocalDate MON = LocalDate.of(2026, 12, 14);
    private static final LocalDate WED = LocalDate.of(2026, 12, 16);

    @Mock
    private GuardianLinkRepository guardianLinkRepository;
    @Mock
    private GuardianRecordReader guardianRecordReader;
    @Mock
    private DeviceUserRepository deviceUserRepository;
    @Mock
    private UserAllergyRepository userAllergyRepository;
    @Mock
    private UserDiseaseRepository userDiseaseRepository;
    @Mock
    private UserSurgeryRepository userSurgeryRepository;
    @Mock
    private DiseaseRepository diseaseRepository;

    private GuardianDashboardService service;
    private long nextSlotId = 100;

    @BeforeEach
    void setUp() {
        service = new GuardianDashboardService(guardianLinkRepository, guardianRecordReader, deviceUserRepository,
            userAllergyRepository, userDiseaseRepository, userSurgeryRepository, diseaseRepository);

        given(guardianLinkRepository.findByGuardianIdAndLinkStatus(GUARDIAN_ID, GuardianLinkStatus.CONNECTED))
            .willReturn(Optional.of(GuardianLink.connect(PATIENT_ID, GUARDIAN_ID, 10L, NOW)));
        DeviceUser patient = mock(DeviceUser.class);
        given(patient.getName()).willReturn("김순자");
        given(patient.getPhone()).willReturn("010-0000-1234");
        given(deviceUserRepository.findById(PATIENT_ID)).willReturn(Optional.of(patient));
        given(guardianRecordReader.findActiveMedications(PATIENT_ID)).willReturn(List.of());
        given(guardianRecordReader.findLastNudgedAt(anyLong())).willReturn(Optional.empty());
    }

    // 한 회차의 약 기록들. statuses 하나당 처방약 하나 (혈압·당뇨약)
    private List<SlotRecordRow> slot(LocalDate date, String slotType, String time, String... statuses) {
        long slotId = nextSlotId++;
        OffsetDateTime scheduledAt = OffsetDateTime.of(date, LocalTime.parse(time), KST);
        List<SlotRecordRow> rows = new ArrayList<>();
        String[] names = {"노바스크정5밀리그람(암로디핀베실산염)", "리피토정10밀리그램(아토르바스타틴칼슘삼수화물)"};
        for (int i = 0; i < statuses.length; i++) {
            boolean taken = statuses[i].equals("TAKEN");
            rows.add(new SlotRecordRow(slotId, date, SlotType.valueOf(slotType), scheduledAt, taken ? 1 : 4, null, (long) i + 1,
                names[i], "혈압·당뇨약", DoseStatus.valueOf(statuses[i]), taken ? scheduledAt.plusMinutes(11) : null,
                taken ? CheckedVia.CHECKLIST : null));
        }
        return rows;
    }

    private void givenWeek(List<List<SlotRecordRow>> slots) {
        List<SlotRecordRow> rows = slots.stream().flatMap(List::stream).toList();
        willAnswer(invocation -> {
            LocalDate from = invocation.getArgument(1);
            LocalDate to = invocation.getArgument(2);
            return rows.stream().filter(row -> !row.slotDate().isBefore(from) && !row.slotDate().isAfter(to)).toList();
        }).given(guardianRecordReader).findSlotRecords(any(), any(), any());
    }

    @Test
    @DisplayName("보호자로 연결되지 않았으면 GUARDIAN_NOT_CONNECTED")
    void notConnected() {
        given(guardianLinkRepository.findByGuardianIdAndLinkStatus(GUARDIAN_ID, GuardianLinkStatus.CONNECTED))
            .willReturn(Optional.empty());

        assertErrorCode(() -> service.getDashboard(GUARDIAN_ID, NOW), ErrorCode.GUARDIAN_NOT_CONNECTED);
        assertErrorCode(() -> service.getDayRecord(GUARDIAN_ID, "2026-12-14", NOW), ErrorCode.GUARDIAN_NOT_CONNECTED);
    }

    @Test
    @DisplayName("주간 복용률은 시간이 지난 회차만 넣고, 일~토 7칸을 준다")
    void weeklyAdherence() {
        givenWeek(List.of(
            slot(SUN, "BREAKFAST", "08:30", "TAKEN", "TAKEN"),
            slot(SUN, "DINNER", "19:00", "TAKEN", "TAKEN"),
            slot(MON, "DINNER", "19:00", "MISSED", "TAKEN"),
            slot(WED, "BREAKFAST", "08:30", "TAKEN", "TAKEN"),
            slot(WED, "LUNCH", "13:00", "REMINDING"),
            slot(WED, "DINNER", "19:00", "SCHEDULED")));

        GuardianDashboardResponse.WeeklyAdherence week = service.getDashboard(GUARDIAN_ID, NOW).weeklyAdherence();

        assertThat(week.weekStart()).isEqualTo(SUN);
        assertThat(week.weekEnd()).isEqualTo(LocalDate.of(2026, 12, 19));
        // 복용 3 (일 2, 수 1) ÷ 지난 회차 5 (일 2, 월 1, 수 2)
        assertThat(week.taken()).isEqualTo(3);
        assertThat(week.total()).isEqualTo(5);
        assertThat(week.rate()).isEqualTo(0.6);
        assertThat(week.days()).hasSize(7);
        assertThat(week.days()).extracting(GuardianDashboardResponse.Day::dayOfWeek)
            .containsExactly("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT");

        GuardianDashboardResponse.Day monday = week.days().get(1);
        assertThat(monday.hasMissed()).isTrue();
        assertThat(monday.taken()).isZero();
        GuardianDashboardResponse.Day wednesday = week.days().get(3);
        assertThat(wednesday.isToday()).isTrue();
        assertThat(wednesday.scheduled()).isEqualTo(3);
        assertThat(wednesday.elapsed()).isEqualTo(2);
        assertThat(week.days().get(4).isFuture()).isTrue();
    }

    @Test
    @DisplayName("지난 회차가 없으면 복용률은 null")
    void weeklyAdherenceEmpty() {
        givenWeek(List.of());

        GuardianDashboardResponse response = service.getDashboard(GUARDIAN_ID, NOW);

        assertThat(response.weeklyAdherence().rate()).isNull();
        assertThat(response.statusCard().status()).isEqualTo("NONE");
        assertThat(response.statusCard().canNudge()).isFalse();
    }

    @Test
    @DisplayName("알림 중 회차가 30분이 지나면 UNCHECKED_30M, 남은 약과 [알림 한 번 더]를 준다")
    void statusCardUnchecked() {
        List<SlotRecordRow> lunch = slot(WED, "LUNCH", "13:00", "TAKEN", "REMINDING");
        givenWeek(List.of(lunch));
        OffsetDateTime nudgedAt = NOW.minusMinutes(3);
        given(guardianRecordReader.findLastNudgedAt(lunch.get(0).slotId())).willReturn(Optional.of(nudgedAt));

        GuardianDashboardResponse.StatusCard card = service.getDashboard(GUARDIAN_ID, NOW).statusCard();

        assertThat(card.status()).isEqualTo("UNCHECKED_30M");
        assertThat(card.slotType()).isEqualTo("LUNCH");
        assertThat(card.uncheckedMedications()).containsExactly("혈압·당뇨약 (리피토정10밀리그램)");
        assertThat(card.canNudge()).isTrue();
        assertThat(card.lastNudgedAt()).isEqualTo(nudgedAt);
        assertThat(card.scheduledAt().getOffset()).isEqualTo(KST);
    }

    @Test
    @DisplayName("알림 중 30분 전은 CHECKING, 미복용은 MISSED, 남은 알림은 NEXT_ALARM, 다 드시면 TAKEN")
    void statusCardOthers() {
        givenWeek(List.of(slot(WED, "LUNCH", "13:30", "REMINDING")));
        assertThat(service.getDashboard(GUARDIAN_ID, NOW).statusCard().status()).isEqualTo("CHECKING");
        assertThat(service.getDashboard(GUARDIAN_ID, NOW).statusCard().canNudge()).isFalse();

        givenWeek(List.of(slot(WED, "BREAKFAST", "08:30", "MISSED"), slot(WED, "DINNER", "19:00", "SCHEDULED")));
        assertThat(service.getDashboard(GUARDIAN_ID, NOW).statusCard().status()).isEqualTo("MISSED");

        givenWeek(List.of(slot(WED, "BREAKFAST", "08:30", "TAKEN"), slot(WED, "DINNER", "19:00", "SCHEDULED")));
        GuardianDashboardResponse.StatusCard next = service.getDashboard(GUARDIAN_ID, NOW).statusCard();
        assertThat(next.status()).isEqualTo("NEXT_ALARM");
        assertThat(next.slotType()).isEqualTo("DINNER");
        assertThat(next.uncheckedMedications()).isEmpty();

        givenWeek(List.of(slot(WED, "BREAKFAST", "08:30", "TAKEN")));
        assertThat(service.getDashboard(GUARDIAN_ID, NOW).statusCard().status()).isEqualTo("TAKEN");
    }

    @Test
    @DisplayName("날짜 상세: 회차별 상태·약 이름(처방 이름 묶음)·이전·다음 날을 준다")
    void dayRecord() {
        List<SlotRecordRow> breakfast = slot(MON, "BREAKFAST", "08:30", "TAKEN", "TAKEN");
        List<SlotRecordRow> dinner = slot(MON, "DINNER", "19:00", "MISSED", "TAKEN");
        givenWeek(List.of(breakfast, dinner));

        GuardianDayRecordResponse record = service.getDayRecord(GUARDIAN_ID, "2026-12-14", NOW);

        assertThat(record.patient().name()).isEqualTo("김순자");
        assertThat(record.dayOfWeek()).isEqualTo("MON");
        assertThat(record.isToday()).isFalse();
        assertThat(record.prevDate()).isEqualTo(SUN);
        assertThat(record.nextDate()).isEqualTo(LocalDate.of(2026, 12, 15));
        assertThat(record.summary()).isEqualTo(new GuardianDayRecordResponse.Summary(1, 2, 2, 0));

        GuardianDayRecordResponse.Slot first = record.slots().get(0);
        assertThat(first.status()).isEqualTo("TAKEN");
        assertThat(first.medications()).containsExactly("혈압·당뇨약 (노바스크정5밀리그람 · 리피토정10밀리그램)");
        assertThat(first.takenAt()).isEqualTo(OffsetDateTime.of(MON, LocalTime.of(8, 41), KST));
        assertThat(first.recordedVia()).isEqualTo("ALARM");
        GuardianDayRecordResponse.Slot second = record.slots().get(1);
        assertThat(second.status()).isEqualTo("MISSED");
        assertThat(second.takenAt()).isNull();
        assertThat(second.recordedVia()).isNull();
    }

    @Test
    @DisplayName("미복용 처리 뒤 정정해서 드셨으면 takenAfterMissed, 기록 방법은 CORRECTION")
    void dayRecordTakenAfterMissed() {
        OffsetDateTime scheduledAt = OffsetDateTime.of(MON, LocalTime.of(19, 0), KST);
        givenWeek(List.of(List.of(new SlotRecordRow(500L, MON, SlotType.DINNER, scheduledAt, 4, scheduledAt.plusMinutes(75),
            1L, "베아제정", null, DoseStatus.TAKEN, scheduledAt.plusHours(3), CheckedVia.PAST_CARD))));

        GuardianDayRecordResponse.Slot slot = service.getDayRecord(GUARDIAN_ID, "2026-12-14", NOW).slots().get(0);

        assertThat(slot.takenAfterMissed()).isTrue();
        assertThat(slot.recordedVia()).isEqualTo("CORRECTION");
        assertThat(slot.medications()).containsExactly("베아제정");
    }

    @Test
    @DisplayName("오늘 날짜 상세는 남은 알림 회차 수를 준다. 일요일은 prevDate, 토요일은 nextDate가 null")
    void dayRecordTodayAndEdges() {
        givenWeek(List.of(slot(WED, "BREAKFAST", "08:30", "TAKEN"), slot(WED, "LUNCH", "13:00", "REMINDING"),
            slot(WED, "DINNER", "19:00", "SCHEDULED")));

        GuardianDayRecordResponse today = service.getDayRecord(GUARDIAN_ID, "2026-12-16", NOW);
        assertThat(today.isToday()).isTrue();
        assertThat(today.summary()).isEqualTo(new GuardianDayRecordResponse.Summary(1, 2, 3, 2));

        assertThat(service.getDayRecord(GUARDIAN_ID, "2026-12-13", NOW).prevDate()).isNull();
        GuardianDayRecordResponse saturday = service.getDayRecord(GUARDIAN_ID, "2026-12-19", NOW);
        assertThat(saturday.nextDate()).isNull();
        assertThat(saturday.isFuture()).isTrue();
    }

    @Test
    @DisplayName("이번 주가 아닌 날짜나 날짜 형식 오류는 INVALID_INPUT")
    void dayRecordInvalidDate() {
        assertErrorCode(() -> service.getDayRecord(GUARDIAN_ID, "2026-12-12", NOW), ErrorCode.INVALID_INPUT);
        assertErrorCode(() -> service.getDayRecord(GUARDIAN_ID, "2026-12-20", NOW), ErrorCode.INVALID_INPUT);
        assertErrorCode(() -> service.getDayRecord(GUARDIAN_ID, "12-14", NOW), ErrorCode.INVALID_INPUT);
    }

    @Test
    @DisplayName("건강 정보는 알레르기(약·음식)·질환 이름·수술 이력, 약 목록은 복용 문구와 대신 등록 여부를 준다")
    void healthAndMedications() {
        givenWeek(List.of());
        UserAllergy drug = mock(UserAllergy.class);
        given(drug.getAllergyType()).willReturn(AllergyType.DRUG);
        given(drug.getInputName()).willReturn("페니실린");
        UserAllergy food = mock(UserAllergy.class);
        given(food.getAllergyType()).willReturn(AllergyType.FOOD);
        given(food.getInputName()).willReturn("굴");
        given(userAllergyRepository.findAllByDeviceUserId(PATIENT_ID)).willReturn(List.of(drug, food));
        UserDisease disease = mock(UserDisease.class);
        given(disease.getDiseaseCode()).willReturn("HYPERTENSION");
        given(userDiseaseRepository.findAllByDeviceUserId(PATIENT_ID)).willReturn(List.of(disease));
        Disease hypertension = mock(Disease.class);
        given(hypertension.getCode()).willReturn("HYPERTENSION");
        given(hypertension.getName()).willReturn("고혈압");
        given(diseaseRepository.findAllById(List.of("HYPERTENSION"))).willReturn(List.of(hypertension));
        given(guardianRecordReader.findActiveMedications(PATIENT_ID)).willReturn(List.of(
            new MedicationRow(1L, "다이아벡스정500밀리그램", MedicationType.PRESCRIPTION, "혈압·당뇨약", new BigDecimal("1.00"), "정", 2,
                DurationType.CONTINUOUS, PATIENT_ID),
            new MedicationRow(4L, "베아제정", MedicationType.OTC, null, new BigDecimal("0.50"), "정", null, DurationType.AS_NEEDED, GUARDIAN_ID)));

        GuardianDashboardResponse response = service.getDashboard(GUARDIAN_ID, NOW);

        assertThat(response.patient().phone()).isEqualTo("010-0000-1234");
        assertThat(response.health().drugAllergies()).containsExactly("페니실린");
        assertThat(response.health().foodAllergies()).containsExactly("굴");
        assertThat(response.health().diseases()).containsExactly("고혈압");
        assertThat(response.medications()).extracting(GuardianDashboardResponse.Medication::doseText)
            .containsExactly("1회 1정 · 하루 2번", "1회 0.5정 · 필요할 때");
        assertThat(response.medications()).extracting(GuardianDashboardResponse.Medication::isRegisteredByGuardian)
            .containsExactly(false, true);
    }

    private static void assertErrorCode(Runnable action, ErrorCode errorCode) {
        assertThatThrownBy(action::run)
            .isInstanceOf(BusinessException.class)
            .extracting(e -> ((BusinessException) e).getErrorCode())
            .isEqualTo(errorCode);
    }
}
