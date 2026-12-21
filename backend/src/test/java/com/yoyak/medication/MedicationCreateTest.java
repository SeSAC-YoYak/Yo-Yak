package com.yoyak.medication;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.jayway.jsonpath.JsonPath;
import com.yoyak.alarm.DoseSlot;
import com.yoyak.alarm.DoseSlotRepository;
import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
import jakarta.servlet.Filter;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZonedDateTime;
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
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

@SpringBootTest
@Transactional
class MedicationCreateTest {

    private static final String RAW_TOKEN = "medication-create-test-token";
    private static final String URL = "/api/v1/medications";
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);

    // 로컬 시드: 노바스크정(ETC), 타이레놀정500(OTC)
    private static final String ETC_ITEM_SEQ = "200610660";
    private static final String OTC_ITEM_SEQ = "202106092";

    // 처방약 하나: 식후 30분 세 끼, 3일, 첫 복용 시점은 %s
    private static final String PRESCRIPTION_MEDICATION = """
        {
          "medicationType": "PRESCRIPTION",
          "itemSeq": "%s",
          "displayName": "노바스크정5밀리그람(암로디핀베실산염)",
          "recognizedName": "노바스크정5mg",
          "isNameCorrected": true,
          "doseAmount": 1,
          "doseUnit": "정",
          "dailyFrequency": 3,
          "totalDays": 3,
          "durationType": "CUSTOM",
          "customDays": 3,
          "firstDoseSlot": %s,
          "schedules": [
            {"timingType": "AFTER_MEAL", "slotType": "BREAKFAST", "offsetMinutes": 30},
            {"timingType": "AFTER_MEAL", "slotType": "LUNCH", "offsetMinutes": 30},
            {"timingType": "AFTER_MEAL", "slotType": "DINNER", "offsetMinutes": 30}
          ]
        }
        """;

    // "지금"을 2026-12-21 10:00 KST로 고정한다
    @TestConfiguration
    static class FixedClockConfig {

        @Bean
        @Primary
        Clock fixedClock() {
            return Clock.fixed(ZonedDateTime.of(2026, 12, 21, 10, 0, 0, 0, ClockConfig.KST).toInstant(), ClockConfig.KST);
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
    private MedicationRepository medicationRepository;

    @Autowired
    private MedicationScheduleRepository medicationScheduleRepository;

    @Autowired
    private DoseSlotRepository doseSlotRepository;

    @Autowired
    private DoseRecordRepository doseRecordRepository;

    private MockMvc mockMvc;
    private DeviceUser deviceUser;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(RAW_TOKEN)));
        deviceUser.saveBasicInfo("김순자", LocalDate.of(1954, 3, 2));
        deviceUser.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(12, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));
    }

    @Test
    @DisplayName("처방약 등록: 201, 처방·약·복용 규칙 저장, 점심부터라 오늘 아침 회차는 없다")
    void createPrescription() throws Exception {
        String body = request(prescriptionBody(PRESCRIPTION_MEDICATION.formatted(ETC_ITEM_SEQ, "\"LUNCH\"")))
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.message").value("약을 등록했어요."))
            .andExpect(jsonPath("$.data.targetUserId").value(deviceUser.getId()))
            .andExpect(jsonPath("$.data.prescriptionId").isNumber())
            .andExpect(jsonPath("$.data.firstAlarmAt").value("2026-12-21T13:00:00+09:00"))
            .andExpect(jsonPath("$.data.isProxyRegistration").value(false))
            .andReturn().getResponse().getContentAsString();

        Long medicationId = ((Number) JsonPath.read(body, "$.data.medicationIds[0]")).longValue();
        Medication medication = medicationRepository.findById(medicationId).orElseThrow();
        assertThat(medication.getStartDate()).isEqualTo(TODAY);
        assertThat(medication.getEndDate()).isEqualTo(TODAY.plusDays(2));
        assertThat(medication.getMedicationStatus()).isEqualTo(MedicationStatus.ACTIVE);
        assertThat(medication.getRegisteredBy().getId()).isEqualTo(deviceUser.getId());
        assertThat(medication.getPrescription().getPrescriptionName()).isEqualTo("혈압약");
        assertThat(medicationScheduleRepository.findAll())
            .filteredOn(schedule -> schedule.getMedication().getId().equals(medicationId))
            .hasSize(3);

        // 오늘 회차: 점심 13:00, 저녁 19:00 (아침 08:30은 첫 복용 시점 이전)
        List<DoseSlot> slots = doseSlotRepository.findAllByDeviceUserIdAndSlotDate(deviceUser.getId(), TODAY);
        assertThat(slots).extracting(DoseSlot::getSlotType)
            .containsExactlyInAnyOrder(SlotType.LUNCH, SlotType.DINNER);
        List<DoseRecord> records = doseRecordRepository.findAllByMedicationId(medicationId);
        assertThat(records).hasSize(2)
            .allMatch(record -> record.getDoseStatus() == DoseStatus.SCHEDULED);
    }

    @Test
    @DisplayName("첫 복용 시점이 이미 지났으면 오늘 다음 시간대부터 (점심 알림 09:00 < 지금 10:00 → 저녁만)")
    void firstDoseSlotPassed() throws Exception {
        deviceUser.saveMealTimes(LocalTime.of(7, 0), LocalTime.of(8, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));

        request(prescriptionBody(PRESCRIPTION_MEDICATION.formatted(ETC_ITEM_SEQ, "\"LUNCH\"")))
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.data.firstAlarmAt").value("2026-12-21T19:00:00+09:00"));

        assertThat(doseSlotRepository.findAllByDeviceUserIdAndSlotDate(deviceUser.getId(), TODAY))
            .extracting(DoseSlot::getSlotType)
            .containsExactly(SlotType.DINNER);
    }

    @Test
    @DisplayName("같은 시각의 약은 회차 하나로 묶는다: 두 번 등록해도 회차 2개, 기록 4개")
    void groupSameTime() throws Exception {
        String body = prescriptionBody(PRESCRIPTION_MEDICATION.formatted(ETC_ITEM_SEQ, "\"LUNCH\""));
        request(body).andExpect(status().isCreated());
        request(body).andExpect(status().isCreated());

        List<DoseSlot> slots = doseSlotRepository.findAllByDeviceUserIdAndSlotDate(deviceUser.getId(), TODAY);
        assertThat(slots).hasSize(2);
        int recordCount = slots.stream()
            .mapToInt(slot -> doseRecordRepository.findAllByDoseSlotId(slot.getId()).size())
            .sum();
        assertThat(recordCount).isEqualTo(4);
    }

    @Test
    @DisplayName("필요할 때만(일반의약품): 처방 없음, 회차 없음, 첫 알림·종료일 없음")
    void createAsNeeded() throws Exception {
        String body = request("""
            {
              "registrationChannel": "SEARCH",
              "medications": [{
                "medicationType": "OTC",
                "itemSeq": "%s",
                "displayName": "타이레놀정500밀리그람(아세트아미노펜)",
                "doseAmount": 1,
                "doseUnit": "정",
                "dailyFrequency": 3,
                "durationType": "AS_NEEDED",
                "schedules": []
              }]
            }
            """.formatted(OTC_ITEM_SEQ))
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.data.prescriptionId").isEmpty())
            .andExpect(jsonPath("$.data.firstAlarmAt").isEmpty())
            .andReturn().getResponse().getContentAsString();

        Long medicationId = ((Number) JsonPath.read(body, "$.data.medicationIds[0]")).longValue();
        Medication medication = medicationRepository.findById(medicationId).orElseThrow();
        assertThat(medication.getEndDate()).isNull();
        assertThat(medication.getDailyFrequency()).isNull();
        assertThat(medication.getRegistrationChannel()).isEqualTo(RegistrationChannel.SEARCH);
        assertThat(doseSlotRepository.findAllByDeviceUserIdAndSlotDate(deviceUser.getId(), TODAY)).isEmpty();
    }

    @Test
    @DisplayName("DB에 없는 약 → 400 DRUG_NOT_CONFIRMED, 아무것도 저장하지 않는다")
    void drugNotConfirmed() throws Exception {
        long medicationCount = medicationRepository.count();

        request(prescriptionBody(PRESCRIPTION_MEDICATION.formatted("999999999", "\"LUNCH\"")))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("DRUG_NOT_CONFIRMED"));

        assertThat(medicationRepository.count()).isEqualTo(medicationCount);
        assertThat(doseSlotRepository.findAllByDeviceUserIdAndSlotDate(deviceUser.getId(), TODAY)).isEmpty();
    }

    @Test
    @DisplayName("일반의약품으로 골랐는데 전문의약품 → 400 DRUG_TYPE_MISMATCH")
    void drugTypeMismatch() throws Exception {
        request("""
            {
              "registrationChannel": "SEARCH",
              "medications": [{
                "medicationType": "OTC", "itemSeq": "%s", "displayName": "노바스크정",
                "doseAmount": 1, "doseUnit": "정", "durationType": "AS_NEEDED"
              }]
            }
            """.formatted(ETC_ITEM_SEQ))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("DRUG_TYPE_MISMATCH"));
    }

    @Test
    @DisplayName("입력 오류 → 400 INVALID_INPUT: 처방 이름 없음, 영양제, 약 0개")
    void invalidInput() throws Exception {
        request("""
            {"registrationChannel": "ENVELOPE", "medications": [%s]}
            """.formatted(PRESCRIPTION_MEDICATION.formatted(ETC_ITEM_SEQ, "\"LUNCH\"")))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));

        request("""
            {
              "registrationChannel": "SEARCH",
              "medications": [{
                "medicationType": "SUPPLEMENT", "itemSeq": "%s", "displayName": "비타민",
                "doseAmount": 1, "doseUnit": "정", "durationType": "AS_NEEDED"
              }]
            }
            """.formatted(OTC_ITEM_SEQ))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));

        request("{\"registrationChannel\": \"SEARCH\", \"medications\": []}")
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("다른 사람을 targetUserId로 지정하면 403 GUARDIAN_NOT_CONNECTED")
    void otherTargetUser() throws Exception {
        String body = prescriptionBody(PRESCRIPTION_MEDICATION.formatted(ETC_ITEM_SEQ, "\"LUNCH\""))
            .replace("\"targetUserId\": null", "\"targetUserId\": " + (deviceUser.getId() + 1000));

        request(body)
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("GUARDIAN_NOT_CONNECTED"));
    }

    private String prescriptionBody(String medication) {
        return """
            {
              "targetUserId": null,
              "registrationChannel": "ENVELOPE",
              "prescription": {"prescriptionName": "혈압약", "dispensedDate": "2026-12-21"},
              "medications": [%s]
            }
            """.formatted(medication);
    }

    private ResultActions request(String body) throws Exception {
        return mockMvc.perform(post(URL)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, RAW_TOKEN)
            .contentType(MediaType.APPLICATION_JSON)
            .content(body));
    }
}
