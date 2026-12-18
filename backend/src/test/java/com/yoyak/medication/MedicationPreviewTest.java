package com.yoyak.medication;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.empty;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import jakarta.servlet.Filter;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZonedDateTime;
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
class MedicationPreviewTest {

    private static final String RAW_TOKEN = "medication-preview-test-token";
    private static final String URL = "/api/v1/medications/preview";

    // MED-01 명세 예시 본문. 마지막 %s에 firstDoseSlot을 넣는다
    private static final String SPEC_BODY = """
        {
          "targetUserId": null,
          "schedules": [
            {"timingType": "AFTER_MEAL", "slotType": "BREAKFAST", "offsetMinutes": 30},
            {"timingType": "AFTER_MEAL", "slotType": "LUNCH", "offsetMinutes": 30},
            {"timingType": "AFTER_MEAL", "slotType": "DINNER", "offsetMinutes": 30}
          ],
          "durationType": "CUSTOM",
          "customDays": 3,
          "firstDoseSlot": %s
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
    @DisplayName("명세 예시: 식후 30분 세 끼, 3일, 점심부터 → 13:00 첫 알림, 저장하지 않는다")
    void specExample() throws Exception {
        long medicationCount = medicationRepository.count();

        request(SPEC_BODY.formatted("\"LUNCH\""))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("이렇게 알려드릴게요."))
            .andExpect(jsonPath("$.data.alarmTimes[0].slotType").value("BREAKFAST"))
            .andExpect(jsonPath("$.data.alarmTimes[0].alarmTime").value("08:30"))
            .andExpect(jsonPath("$.data.alarmTimes[1].alarmTime").value("13:00"))
            .andExpect(jsonPath("$.data.alarmTimes[2].alarmTime").value("19:00"))
            .andExpect(jsonPath("$.data.firstAlarmAt").value("2026-12-21T13:00:00+09:00"))
            .andExpect(jsonPath("$.data.startDate").value("2026-12-21"))
            .andExpect(jsonPath("$.data.endDate").value("2026-12-23"));

        assertThat(medicationRepository.count()).isEqualTo(medicationCount);
    }

    @Test
    @DisplayName("첫 복용 시점이 이미 지났으면 오늘 다음 시간대부터 (점심 알림 09:00 < 지금 10:00 → 저녁)")
    void firstDoseSlotPassed() throws Exception {
        deviceUser.saveMealTimes(LocalTime.of(7, 0), LocalTime.of(8, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));

        request(SPEC_BODY.formatted("\"LUNCH\""))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.firstAlarmAt").value("2026-12-21T19:00:00+09:00"));
    }

    @Test
    @DisplayName("필요할 때만: 알림 시각 없음, 첫 알림·종료일 null")
    void asNeeded() throws Exception {
        request("{\"schedules\": [], \"durationType\": \"AS_NEEDED\"}")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.alarmTimes", empty()))
            .andExpect(jsonPath("$.data.firstAlarmAt").isEmpty())
            .andExpect(jsonPath("$.data.startDate").value("2026-12-21"))
            .andExpect(jsonPath("$.data.endDate").isEmpty());
    }

    @Test
    @DisplayName("BEDTIME과 식사 시점 조합 오류 → 400 INVALID_INPUT")
    void bedtimeMismatch() throws Exception {
        request("""
            {"schedules": [{"timingType": "BEDTIME", "slotType": "DINNER", "offsetMinutes": 30}], "durationType": "TODAY"}
            """)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("customDays 91 → 400 INVALID_INPUT")
    void customDaysOutOfRange() throws Exception {
        request(SPEC_BODY.replace("\"customDays\": 3", "\"customDays\": 91").formatted("null"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("첫 복용 시점이 고른 시간대에 없으면 400 INVALID_INPUT")
    void firstDoseSlotNotInSchedules() throws Exception {
        request(SPEC_BODY.formatted("\"BEDTIME\""))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("다른 사람을 targetUserId로 지정하면 403 GUARDIAN_NOT_CONNECTED")
    void otherTargetUser() throws Exception {
        request(SPEC_BODY.replace("\"targetUserId\": null", "\"targetUserId\": " + (deviceUser.getId() + 1000))
            .formatted("\"LUNCH\""))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("GUARDIAN_NOT_CONNECTED"));
    }

    private ResultActions request(String body) throws Exception {
        return mockMvc.perform(post(URL)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, RAW_TOKEN)
            .contentType(MediaType.APPLICATION_JSON)
            .content(body));
    }
}
