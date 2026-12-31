package com.yoyak.medication;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.BDDMockito.given;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.common.client.AiServerClient;
import com.yoyak.common.client.DosageLimitResult;
import com.yoyak.common.client.DrugInfoResult;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import jakarta.servlet.Filter;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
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
class DrugConfirmApiTest {

    private static final String TOKEN = "drug-confirm-token";
    private static final String GUARDIAN_TOKEN = "drug-confirm-guardian-token";
    private static final String ITEM_SEQ = "202106092";
    private static final String SOURCE_NAME = "식약처 의약품개요정보(e약은요)";
    private static final LocalDate TODAY = LocalDate.now(ClockConfig.KST);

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
    private GuardianLinkRepository guardianLinkRepository;

    @MockitoBean
    private AiServerClient aiServerClient;

    private MockMvc mockMvc;
    private DeviceUser patient;
    private DeviceUser guardian;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        // 내일이 생일이라 아직 만 71세
        patient = saveUser(TOKEN, TODAY.minusYears(72).plusDays(1));
        // 오늘이 생일이라 만 45세
        guardian = saveUser(GUARDIAN_TOKEN, TODAY.minusYears(45));
    }

    @Test
    @DisplayName("REG-06 약 정보와 내 만 나이에 맞는 허가 용법 범위를 돌려준다")
    void confirm() throws Exception {
        givenDrug("1회 1~2정씩 1일 3~4회");
        givenDosageLimit(71);

        confirm(TOKEN, ITEM_SEQ, null)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.itemSeq").value(ITEM_SEQ))
            .andExpect(jsonPath("$.data.etcOtc").value("OTC"))
            .andExpect(jsonPath("$.data.ingredients[0].ingredientName").value("아세트아미노펜"))
            .andExpect(jsonPath("$.data.ingredients[0].itemNameAmount").value(500))
            .andExpect(jsonPath("$.data.usageText").value("1회 1~2정씩 1일 3~4회"))
            .andExpect(jsonPath("$.data.usageSourceName").value(SOURCE_NAME))
            .andExpect(jsonPath("$.data.dosageLimit.doseMax").value(2))
            .andExpect(jsonPath("$.data.dosageLimit.freqMax").value(4))
            .andExpect(jsonPath("$.data.dosageLimit.dailyMaxUnit").value("정"));
    }

    @Test
    @DisplayName("REG-06 대신 등록이면 보호자가 아니라 부모님 나이로 확인한다")
    void confirmForPatient() throws Exception {
        guardianLinkRepository.save(
            GuardianLink.connect(patient.getId(), guardian.getId(), null, OffsetDateTime.now()));
        givenDrug("1회 1~2정");
        givenDosageLimit(71);

        confirm(GUARDIAN_TOKEN, ITEM_SEQ, patient.getId())
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.dosageLimit.doseMax").value(2));

        verify(aiServerClient).getDosageLimit(ITEM_SEQ, 71);
    }

    @Test
    @DisplayName("REG-06 연결되지 않은 사람의 약이면 403이고 AI 서버를 부르지 않는다")
    void notConnected() throws Exception {
        confirm(GUARDIAN_TOKEN, ITEM_SEQ, patient.getId())
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("GUARDIAN_NOT_CONNECTED"));

        verifyNoInteractions(aiServerClient);
    }

    @Test
    @DisplayName("REG-06 나이에 맞는 범위가 없거나 문구가 없으면 null로 돌려준다")
    void withoutLimit() throws Exception {
        givenDrug(null);
        given(aiServerClient.getDosageLimit(ITEM_SEQ, 71)).willReturn(new DosageLimitResult(null));

        confirm(TOKEN, ITEM_SEQ, null)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.dosageLimit").isEmpty())
            .andExpect(jsonPath("$.data.usageText").isEmpty())
            .andExpect(jsonPath("$.data.usageSourceName").isEmpty());
    }

    @Test
    @DisplayName("REG-06 생년월일이 없으면 범위를 묻지 않고 dosageLimit을 null로 돌려준다")
    void withoutBirthDate() throws Exception {
        saveUser("no-birth-date-token", null);
        givenDrug("1회 1~2정");

        confirm("no-birth-date-token", ITEM_SEQ, null)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.dosageLimit").isEmpty());

        verify(aiServerClient, never()).getDosageLimit(any(), anyInt());
    }

    @Test
    @DisplayName("REG-06 없는 약은 404, AI 서버가 실패하면 503")
    void aiServerErrors() throws Exception {
        given(aiServerClient.getDrugInfo("999999999")).willThrow(new BusinessException(ErrorCode.DRUG_NOT_FOUND));
        givenDrug("1회 1~2정");
        given(aiServerClient.getDosageLimit(ITEM_SEQ, 71)).willThrow(new BusinessException(ErrorCode.AI_UNAVAILABLE));

        confirm(TOKEN, "999999999", null)
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("DRUG_NOT_FOUND"))
            .andExpect(jsonPath("$.message").value("의약품 정보에서 찾지 못했어요. 약사에게 확인해 주세요."));
        confirm(TOKEN, ITEM_SEQ, null)
            .andExpect(status().isServiceUnavailable())
            .andExpect(jsonPath("$.errorCode").value("AI_UNAVAILABLE"));
    }

    @ParameterizedTest
    @ValueSource(strings = {"12345678", "1234567890", "20210609a"})
    @DisplayName("REG-06 품목기준코드가 숫자 9자리가 아니면 400이고 AI 서버를 부르지 않는다")
    void invalidItemSeq(String itemSeq) throws Exception {
        confirm(TOKEN, itemSeq, null)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));

        verifyNoInteractions(aiServerClient);
    }

    @Test
    @DisplayName("REG-06 기기 토큰이 없으면 401")
    void withoutToken() throws Exception {
        mockMvc.perform(get("/api/v1/drugs/{itemSeq}", ITEM_SEQ)).andExpect(status().isUnauthorized());
    }

    private void givenDrug(String usage) {
        given(aiServerClient.getDrugInfo(ITEM_SEQ)).willReturn(new DrugInfoResult(
            ITEM_SEQ, "타이레놀정500밀리그람(아세트아미노펜)", "OTC",
            List.of(new DrugInfoResult.Ingredient("M1", "아세트아미노펜", new BigDecimal("500"), new BigDecimal("500"),
                new BigDecimal("500"), "mg", BigDecimal.ONE, "정")),
            new DrugInfoResult.Info(usage), new DrugInfoResult.Source(SOURCE_NAME)));
    }

    private void givenDosageLimit(int age) {
        given(aiServerClient.getDosageLimit(ITEM_SEQ, age)).willReturn(new DosageLimitResult(
            new DosageLimitResult.Range(BigDecimal.ONE, new BigDecimal("2"), "정", 3, 4, new BigDecimal("8"), "정")));
    }

    private DeviceUser saveUser(String token, LocalDate birthDate) {
        DeviceUser deviceUser = DeviceUser.create(deviceTokenProvider.hash(token));
        if (birthDate != null) {
            deviceUser.saveBasicInfo("시험 사용자", birthDate);
        }
        return deviceUserRepository.save(deviceUser);
    }

    private ResultActions confirm(String token, String itemSeq, Long targetUserId) throws Exception {
        var request = get("/api/v1/drugs/{itemSeq}", itemSeq)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token);
        if (targetUserId != null) {
            request.param("targetUserId", targetUserId.toString());
        }
        return mockMvc.perform(request);
    }
}
