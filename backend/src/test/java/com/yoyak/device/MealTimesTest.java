package com.yoyak.device;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import jakarta.servlet.Filter;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.LocalTime;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

@SpringBootTest
@Transactional
class MealTimesTest {

    private static final String RAW_TOKEN = "meal-times-test-token";
    private static final String URL = "/api/v1/me/meal-times";

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    private MockMvc mockMvc;
    private DeviceUser deviceUser;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(RAW_TOKEN)));
    }

    @Test
    @DisplayName("1단계를 마친 사용자가 시간을 저장하면 온보딩 2단계가 된다")
    void saveMealTimes() throws Exception {
        deviceUser.saveBasicInfo("김순자", LocalDate.of(1954, 3, 2));

        request("08:00", "12:30", "18:30", "22:00")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("저장했어요."))
            .andExpect(jsonPath("$.data.onboardingStep").value(2))
            .andExpect(jsonPath("$.data.regeneratedSlotCount").value(0));

        assertThat(deviceUser.getLunchTime()).isEqualTo(LocalTime.of(12, 30));
        assertThat(deviceUser.getBedTime()).isEqualTo(LocalTime.of(22, 0));
    }

    @Test
    @DisplayName("1단계 전 사용자는 시간은 저장하지만 단계는 0 그대로")
    void stepStaysBeforeConsent() throws Exception {
        request("08:00", "12:30", "18:30", "22:00")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.onboardingStep").value(0));
    }

    @Test
    @DisplayName("시가 한 자리(8:00)면 400 INVALID_INPUT")
    void singleDigitHour() throws Exception {
        request("8:00", "12:30", "18:30", "22:00")
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("없는 시각(25:00)이면 400 INVALID_INPUT")
    void invalidHour() throws Exception {
        request("08:00", "12:30", "18:30", "25:00")
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("취침 시간을 안 보내면 400 INVALID_INPUT")
    void missingBedTime() throws Exception {
        mockMvc.perform(put(URL)
                .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, RAW_TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {"breakfastTime": "08:00", "lunchTime": "12:30", "dinnerTime": "18:30"}
                    """))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    private ResultActions request(String breakfast, String lunch, String dinner, String bed) throws Exception {
        String body = """
            {"breakfastTime": "%s", "lunchTime": "%s", "dinnerTime": "%s", "bedTime": "%s"}
            """.formatted(breakfast, lunch, dinner, bed);

        return mockMvc.perform(put(URL)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, RAW_TOKEN)
            .contentType(MediaType.APPLICATION_JSON)
            .content(body));
    }
}
