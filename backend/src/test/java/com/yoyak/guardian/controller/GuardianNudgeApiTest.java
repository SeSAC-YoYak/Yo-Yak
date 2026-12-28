package com.yoyak.guardian.controller;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.hasSize;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.alarm.Alarm;
import com.yoyak.alarm.AlarmRepository;
import com.yoyak.alarm.AlarmType;
import com.yoyak.alarm.DoseSlot;
import com.yoyak.alarm.DoseSlotRepository;
import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.RegistrationChannel;
import com.yoyak.medication.SlotType;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
import jakarta.persistence.EntityManager;
import jakarta.servlet.Filter;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.http.MediaType;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// GDN-07 알림 한 번 더. 지금은 13:40, 점심 회차(13:00)에 아직 안 드신 약이 있는 상황에서 시작한다
@SpringBootTest
@Transactional
class GuardianNudgeApiTest {

    private static final String PATIENT_TOKEN = "nudge-api-patient-token";
    private static final String GUARDIAN_TOKEN = "nudge-api-guardian-token";
    private static final String STRANGER_TOKEN = "nudge-api-stranger-token";
    // 로컬 시드: 노바스크정(ETC), 타이레놀정500(OTC)
    private static final String ETC_ITEM_SEQ = "200610660";
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);

    @TestConfiguration
    static class FixedClockConfig {

        @Bean
        @Primary
        Clock fixedClock() {
            return Clock.fixed(at(13, 40).toInstant(), ClockConfig.KST);
        }
    }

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
    private GuardianLinkRepository guardianLinkRepository;

    @Autowired
    private MedicationRepository medicationRepository;

    @Autowired
    private DoseSlotRepository doseSlotRepository;

    @Autowired
    private DoseRecordRepository doseRecordRepository;

    @Autowired
    private AlarmRepository alarmRepository;

    @Autowired
    private EntityManager entityManager;

    private MockMvc mockMvc;
    private DeviceUser patient;
    private DeviceUser guardian;
    private GuardianLink guardianLink;
    private DoseSlot lunch;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        patient = saveUser(PATIENT_TOKEN, "김순자");
        guardian = saveUser(GUARDIAN_TOKEN, "이정훈");
        guardianLink = guardianLinkRepository.save(
            GuardianLink.connect(patient.getId(), guardian.getId(), null, at(8, 0)));

        lunch = doseSlotRepository.save(DoseSlot.create(patient, TODAY, SlotType.LUNCH, at(13, 0)));
        lunch.advanceTo(3, at(14, 0));
        addRecord(lunch, patient, MedicationType.PRESCRIPTION, ETC_ITEM_SEQ, DoseStatus.TAKEN);
        addRecord(lunch, patient, MedicationType.OTC, OTC_ITEM_SEQ, DoseStatus.REMINDING);
    }

    @Test
    @DisplayName("명세 예시: 201로 알림 ID와 전달 시각을 돌려주고, 복약자에게 보호자가 보낸 NUDGE 알림을 만든다")
    void nudge() throws Exception {
        nudge(GUARDIAN_TOKEN, lunch.getId())
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.message").value("김순자 님께 알림을 보냈어요 · 답을 기다리는 중"))
            .andExpect(jsonPath("$.data.alarmId").isNumber())
            .andExpect(jsonPath("$.data.deliverAt").value("2026-12-21T13:40:00+09:00"));

        List<Alarm> nudges = nudgesOf(lunch);
        assertThat(nudges).hasSize(1);
        Alarm alarm = nudges.get(0);
        assertThat(alarm.getReceiver().getId()).isEqualTo(patient.getId());
        assertThat(alarm.getSender().getId()).isEqualTo(guardian.getId());
        assertThat(alarm.getGuardianLink().getId()).isEqualTo(guardianLink.getId());
        assertThat(alarm.getAlarmStep()).isNull();
        assertThat(alarm.getDeliverAt()).isEqualTo(at(13, 40));
    }

    @Test
    @DisplayName("보낸 알림은 복약자의 ALM-01에 보낸 보호자 이름과 함께 나온다")
    void nudgeShownToPatient() throws Exception {
        nudge(GUARDIAN_TOKEN, lunch.getId()).andExpect(status().isCreated());

        flushAndClear();
        mockMvc.perform(get("/api/v1/alarms/pending")
                .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, PATIENT_TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.alarms", hasSize(1)))
            .andExpect(jsonPath("$.data.alarms[0].alarmType").value("NUDGE"))
            .andExpect(jsonPath("$.data.alarms[0].slotId").value(lunch.getId()))
            .andExpect(jsonPath("$.data.alarms[0].senderName").value("이정훈"));
    }

    @Test
    @DisplayName("같은 회차에 1분 안에 다시 보내면 429 NUDGE_TOO_FREQUENT, 알림을 더 만들지 않는다")
    void tooFrequent() throws Exception {
        alarmRepository.save(Alarm.nudge(lunch, guardian, guardianLink, at(13, 39, 30)));

        nudge(GUARDIAN_TOKEN, lunch.getId())
            .andExpect(status().isTooManyRequests())
            .andExpect(jsonPath("$.errorCode").value("NUDGE_TOO_FREQUENT"))
            .andExpect(jsonPath("$.message").value("잠시 후 다시 보낼 수 있어요."));

        assertThat(nudgesOf(lunch)).hasSize(1);
    }

    @Test
    @DisplayName("마지막으로 보낸 지 1분이 지났으면 다시 보낼 수 있다")
    void nudgeAgainAfterInterval() throws Exception {
        alarmRepository.save(Alarm.nudge(lunch, guardian, guardianLink, at(13, 39)));

        nudge(GUARDIAN_TOKEN, lunch.getId()).andExpect(status().isCreated());

        assertThat(nudgesOf(lunch)).hasSize(2);
    }

    @Test
    @DisplayName("회차의 알림 대상 약을 모두 드셨으면 409 ALREADY_TAKEN")
    void alreadyTaken() throws Exception {
        DoseSlot breakfast = doseSlotRepository.save(DoseSlot.create(patient, TODAY, SlotType.BREAKFAST, at(8, 0)));
        addRecord(breakfast, patient, MedicationType.PRESCRIPTION, ETC_ITEM_SEQ, DoseStatus.TAKEN);
        addRecord(breakfast, patient, MedicationType.OTC, OTC_ITEM_SEQ, DoseStatus.TAKEN);

        nudge(GUARDIAN_TOKEN, breakfast.getId())
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.errorCode").value("ALREADY_TAKEN"))
            .andExpect(jsonPath("$.message").value("이미 드셨어요."));
    }

    @Test
    @DisplayName("복약자가 알림을 껐으면 409 PATIENT_ALARM_DISABLED, 알림을 만들지 않는다")
    void patientAlarmDisabled() throws Exception {
        // 알림 끄기 API(SET-01)가 아직 없어서 값을 직접 넣는다
        ReflectionTestUtils.setField(patient, "alarmEnabled", false);

        nudge(GUARDIAN_TOKEN, lunch.getId())
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.errorCode").value("PATIENT_ALARM_DISABLED"))
            .andExpect(jsonPath("$.message").value("알림을 꺼 두셔서 보낼 수 없어요. 전화로 확인해 주세요."));

        assertThat(nudgesOf(lunch)).isEmpty();
    }

    @Test
    @DisplayName("없는 회차면 404 SLOT_NOT_FOUND")
    void slotNotFound() throws Exception {
        nudge(GUARDIAN_TOKEN, Long.MAX_VALUE)
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("SLOT_NOT_FOUND"))
            .andExpect(jsonPath("$.message").value("약 정보를 찾을 수 없습니다."));
    }

    @Test
    @DisplayName("연결된 보호자가 아니면 403 GUARDIAN_NOT_CONNECTED")
    void notConnected() throws Exception {
        saveUser(STRANGER_TOKEN, "남");

        nudge(STRANGER_TOKEN, lunch.getId())
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("GUARDIAN_NOT_CONNECTED"));

        assertThat(nudgesOf(lunch)).isEmpty();
    }

    @Test
    @DisplayName("연결된 복약자의 회차가 아니면 403 GUARDIAN_NOT_CONNECTED")
    void otherPatientSlot() throws Exception {
        DeviceUser other = saveUser(STRANGER_TOKEN, "다른 복약자");
        DoseSlot otherLunch = doseSlotRepository.save(DoseSlot.create(other, TODAY, SlotType.LUNCH, at(13, 0)));
        addRecord(otherLunch, other, MedicationType.OTC, OTC_ITEM_SEQ, DoseStatus.REMINDING);

        nudge(GUARDIAN_TOKEN, otherLunch.getId())
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("GUARDIAN_NOT_CONNECTED"));

        assertThat(nudgesOf(otherLunch)).isEmpty();
    }

    @Test
    @DisplayName("slotId가 없으면 400 INVALID_INPUT")
    void missingSlotId() throws Exception {
        flushAndClear();
        mockMvc.perform(post("/api/v1/guardian/nudge")
                .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, GUARDIAN_TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{}"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    private ResultActions nudge(String token, Long slotId) throws Exception {
        flushAndClear();
        return mockMvc.perform(post("/api/v1/guardian/nudge")
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token)
            .contentType(MediaType.APPLICATION_JSON)
            .content("{\"slotId\": " + slotId + "}"));
    }

    private List<Alarm> nudgesOf(DoseSlot slot) {
        flushAndClear();
        return alarmRepository.findAllByDoseSlotId(slot.getId()).stream()
            .filter(alarm -> alarm.getAlarmType() == AlarmType.NUDGE)
            .toList();
    }

    // 실제 요청처럼 DB에서 새로 읽게 한다
    private void flushAndClear() {
        entityManager.flush();
        entityManager.clear();
    }

    private DeviceUser saveUser(String token, String name) {
        DeviceUser deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(token)));
        deviceUser.saveBasicInfo(name, LocalDate.of(1954, 3, 2));
        return deviceUser;
    }

    private void addRecord(DoseSlot slot, DeviceUser owner, MedicationType medicationType, String itemSeq,
                           DoseStatus doseStatus) {
        Medication medication = medicationRepository.save(Medication.builder()
            .deviceUser(owner)
            .medicationType(medicationType)
            .itemSeq(itemSeq)
            .displayName("알림 한 번 더 테스트 약 " + itemSeq)
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(1)
            .durationType(DurationType.TODAY)
            .startDate(TODAY)
            .endDate(TODAY)
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(owner)
            .build());
        DoseRecord doseRecord = DoseRecord.scheduled(slot, medication);
        // 복용 체크 API(SLT-02)가 아직 없어서 상태를 직접 넣는다 (CHECK: TAKEN이면 taken_at 필수)
        ReflectionTestUtils.setField(doseRecord, "doseStatus", doseStatus);
        if (doseStatus == DoseStatus.TAKEN) {
            ReflectionTestUtils.setField(doseRecord, "takenAt", at(13, 10));
        }
        doseRecordRepository.save(doseRecord);
    }

    private static OffsetDateTime at(int hour, int minute) {
        return at(hour, minute, 0);
    }

    private static OffsetDateTime at(int hour, int minute, int second) {
        return OffsetDateTime.of(TODAY, LocalTime.of(hour, minute, second), KST);
    }
}
