package com.yoyak.device;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import jakarta.servlet.Filter;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.List;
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
class OnboardingConsentTest {

    private static final String RAW_TOKEN = "onboarding-test-token";
    private static final String URL = "/api/v1/onboarding/consent";

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private UserConsentRepository userConsentRepository;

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
    @DisplayName("동의 4개와 이름·생년월일을 저장하고 온보딩 1단계가 된다")
    void saveConsent() throws Exception {
        request(true, true, "김순자", "1954-03-02")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.message").value("저장했어요."))
            .andExpect(jsonPath("$.data.onboardingStep").value(1));

        assertThat(deviceUser.getName()).isEqualTo("김순자");
        assertThat(deviceUser.getBirthDate()).isEqualTo(LocalDate.of(1954, 3, 2));
        assertThat(userConsentRepository.findAllByDeviceUserId(deviceUser.getId())).hasSize(4);
    }

    @Test
    @DisplayName("필수 동의가 하나라도 false면 400 CONSENT_REQUIRED, 아무것도 저장하지 않는다")
    void requiredConsentMissing() throws Exception {
        request(false, true, "김순자", "1954-03-02")
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.message").value("필수 항목에 동의해 주세요."))
            .andExpect(jsonPath("$.errorCode").value("CONSENT_REQUIRED"));

        assertThat(deviceUser.getName()).isNull();
        assertThat(userConsentRepository.findAllByDeviceUserId(deviceUser.getId())).isEmpty();
    }

    @Test
    @DisplayName("이름이 51자면 400 INVALID_INPUT")
    void nameTooLong() throws Exception {
        request(true, true, "가".repeat(51), "1954-03-02")
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("생년월일이 내일이면 400 INVALID_INPUT")
    void futureBirthDate() throws Exception {
        request(true, true, "김순자", LocalDate.now().plusDays(1).toString())
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("다시 부르면 행을 늘리지 않고 값을 덮어쓴다")
    void overwrite() throws Exception {
        request(true, true, "김순자", "1954-03-02").andExpect(status().isOk());
        request(true, false, "김영희", "1955-01-01").andExpect(status().isOk());

        List<UserConsent> consents = userConsentRepository.findAllByDeviceUserId(deviceUser.getId());
        UserConsent guardianShare = consents.stream()
            .filter(consent -> consent.getConsentType() == ConsentType.GUARDIAN_SHARE)
            .findFirst().orElseThrow();

        assertThat(consents).hasSize(4);
        assertThat(guardianShare.isAgreed()).isFalse();
        assertThat(deviceUser.getName()).isEqualTo("김영희");
    }

    private ResultActions request(boolean terms, boolean guardianShare, String name, String birthDate)
        throws Exception {
        String body = """
            {
              "termsVersion": "v1",
              "consents": {"terms": %s, "privacy": true, "sensitive": true, "guardianShare": %s},
              "name": "%s",
              "birthDate": "%s"
            }
            """.formatted(terms, guardianShare, name, birthDate);

        return mockMvc.perform(post(URL)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, RAW_TOKEN)
            .contentType(MediaType.APPLICATION_JSON)
            .content(body));
    }
}
