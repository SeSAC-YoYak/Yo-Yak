package com.yoyak.medication;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.yoyak.common.client.PrescriptionRecognitionResult;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import jakarta.persistence.EntityManager;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

@SpringBootTest
@Transactional
class RegistrationDraftServiceTest {

    @Autowired
    private RegistrationDraftService registrationDraftService;

    @Autowired
    private RegistrationDraftRepository registrationDraftRepository;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @Autowired
    private GuardianLinkRepository guardianLinkRepository;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private EntityManager entityManager;

    private Long guardianId;
    private Long patientId;

    @BeforeEach
    void setUp() {
        guardianId = saveUser("draft-guardian-token");
        patientId = saveUser("draft-patient-token");
    }

    @Test
    @DisplayName("등록 대상이 없거나 본인이면 본인 ID를 돌려준다")
    void resolveSelf() {
        assertThat(registrationDraftService.resolveTargetUserId(guardianId, null)).isEqualTo(guardianId);
        assertThat(registrationDraftService.resolveTargetUserId(guardianId, guardianId)).isEqualTo(guardianId);
    }

    @Test
    @DisplayName("연결된 부모님이면 부모님 ID를 돌려준다")
    void resolveConnectedPatient() {
        connect();

        assertThat(registrationDraftService.resolveTargetUserId(guardianId, patientId)).isEqualTo(patientId);
    }

    @Test
    @DisplayName("연결한 적이 없거나, 해제했거나, 다른 사람이면 GUARDIAN_NOT_CONNECTED")
    void resolveNotConnected() {
        expectNotConnected(guardianId, patientId);

        GuardianLink guardianLink = connect();
        expectNotConnected(guardianId, saveUser("draft-other-token"));

        guardianLink.disconnect(patientId, OffsetDateTime.now());
        guardianLinkRepository.flush();
        expectNotConnected(guardianId, patientId);
    }

    @Test
    @DisplayName("부모님이 거꾸로 보호자의 약을 등록할 수는 없다")
    void resolveReversed() {
        connect();

        expectNotConnected(patientId, guardianId);
    }

    @Test
    @DisplayName("인식 결과를 draftJson version 1 형식으로 저장하고, 못 읽은 값은 null로 남긴다")
    void saveRecognition() {
        Long draftId = registrationDraftService.saveRecognition(guardianId, guardianId, result("가나정"));

        RegistrationDraft draft = reload(draftId);
        assertThat(draft.getDraftSource()).isEqualTo(DraftSource.ENVELOPE);
        assertThat(draft.getCurrentStep()).isEqualTo("SCR-012");
        assertExpiresInOneHour(draft);

        JsonNode draftJson = objectMapper.readTree(draft.getDraftJson());
        assertThat(draftJson.path("version").asInt()).isEqualTo(1);
        assertThat(draftJson.path("search").isNull()).isTrue();
        assertThat(draftJson.path("schedule").isNull()).isTrue();

        JsonNode envelope = draftJson.path("envelope");
        assertThat(envelope.path("dispensedDate").asString()).isEqualTo("2026-12-21");
        assertThat(envelope.path("prescriptionName").asString()).isEmpty();

        JsonNode medications = envelope.path("medications");
        assertThat(medications.get(0).path("recognizedName").asString()).isEqualTo("가나정");
        assertThat(medications.get(0).path("doseAmount").decimalValue()).isEqualByComparingTo("0.5");
        assertThat(medications.get(0).at("/timings/0/slotType").asString()).isEqualTo("BREAKFAST");
        assertThat(medications.get(2).path("itemSeq").isNull()).isTrue();
        assertThat(medications.get(2).path("dailyFrequency").isNull()).isTrue();
    }

    @Test
    @DisplayName("그대로 찾은 약(MATCHED)만 이름을 확인한 것으로 저장한다")
    void nameConfirmedOnlyWhenMatched() {
        Long draftId = registrationDraftService.saveRecognition(guardianId, guardianId, result("가나정"));

        JsonNode medications = objectMapper.readTree(reload(draftId).getDraftJson()).at("/envelope/medications");
        assertThat(medications.get(0).path("nameConfirmed").asBoolean()).isTrue();
        assertThat(medications.get(1).path("nameConfirmed").asBoolean()).isFalse();
        assertThat(medications.get(2).path("nameConfirmed").asBoolean()).isFalse();
    }

