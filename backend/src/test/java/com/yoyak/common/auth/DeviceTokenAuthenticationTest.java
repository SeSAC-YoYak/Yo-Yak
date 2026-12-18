package com.yoyak.common.auth;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import jakarta.servlet.Filter;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.context.WebApplicationContext;

@SpringBootTest
@Transactional
@Import(DeviceTokenAuthenticationTest.TestController.class)
class DeviceTokenAuthenticationTest {

    private static final String RAW_TOKEN = "test-device-token";

    @Autowired
    private WebApplicationContext context;

    // 시큐리티 필터 줄 전체. MockMvc에 직접 넣어야 테스트에서도 필터가 돈다
    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    private MockMvc mockMvc;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
    }

    @Test
    @DisplayName("토큰이 없으면 401 DEVICE_TOKEN_INVALID")
    void noToken() throws Exception {
        mockMvc.perform(get("/api/v1/test/me"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.success").value(false))
            .andExpect(jsonPath("$.message").value("처음부터 다시 시작해 주세요."))
            .andExpect(jsonPath("$.errorCode").value("DEVICE_TOKEN_INVALID"));
    }

    @Test
    @DisplayName("DB에 없는 토큰이면 401 DEVICE_TOKEN_INVALID")
    void wrongToken() throws Exception {
        mockMvc.perform(get("/api/v1/test/me").header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, "wrong"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.errorCode").value("DEVICE_TOKEN_INVALID"));
    }

    @Test
    @DisplayName("맞는 토큰이면 통과하고 Controller가 deviceUserId를 받는다")
    void validToken() throws Exception {
        DeviceUser deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(RAW_TOKEN)));

        mockMvc.perform(get("/api/v1/test/me").header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, RAW_TOKEN))
            .andExpect(status().isOk())
            .andExpect(content().string(String.valueOf(deviceUser.getId())));
    }

    @Test
    @DisplayName("기기 계정 생성(POST /api/v1/devices)은 토큰 없이 통과한다")
    void createDeviceWithoutToken() throws Exception {
        mockMvc.perform(post("/api/v1/devices"))
            .andExpect(status().isCreated());
    }

    // 현재 사용자 ID가 Controller까지 오는지 보려는 테스트 전용 주소
    @RestController
    static class TestController {

        @GetMapping("/api/v1/test/me")
        Long me(@AuthenticationPrincipal Long deviceUserId) {
            return deviceUserId;
        }
    }
}
