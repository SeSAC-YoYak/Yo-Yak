package com.yoyak.alarm;

import static org.hamcrest.Matchers.hasSize;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationSchedule;
import com.yoyak.medication.MedicationScheduleRepository;
import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.Prescription;
import com.yoyak.medication.PrescriptionRepository;
import com.yoyak.medication.RegistrationChannel;
import com.yoyak.medication.SlotType;
import com.yoyak.medication.TimingType;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import jakarta.persistence.EntityManager;
import jakarta.servlet.Filter;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// 복용 체크 API. 식사 시간은 아침 8:00, 점심 12:30, 저녁 18:30, 취침 22:00
@SpringBootTest
@Transactional
class SlotApiTest {

    private static final String PATIENT_TOKEN = "slot-api-patient-token";
    private static final String OTHER_TOKEN = "slot-api-other-token";
    // 로컬 시드: 노바스크정(ETC), 타이레놀정500(OTC), 영양제
    private static final String ETC_ITEM_SEQ = "200610660";
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final String SUPPLEMENT_REPORT_NO = "200400200023967";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @Autowired
    private PrescriptionRepository prescriptionRepository;

    @Autowired
    private MedicationRepository medicationRepository;

    @Autowired
    private MedicationScheduleRepository medicationScheduleRepository;

    @Autowired
    private DoseSlotRepository doseSlotRepository;

    @Autowired
    private DoseRecordRepository doseRecordRepository;

    @Autowired
    private EntityManager entityManager;

