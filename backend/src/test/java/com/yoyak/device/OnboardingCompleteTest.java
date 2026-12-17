package com.yoyak.device;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.health.UserAllergyRepository;
import com.yoyak.health.UserDiseaseRepository;
import com.yoyak.health.UserSurgeryRepository;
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
class OnboardingCompleteTest {

    private static final String RAW_TOKEN = "onboarding-complete-test-token";
    private static final String URL = "/api/v1/onboarding/complete";

    // 질환 코드 목록과 수술 일자만 바꿔 가며 쓰는 요청 본문
    private static final String HEALTH_BODY = """
        {
          "skipped": false,
          "health": {
            "drugAllergies": [
              {"inputName": "아스피린·소염진통제", "ingredientCode": "D000452", "atcCode": null},
              {"inputName": "페니실린계 항생제", "ingredientCode": null, "atcCode": "J01C"}
            ],
            "foodAllergenCodes": ["OYSTER"],
            "diseaseCodes": [%s],
            "surgeries": [{"surgeryName": "백내장 수술", "surgeryDate": "%s"}],
            "isPregnant": false,
            "isLactating": false
          }
        }
        """;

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
    private UserDiseaseRepository userDiseaseRepository;

    @Autowired
    private UserAllergyRepository userAllergyRepository;

    @Autowired
    private UserSurgeryRepository userSurgeryRepository;

    private MockMvc mockMvc;
    private DeviceUser deviceUser;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(RAW_TOKEN)));
        // 1·2단계를 마친 상태로 만든다
        deviceUser.saveBasicInfo("김순자", LocalDate.of(1954, 3, 2));
        deviceUser.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(12, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));
    }

    @Test
    @DisplayName("건너뛰면 건강 정보 없이 온보딩을 마친다")
    void skip() throws Exception {
        request("{\"skipped\": true}")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("준비가 끝났어요."))
            .andExpect(jsonPath("$.data.onboardedAt").isNotEmpty())
            .andExpect(jsonPath("$.data.hasMedication").value(false));

        assertThat(deviceUser.getOnboardingStep()).isEqualTo(3);
        assertThat(deviceUser.getHealthCheckedAt()).isNull();
        assertThat(userDiseaseRepository.findAllByDeviceUserId(deviceUser.getId())).isEmpty();
    }

    @Test
    @DisplayName("건강 정보를 저장하고 온보딩을 마친다 (약 알레르기 2, 식품 1, 질환 2, 수술 1)")
    void saveHealthAndComplete() throws Exception {
        request(HEALTH_BODY.formatted("\"HYPERTENSION\", \"DIABETES\"", "2023-05-10"))
            .andExpect(status().isOk());

        Long deviceUserId = deviceUser.getId();
        assertThat(userDiseaseRepository.findAllByDeviceUserId(deviceUserId)).hasSize(2);
        assertThat(userAllergyRepository.findAllByDeviceUserId(deviceUserId)).hasSize(3);
        assertThat(userSurgeryRepository.findAllByDeviceUserId(deviceUserId)).hasSize(1);
        assertThat(deviceUser.getIsPregnant()).isFalse();
        assertThat(deviceUser.getHealthCheckedAt()).isNotNull();
        assertThat(deviceUser.getOnboardingStep()).isEqualTo(3);
    }

    @Test
    @DisplayName("다시 부르면 건강 정보를 통째로 바꾼다")
    void replace() throws Exception {
        request(HEALTH_BODY.formatted("\"HYPERTENSION\", \"DIABETES\"", "2023-05-10")).andExpect(status().isOk());
        request(HEALTH_BODY.formatted("\"DIABETES\"", "2023-05-10")).andExpect(status().isOk());

        assertThat(userDiseaseRepository.findAllByDeviceUserId(deviceUser.getId()))
            .extracting(userDisease -> userDisease.getDiseaseCode())
            .containsExactly("DIABETES");
        assertThat(userAllergyRepository.findAllByDeviceUserId(deviceUser.getId())).hasSize(3);
    }

    @Test
    @DisplayName("2단계를 안 마쳤으면 409 ONBOARDING_STEP_INVALID")
    void stepNotReady() throws Exception {
        DeviceUser newUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash("step-zero")));

        mockMvc.perform(post(URL)
                .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, "step-zero")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"skipped\": true}"))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.errorCode").value("ONBOARDING_STEP_INVALID"));

        assertThat(newUser.getOnboardedAt()).isNull();
    }

    @Test
    @DisplayName("없는 질환 코드면 400 INVALID_INPUT, 온보딩도 끝나지 않는다")
    void unknownDiseaseCode() throws Exception {
        request(HEALTH_BODY.formatted("\"NOT_A_DISEASE\"", "2023-05-10"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));

        assertThat(deviceUser.getOnboardedAt()).isNull();
        assertThat(deviceUser.getOnboardingStep()).isEqualTo(2);
    }

    @Test
    @DisplayName("수술 일자가 미래면 400 INVALID_INPUT")
    void futureSurgeryDate() throws Exception {
        request(HEALTH_BODY.formatted("\"HYPERTENSION\"", LocalDate.now().plusDays(1)))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("온보딩을 마친 사용자가 식사 시간을 바꿔도 단계는 3 그대로 (5단계 확인)")
    void mealTimesAfterOnboarding() throws Exception {
        request("{\"skipped\": true}").andExpect(status().isOk());

        mockMvc.perform(put("/api/v1/me/meal-times")
                .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, RAW_TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {"breakfastTime": "07:00", "lunchTime": "12:00", "dinnerTime": "18:00", "bedTime": "21:00"}
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.onboardingStep").value(3));
    }

    private ResultActions request(String body) throws Exception {
        return mockMvc.perform(post(URL)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, RAW_TOKEN)
            .contentType(MediaType.APPLICATION_JSON)
            .content(body));
    }
}