    @Test
    @DisplayName("다시 저장하면 같은 행을 덮어쓰고, 지난 만료 시각도 지금부터 1시간으로 바꾼다")
    void overwrite() {
        Long firstId = registrationDraftService.saveRecognition(guardianId, guardianId, result("가나정"));
        reload(firstId).write(DraftSource.SEARCH, "SCR-013", "{\"version\":1}", OffsetDateTime.now().minusHours(3));

        Long secondId = registrationDraftService.saveRecognition(guardianId, guardianId, result("새로읽은정"));

        assertThat(secondId).isEqualTo(firstId);
        RegistrationDraft draft = reload(secondId);
        assertThat(draft.getDraftSource()).isEqualTo(DraftSource.ENVELOPE);
        assertThat(draft.getCurrentStep()).isEqualTo("SCR-012");
        assertThat(draft.getDraftJson()).contains("새로읽은정").doesNotContain("가나정");
        assertExpiresInOneHour(draft);
    }

    @Test
    @DisplayName("보호자의 본인 등록과 부모님 대신 등록은 따로 저장한다")
    void separateDraftPerTarget() {
        Long ownId = registrationDraftService.saveRecognition(guardianId, guardianId, result("본인정"));
        Long proxyId = registrationDraftService.saveRecognition(guardianId, patientId, result("부모님정"));

        assertThat(proxyId).isNotEqualTo(ownId);
        assertThat(reload(ownId).getDraftJson()).contains("본인정");
        RegistrationDraft proxyDraft = reload(proxyId);
        assertThat(proxyDraft.getDeviceUser().getId()).isEqualTo(guardianId);
        assertThat(proxyDraft.getTargetUser().getId()).isEqualTo(patientId);
        assertThat(proxyDraft.getDraftJson()).contains("부모님정");
    }

    private void expectNotConnected(Long deviceUserId, Long targetUserId) {
        assertThatThrownBy(() -> registrationDraftService.resolveTargetUserId(deviceUserId, targetUserId))
            .isInstanceOf(BusinessException.class)
            .extracting("errorCode")
            .isEqualTo(ErrorCode.GUARDIAN_NOT_CONNECTED);
    }

    private static void assertExpiresInOneHour(RegistrationDraft draft) {
        assertThat(draft.getExpiresAt()).isBetween(
            OffsetDateTime.now().plusMinutes(59), OffsetDateTime.now().plusMinutes(61));
    }

    private Long saveUser(String token) {
        return deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(token))).getId();
    }

    private GuardianLink connect() {
        return guardianLinkRepository.saveAndFlush(
            GuardianLink.connect(patientId, guardianId, null, OffsetDateTime.now()));
    }

    // DB에 저장된 값을 다시 읽는다
    private RegistrationDraft reload(Long draftId) {
        entityManager.flush();
        entityManager.clear();
        return registrationDraftRepository.findById(draftId).orElseThrow();
    }

    // 그대로 찾은 약, 이름을 고친 약, 못 찾은 약
    private static PrescriptionRecognitionResult result(String firstName) {
        return new PrescriptionRecognitionResult(LocalDate.of(2026, 12, 21), List.of(
            item("m1", firstName, "MATCHED", "200610660", new BigDecimal("0.5"), 3),
            item("m2", "다라정", "CORRECTED", "202106092", BigDecimal.ONE, 3),
            item("m3", "마바정", "NOT_FOUND", null, null, null)));
    }

    private static PrescriptionRecognitionResult.Item item(String tempId, String recognizedName, String nameStatus,
                                                           String itemSeq, BigDecimal doseAmount,
                                                           Integer dailyFrequency) {
        return new PrescriptionRecognitionResult.Item(tempId, recognizedName, nameStatus, itemSeq, null, List.of(),
            doseAmount, "정", dailyFrequency, 3,
            List.of(new PrescriptionRecognitionResult.Timing("AFTER_MEAL", "BREAKFAST", 30)));
    }
}