    private MockMvc mockMvc;
    private DeviceUser patient;
    private Prescription coldMedicine;
    private DoseSlot lunch;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        patient = saveUser(PATIENT_TOKEN);
        saveUser(OTHER_TOKEN);
        coldMedicine = savePrescription("감기약");
        lunch = saveSlot(SlotType.LUNCH, at(13, 0));
    }

    @Test
    @DisplayName("SLT-01 처방약은 처방 이름으로 묶고, 일반의약품·영양제는 종류별로 돌려준다")
    void groups() throws Exception {
        addRecord(lunch, supplement("오메가3"), TimingType.AFTER_MEAL, SlotType.LUNCH, 30);
        addRecord(lunch, otc("타이레놀"), TimingType.AFTER_MEAL, SlotType.LUNCH, 30);
        DoseRecord first = addRecord(lunch, prescribed(coldMedicine, "감기약A"), TimingType.AFTER_MEAL, SlotType.LUNCH, 30);
        addRecord(lunch, prescribed(coldMedicine, "감기약B"), TimingType.AFTER_MEAL, SlotType.LUNCH, 30);
        addRecord(lunch, prescribed(savePrescription("혈압약"), "혈압약A"), TimingType.AFTER_MEAL, SlotType.LUNCH, 30);

        getSlot(PATIENT_TOKEN, lunch.getId())
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.slotId").value(lunch.getId()))
            .andExpect(jsonPath("$.data.slotType").value("LUNCH"))
            .andExpect(jsonPath("$.data.scheduledAt").value("2026-12-21T13:00:00+09:00"))
            .andExpect(jsonPath("$.data.alarmStep").value(0))
            .andExpect(jsonPath("$.data.hasAfterMeal").value(true))
            .andExpect(jsonPath("$.data.hasBeforeMeal").value(false))
            .andExpect(jsonPath("$.data.groups", hasSize(4)))
            .andExpect(jsonPath("$.data.groups[0].groupType").value("PRESCRIPTION"))
            .andExpect(jsonPath("$.data.groups[0].prescriptionId").value(coldMedicine.getId()))
            .andExpect(jsonPath("$.data.groups[0].prescriptionName").value("감기약"))
            .andExpect(jsonPath("$.data.groups[0].items", hasSize(2)))
            .andExpect(jsonPath("$.data.groups[0].items[0].doseRecordId").value(first.getId()))
            .andExpect(jsonPath("$.data.groups[0].items[0].displayName").value("감기약A"))
            .andExpect(jsonPath("$.data.groups[0].items[0].doseAmount").value(1.0))
            .andExpect(jsonPath("$.data.groups[0].items[0].doseUnit").value("정"))
            .andExpect(jsonPath("$.data.groups[0].items[0].timingType").value("AFTER_MEAL"))
            .andExpect(jsonPath("$.data.groups[0].items[0].doseStatus").value("SCHEDULED"))
            .andExpect(jsonPath("$.data.groups[1].prescriptionName").value("혈압약"))
            .andExpect(jsonPath("$.data.groups[2].groupType").value("OTC"))
            .andExpect(jsonPath("$.data.groups[3].groupType").value("SUPPLEMENT"));
    }

    @Test
    @DisplayName("SLT-01 식전 약만 있으면 hasBeforeMeal만 true")
    void beforeMeal() throws Exception {
        DoseSlot beforeLunch = saveSlot(SlotType.LUNCH, at(12, 0));
        addRecord(beforeLunch, otc("식전약"), TimingType.BEFORE_MEAL, SlotType.LUNCH, 30);

        getSlot(PATIENT_TOKEN, beforeLunch.getId())
            .andExpect(jsonPath("$.data.hasAfterMeal").value(false))
            .andExpect(jsonPath("$.data.hasBeforeMeal").value(true));
    }

    @Test
    @DisplayName("SLT-01 시각이 같아 합쳐진 회차에서도 약마다 자기 복용 시점이 나온다")
    void mergedSlot() throws Exception {
        // 취침 시간을 19:00으로 바꾸면 저녁 식후 30분(19:00)과 취침 전 약이 한 회차가 된다
        patient.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(12, 30), LocalTime.of(18, 30), LocalTime.of(19, 0));
        DoseSlot dinner = saveSlot(SlotType.DINNER, at(19, 0));
        addRecord(dinner, otc("저녁약"), TimingType.AFTER_MEAL, SlotType.DINNER, 30);
        addRecord(dinner, otc("취침약"), TimingType.BEDTIME, SlotType.BEDTIME, 0);

        getSlot(PATIENT_TOKEN, dinner.getId())
            .andExpect(jsonPath("$.data.groups[0].items[0].timingType").value("AFTER_MEAL"))
            .andExpect(jsonPath("$.data.groups[0].items[1].timingType").value("BEDTIME"));
    }

    @Test
    @DisplayName("SLT-01 식사 시간을 바꿔 시각이 달라진 회차는 시간대로 복용 시점을 찾는다")
    void mealTimeChanged() throws Exception {
        Medication medication = otc("하루 두 번 약");
        saveSchedule(medication, TimingType.BEFORE_MEAL, SlotType.BREAKFAST, 30);
        addRecord(lunch, medication, TimingType.AFTER_MEAL, SlotType.LUNCH, 30);
        patient.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(11, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));

        getSlot(PATIENT_TOKEN, lunch.getId())
            .andExpect(jsonPath("$.data.groups[0].items[0].timingType").value("AFTER_MEAL"));
    }

    @Test
    @DisplayName("SLT-01 중단한 약은 빼고, 기간이 끝난 약은 남긴다")
    void excludeStopped() throws Exception {
        Medication stopped = otc("중단한 약");
        ReflectionTestUtils.setField(stopped, "medicationStatus", MedicationStatus.STOPPED);
        ReflectionTestUtils.setField(stopped, "stoppedAt", at(12, 0));
        Medication completed = otc("기간 끝난 약");
        completed.complete();
        addRecord(lunch, stopped, TimingType.AFTER_MEAL, SlotType.LUNCH, 30);
        addRecord(lunch, completed, TimingType.AFTER_MEAL, SlotType.LUNCH, 30);

        getSlot(PATIENT_TOKEN, lunch.getId())
            .andExpect(jsonPath("$.data.groups", hasSize(1)))
            .andExpect(jsonPath("$.data.groups[0].items", hasSize(1)))
            .andExpect(jsonPath("$.data.groups[0].items[0].displayName").value("기간 끝난 약"));
    }

    @Test
    @DisplayName("SLT-01 다른 사용자의 회차는 403, 없는 회차는 404, 토큰이 없으면 401")
    void rejected() throws Exception {
        getSlot(OTHER_TOKEN, lunch.getId())
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("FORBIDDEN"));
        getSlot(PATIENT_TOKEN, Long.MAX_VALUE)
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("SLOT_NOT_FOUND"))
            .andExpect(jsonPath("$.message").value("약 정보를 찾을 수 없습니다."));
        mockMvc.perform(get("/api/v1/slots/{slotId}", lunch.getId()))
            .andExpect(status().isUnauthorized());
    }

    private ResultActions getSlot(String token, Long slotId) throws Exception {
        flushAndClear();
        return mockMvc.perform(get("/api/v1/slots/{slotId}", slotId)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token));
    }

    // 실제 요청처럼 DB에서 새로 읽게 한다
    private void flushAndClear() {
        entityManager.flush();
        entityManager.clear();
    }

    private DeviceUser saveUser(String token) {
        DeviceUser deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(token)));
        deviceUser.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(12, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));
        return deviceUser;
    }

    private DoseSlot saveSlot(SlotType slotType, OffsetDateTime scheduledAt) {
        return doseSlotRepository.save(DoseSlot.create(patient, TODAY, slotType, scheduledAt));
    }

    private Prescription savePrescription(String name) {
        return prescriptionRepository.save(Prescription.create(patient, name, TODAY, patient));
    }

    private Medication prescribed(Prescription prescription, String name) {
        return medication(MedicationType.PRESCRIPTION, ETC_ITEM_SEQ, prescription, name);
    }

    private Medication otc(String name) {
        return medication(MedicationType.OTC, OTC_ITEM_SEQ, null, name);
    }

    // 영양제 등록 API가 없어서 품목보고번호를 직접 넣는다 (CHECK: 영양제는 supplement_report_no 필수)
    private Medication supplement(String name) {
        Medication medication = medication(MedicationType.SUPPLEMENT, null, null, name);
        ReflectionTestUtils.setField(medication, "supplementReportNo", SUPPLEMENT_REPORT_NO);
        return medication;
    }

    private Medication medication(MedicationType type, String itemSeq, Prescription prescription, String name) {
        return Medication.builder()
            .deviceUser(patient)
            .prescription(prescription)
            .medicationType(type)
            .itemSeq(itemSeq)
            .displayName(name)
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(1)
            .durationType(DurationType.TODAY)
            .startDate(TODAY)
            .endDate(TODAY)
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(patient)
            .build();
    }

    private void saveSchedule(Medication medication, TimingType timingType, SlotType slotType, int offsetMinutes) {
        medicationRepository.save(medication);
        medicationScheduleRepository.save(MedicationSchedule.create(medication, timingType, slotType, offsetMinutes));
    }

    private DoseRecord addRecord(DoseSlot doseSlot, Medication medication, TimingType timingType,
                                 SlotType slotType, int offsetMinutes) {
        saveSchedule(medication, timingType, slotType, offsetMinutes);
        return doseRecordRepository.save(DoseRecord.scheduled(doseSlot, medication));
    }

    private static OffsetDateTime at(int hour, int minute) {
        return OffsetDateTime.of(TODAY, LocalTime.of(hour, minute), KST);
    }
}
