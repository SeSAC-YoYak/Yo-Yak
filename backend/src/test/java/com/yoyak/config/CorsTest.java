package com.yoyak.config;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.options;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import jakarta.servlet.Filter;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.HttpHeaders;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.context.WebApplicationContext;

// 브라우저는 본 요청 전에 OPTIONS로 "불러도 되는지" 먼저 물어본다(preflight)
@SpringBootTest(properties = "app.cors-allowed-origins=http://localhost:3000,https://yoyak.example.com")
class CorsTest {

    private static final String URL = "/api/v1/records";
    private static final String FRONT = "http://localhost:3000";
    private static final String DEPLOYED_FRONT = "https://yoyak.example.com";
    private static final String UNKNOWN = "http://unknown.example.com";

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    private MockMvc mockMvc;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context).addFilters(springSecurityFilterChain).build();
    }

    @Test
    @DisplayName("허용한 주소는 토큰 없이도 사전 확인(OPTIONS)을 통과한다. 여러 주소를 쉼표로 넣을 수 있다")
    void preflightAllowed() throws Exception {
        for (String origin : new String[]{FRONT, DEPLOYED_FRONT}) {
            mockMvc.perform(options(URL)
                    .header(HttpHeaders.ORIGIN, origin)
                    .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "PUT")
                    .header(HttpHeaders.ACCESS_CONTROL_REQUEST_HEADERS, "content-type,x-device-token"))
                .andExpect(status().isOk())
                .andExpect(header().string(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN, origin));
        }
    }

    @Test
    @DisplayName("허용하지 않은 주소는 사전 확인에서 막는다")
    void preflightRejected() throws Exception {
        mockMvc.perform(options(URL)
                .header(HttpHeaders.ORIGIN, UNKNOWN)
                .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "GET"))
            .andExpect(status().isForbidden())
            .andExpect(header().doesNotExist(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN));
    }

    @Test
    @DisplayName("401 응답에도 허용 주소가 붙어 화면이 오류 내용을 읽을 수 있고, 인증은 그대로 필요하다")
    void unauthorizedHasCorsHeader() throws Exception {
        mockMvc.perform(get(URL).header(HttpHeaders.ORIGIN, FRONT))
            .andExpect(status().isUnauthorized())
            .andExpect(header().string(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN, FRONT));
    }
}
