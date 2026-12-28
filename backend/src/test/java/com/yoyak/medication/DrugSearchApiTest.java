package com.yoyak.medication;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.BDDMockito.given;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.common.client.AiServerClient;
import com.yoyak.common.client.DrugSearchResult;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import jakarta.servlet.Filter;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

@SpringBootTest
@Transactional
class DrugSearchApiTest {

    private static final String TOKEN = "drug-search-token";

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @MockitoBean
    private AiServerClient aiServerClient;

    private MockMvc mockMvc;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context).addFilters(springSecurityFilterChain).build();
        deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(TOKEN)));
    }

    @Test
    @DisplayName("REG-05 type과 limit을 안 보내면 OTC, 10개로 검색하고 결과를 그대로 돌려준다")
    void searchWithDefaults() throws Exception {
        given(aiServerClient.searchDrugs("타이래놀", "OTC", 10)).willReturn(new DrugSearchResult(
            "타이래놀", true, "타이레놀", List.of(new DrugSearchResult.Item(
                "202106092", "타이레놀정500밀리그램", "제약", "OTC", List.of("아세트아미노펜"), 0.82))));

        search("타이래놀", null, null)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.isCorrected").value(true))
            .andExpect(jsonPath("$.data.correctedQuery").value("타이레놀"))
            .andExpect(jsonPath("$.data.results[0].itemSeq").value("202106092"));
    }

    @Test
    @DisplayName("REG-05 검색어가 비었거나 50자를 넘거나, type·limit이 잘못되면 400이고 AI를 부르지 않는다")
    void invalidInput() throws Exception {
        expectInvalid(search(" ", null, null));
        expectInvalid(search("가".repeat(51), null, null));
        expectInvalid(search("약", "ETC", null));
        expectInvalid(search("약", null, "21"));

        verify(aiServerClient, never()).searchDrugs(any(), any(), anyInt());
    }

    @Test
    @DisplayName("REG-05 기기 토큰이 없으면 401")
    void withoutToken() throws Exception {
        mockMvc.perform(get("/api/v1/drugs/search").param("q", "약")).andExpect(status().isUnauthorized());
    }

    private void expectInvalid(ResultActions actions) throws Exception {
        actions.andExpect(status().isBadRequest()).andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    private ResultActions search(String q, String type, String limit) throws Exception {
        var request = get("/api/v1/drugs/search")
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, TOKEN)
            .param("q", q);
        if (type != null) {
            request.param("type", type);
        }
        if (limit != null) {
            request.param("limit", limit);
        }
        return mockMvc.perform(request);
    }
}
