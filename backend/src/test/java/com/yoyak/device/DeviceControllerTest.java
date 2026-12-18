package com.yoyak.device;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.jayway.jsonpath.JsonPath;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

@SpringBootTest
@Transactional
class DeviceControllerTest {

    @Autowired
    private WebApplicationContext context;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    private MockMvc mockMvc;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
    }

    @Test
    @DisplayName("기기 계정을 만들면 201과 토큰·온보딩 0단계를 돌려주고, DB에는 해시만 저장한다")
    void createDevice() throws Exception {
        String body = mockMvc.perform(post("/api/v1/devices"))
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.message").value("시작할게요."))
            .andExpect(jsonPath("$.data.deviceToken").isNotEmpty())
            .andExpect(jsonPath("$.data.onboardingStep").value(0))
            .andReturn().getResponse().getContentAsString();

        String rawToken = JsonPath.read(body, "$.data.deviceToken");
        DeviceUser saved = deviceUserRepository.findByDeviceTokenHash(deviceTokenProvider.hash(rawToken))
            .orElseThrow();

        assertThat(saved.getDeviceTokenHash()).hasSize(64).isNotEqualTo(rawToken);
        assertThat(saved.getOnboardingStep()).isZero();
    }
}
