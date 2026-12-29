package com.yoyak.medication;

import com.yoyak.common.client.PrescriptionRecognitionResult;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLinkStatus;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import java.time.Clock;
import java.time.OffsetDateTime;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

@Service
@RequiredArgsConstructor
public class RegistrationDraftService {

    private static final int DRAFT_VERSION = 1;
    // 약봉투 확인 화면
    private static final String ENVELOPE_CONFIRM_STEP = "SCR-012";
    private static final String MATCHED = "MATCHED";

    private final RegistrationDraftRepository registrationDraftRepository;
    private final DeviceUserRepository deviceUserRepository;
    private final GuardianLinkRepository guardianLinkRepository;
    private final ObjectMapper objectMapper;
    private final Clock clock;

    // 등록 대상 ID. 없으면 본인, 있으면 지금 연결된 부모님이어야 한다
    @Transactional(readOnly = true)
    public Long resolveTargetUserId(Long deviceUserId, Long targetUserId) {
        if (targetUserId == null || targetUserId.equals(deviceUserId)) {
            return deviceUserId;
        }
        return guardianLinkRepository.findByGuardianIdAndLinkStatus(deviceUserId, GuardianLinkStatus.CONNECTED)
            .filter(guardianLink -> guardianLink.getPatientId().equals(targetUserId))
            .orElseThrow(() -> new BusinessException(ErrorCode.GUARDIAN_NOT_CONNECTED))
            .getPatientId();
    }

    // REG-01. 인식 결과를 작성 중 등록으로 저장하고 draftId를 돌려준다
    @Transactional
    public Long saveRecognition(Long deviceUserId, Long targetUserId, PrescriptionRecognitionResult result) {
        RegistrationDraft draft = registrationDraftRepository
            .findByDeviceUserIdAndTargetUserId(deviceUserId, targetUserId)
            .orElseGet(() -> RegistrationDraft.create(
                deviceUserRepository.getReferenceById(deviceUserId),
                deviceUserRepository.getReferenceById(targetUserId)));
        draft.write(DraftSource.ENVELOPE, ENVELOPE_CONFIRM_STEP, toDraftJson(result), OffsetDateTime.now(clock));

        return registrationDraftRepository.save(draft).getId();
    }

    // REG-03 draftJson 형식 version 1. 처방 이름은 사용자가 정하므로 비워 둔다
    private String toDraftJson(PrescriptionRecognitionResult result) {
        ObjectNode envelope = objectMapper.valueToTree(result);
        envelope.put("prescriptionName", "");
        ArrayNode medications = (ArrayNode) envelope.get("medications");
        medications.forEach(medication -> ((ObjectNode) medication)
            .put("nameConfirmed", MATCHED.equals(medication.path("nameStatus").asString())));

        ObjectNode draftJson = objectMapper.createObjectNode();
        draftJson.put("version", DRAFT_VERSION);
        draftJson.set("envelope", envelope);
        draftJson.putNull("search");
        draftJson.putNull("schedule");
        return objectMapper.writeValueAsString(draftJson);
    }
}
