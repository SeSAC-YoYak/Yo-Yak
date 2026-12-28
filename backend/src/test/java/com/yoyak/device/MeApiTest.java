package com.yoyak.device;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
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
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

@SpringBootTest
@Transactional
class MeApiTest {

    private static final String TOKEN = "me-api-token";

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
        deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(TOKEN)));
    }

    @Test
    @DisplayName("ME-01 온보딩을 마친 사용자의 정보를 명세 필드대로 돌려준다")
    void onboarded() throws Exception {
        deviceUser.saveBasicInfo("김순자", LocalDate.of(1954, 3, 2));
        deviceUser.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(12, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));
        deviceUser.completeOnboarding();

        getMe()
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.name").value("김순자"))
            .andExpect(jsonPath("$.data.birthDate").value("1954-03-02"))
            .andExpect(jsonPath("$.data.phone").isEmpty())
            .andExpect(jsonPath("$.data.onboardingStep").value(3))
            .andExpect(jsonPath("$.data.isOnboarded").value(true))
            .andExpect(jsonPath("$.data.alarmEnabled").value(true))
            .andExpect(jsonPath("$.data.mealTimes.breakfastTime").value("08:00"))
            .andExpect(jsonPath("$.data.mealTimes.bedTime").value("22:00"));
    }

    @Test
    @DisplayName("ME-01 온보딩 전이면 isOnboarded가 false이고 나머지는 null")
    void notOnboarded() throws Exception {
        getMe()
            .andExpect(jsonPath("$.data.isOnboarded").value(false))
            .andExpect(jsonPath("$.data.onboardingStep").value(0))
            .andExpect(jsonPath("$.data.name").isEmpty())
            .andExpect(jsonPath("$.data.mealTimes").isEmpty());
    }

    @Test
    @DisplayName("ME-01 알림을 끈 사용자는 alarmEnabled가 false (SET-01 명세)")
    void alarmDisabled() throws Exception {
        ReflectionTestUtils.setField(deviceUser, "alarmEnabled", false);

        getMe().andExpect(jsonPath("$.data.alarmEnabled").value(false));
    }

    @Test
    @DisplayName("ME-01 토큰이 없으면 401")
    void withoutToken() throws Exception {
        mockMvc.perform(get("/api/v1/me"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.errorCode").value("DEVICE_TOKEN_INVALID"));
    }

    private ResultActions getMe() throws Exception {
        return mockMvc.perform(get("/api/v1/me")
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, TOKEN));
    }
}
