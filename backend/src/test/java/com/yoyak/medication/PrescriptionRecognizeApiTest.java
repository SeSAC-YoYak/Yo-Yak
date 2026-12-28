package com.yoyak.medication;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.common.client.AiServerClient;
import com.yoyak.common.client.PrescriptionRecognitionResult;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import jakarta.persistence.EntityManager;
import jakarta.servlet.Filter;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

@SpringBootTest
@Transactional
class PrescriptionRecognizeApiTest {

    private static final String TOKEN = "recognize-guardian-token";
    private static final byte[] JPEG = {(byte) 0xFF, (byte) 0xD8, (byte) 0xFF, 1};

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

    @Autowired
    private RegistrationDraftRepository registrationDraftRepository;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private EntityManager entityManager;

    @MockitoBean
    private AiServerClient aiServerClient;

    private MockMvc mockMvc;
    private DeviceUser guardian;
    private DeviceUser patient;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context).addFilters(springSecurityFilterChain).build();
        guardian = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(TOKEN)));
        patient = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash("recognize-patient-token")));
        given(aiServerClient.recognizePrescription(any(), any())).willReturn(result());
    }

    @Test
    @DisplayName("REG-01 인식 결과를 돌려주고 작성 중 등록을 version 1 형식으로 저장한다")
    void recognize() throws Exception {
        upload(null, image(JPEG))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.draftId").isNumber())
            .andExpect(jsonPath("$.data.dispensedDate").value("2026-12-21"))
            .andExpect(jsonPath("$.data.medications[0].itemSeq").value("200610660"))
            .andExpect(jsonPath("$.data.medications[1].itemSeq").isEmpty());

        verify(aiServerClient).recognizePrescription(JPEG, MediaType.IMAGE_JPEG);
        RegistrationDraft draft = findDraft(guardian);
        assertThat(draft.getDraftSource()).isEqualTo(DraftSource.ENVELOPE);
        assertThat(draft.getCurrentStep()).isEqualTo("SCR-012");
        assertThat(draft.getExpiresAt()).isBetween(
            OffsetDateTime.now().plusMinutes(59), OffsetDateTime.now().plusMinutes(61));

        JsonNode draftJson = objectMapper.readTree(draft.getDraftJson());
        assertThat(draftJson.path("version").asInt()).isEqualTo(1);
        assertThat(draftJson.at("/envelope/prescriptionName").asString()).isEmpty();
        assertThat(draftJson.at("/envelope/medications/0/nameConfirmed").asBoolean()).isTrue();
        assertThat(draftJson.at("/envelope/medications/1/nameConfirmed").asBoolean()).isFalse();
    }

    @Test
    @DisplayName("REG-01 다시 인식하면 새로 만들지 않고 덮어쓴다")
    void recognizeAgain() throws Exception {
        upload(null, image(JPEG)).andExpect(status().isOk());
        Long firstId = findDraft(guardian).getId();

        upload(null, image(JPEG)).andExpect(status().isOk());

        assertThat(findDraft(guardian).getId()).isEqualTo(firstId);
    }

    @Test
    @DisplayName("REG-01 연결된 부모님 약은 대신 읽을 수 있고, 작성자는 보호자로 남는다")
    void recognizeForPatient() throws Exception {
        guardianLinkRepository.save(
            GuardianLink.connect(patient.getId(), guardian.getId(), null, OffsetDateTime.now()));

        upload(patient.getId(), image(JPEG)).andExpect(status().isOk());

        assertThat(findDraft(patient).getDeviceUser().getId()).isEqualTo(guardian.getId());
    }

    @Test
    @DisplayName("REG-01 연결되지 않은 사람의 약이면 403이고 사진을 AI로 보내지 않는다")
    void notConnected() throws Exception {
        upload(patient.getId(), image(JPEG))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("GUARDIAN_NOT_CONNECTED"));

        verify(aiServerClient, never()).recognizePrescription(any(), any());
    }

    @Test
    @DisplayName("REG-01 사진이 없거나 2장이거나 JPG·PNG가 아니면 INVALID_IMAGE")
    void invalidImage() throws Exception {
        expectInvalidImage(upload(null));
        expectInvalidImage(upload(null, image(JPEG), image(JPEG)));
        expectInvalidImage(upload(null, image("GIF89a".getBytes())));
        expectInvalidImage(upload(null, image(new byte[0])));

        verify(aiServerClient, never()).recognizePrescription(any(), any());
    }

    @Test
    @DisplayName("REG-01 약을 못 읽으면 RECOGNITION_FAILED이고 작성 중 등록을 만들지 않는다")
    void recognitionFailed() throws Exception {
        given(aiServerClient.recognizePrescription(any(), any()))
            .willThrow(new BusinessException(ErrorCode.RECOGNITION_FAILED));

        upload(null, image(JPEG))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("RECOGNITION_FAILED"));

        assertThat(registrationDraftRepository
            .findByDeviceUserIdAndTargetUserId(guardian.getId(), guardian.getId())).isEmpty();
    }

    private void expectInvalidImage(ResultActions actions) throws Exception {
        actions.andExpect(status().isBadRequest()).andExpect(jsonPath("$.errorCode").value("INVALID_IMAGE"));
    }

    private RegistrationDraft findDraft(DeviceUser targetUser) {
        entityManager.flush();
        entityManager.clear();
        return registrationDraftRepository
            .findByDeviceUserIdAndTargetUserId(guardian.getId(), targetUser.getId()).orElseThrow();
    }

    private static MockMultipartFile image(byte[] bytes) {
        return new MockMultipartFile("image", "photo.jpg", "image/jpeg", bytes);
    }

    private ResultActions upload(Long targetUserId, MockMultipartFile... images) throws Exception {
        var request = multipart("/api/v1/prescriptions/recognize");
        for (MockMultipartFile image : images) {
            request.file(image);
        }
        if (targetUserId != null) {
            request.param("targetUserId", String.valueOf(targetUserId));
        }
        request.header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, TOKEN);
        return mockMvc.perform(request);
    }

    private static PrescriptionRecognitionResult result() {
        return new PrescriptionRecognitionResult(LocalDate.of(2026, 12, 21), List.of(
            new PrescriptionRecognitionResult.Item("m1", "가나정5mg", "MATCHED", "200610660", "가나정5밀리그램",
                List.of(), new BigDecimal("0.5"), "정", 3, 3,
                List.of(new PrescriptionRecognitionResult.Timing("AFTER_MEAL", "BREAKFAST", 30))),
            new PrescriptionRecognitionResult.Item("m2", "다라정", "NOT_FOUND", null, null,
                List.of(), null, null, null, null, List.of())));
    }
}
