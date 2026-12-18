package com.yoyak.guardian.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.domain.GuardianLinkStatus;
import com.yoyak.guardian.domain.InviteCode;
import com.yoyak.guardian.dto.GuardianLinkCreateResponse;
import com.yoyak.guardian.dto.GuardianLinkDisconnectResponse;
import com.yoyak.guardian.dto.InviteCodeCreateResponse;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.guardian.repository.GuardianUserReader;
import com.yoyak.guardian.repository.InviteCodeRepository;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.test.util.ReflectionTestUtils;

@ExtendWith(MockitoExtension.class)
class GuardianLinkServiceTest {

    private static final Long PATIENT_ID = 1L;
    private static final Long GUARDIAN_ID = 2L;
    private static final Long OTHER_ID = 3L;

    @Mock
    private InviteCodeRepository inviteCodeRepository;
    @Mock
    private GuardianLinkRepository guardianLinkRepository;
    @Mock
    private GuardianUserReader guardianUserReader;

    private GuardianLinkService service;

    @BeforeEach
    void setUp() {
        service = new GuardianLinkService(inviteCodeRepository, guardianLinkRepository, guardianUserReader);
    }

    private static InviteCode inviteCode(Long ownerId, OffsetDateTime expiresAt, OffsetDateTime revokedAt) {
        InviteCode code = BeanUtilsHelper.newInstance(InviteCode.class);
        ReflectionTestUtils.setField(code, "id", 10L);
        ReflectionTestUtils.setField(code, "ownerId", ownerId);
        ReflectionTestUtils.setField(code, "code", "SOONJA72");
        ReflectionTestUtils.setField(code, "expiresAt", expiresAt);
        ReflectionTestUtils.setField(code, "revokedAt", revokedAt);
        return code;
    }

    private static GuardianLink connectedLink() {
        GuardianLink link = GuardianLink.connect(PATIENT_ID, GUARDIAN_ID, 10L, OffsetDateTime.now());
        ReflectionTestUtils.setField(link, "id", 5L);
        return link;
    }

    @Test
    @DisplayName("초대 코드를 새로 만들면 기존 코드(고정 코드 포함)는 폐기하고, 7일 뒤 만료되는 8자 코드를 준다")
    void createInviteCode() {
        InviteCode fixed = inviteCode(PATIENT_ID, null, null);
        ReflectionTestUtils.setField(fixed, "isFixed", true);
        given(inviteCodeRepository.findAllByOwnerIdAndRevokedAtIsNull(PATIENT_ID)).willReturn(List.of(fixed));
        given(inviteCodeRepository.existsByCode(any())).willReturn(false);
        given(inviteCodeRepository.save(any())).willAnswer(invocation -> invocation.getArgument(0));

        InviteCodeCreateResponse response = service.createInviteCode(PATIENT_ID);

        assertThat(fixed.getRevokedAt()).isNotNull();
        assertThat(response.code()).matches("^[A-HJ-NP-Z2-9]{8}$");
        assertThat(response.isFixed()).isFalse();
        assertThat(Duration.between(OffsetDateTime.now(), response.expiresAt()))
            .isBetween(Duration.ofDays(7).minusMinutes(1), Duration.ofDays(7));
        assertThat(response.expiresAt().getOffset().getTotalSeconds()).isEqualTo(9 * 3600);
    }

    @Test
    @DisplayName("만든 코드가 이미 있으면 다시 만든다")
    void createInviteCodeRetriesOnDuplicate() {
        given(inviteCodeRepository.findAllByOwnerIdAndRevokedAtIsNull(PATIENT_ID)).willReturn(List.of());
        given(inviteCodeRepository.existsByCode(any())).willReturn(true, false);
        given(inviteCodeRepository.save(any())).willAnswer(invocation -> invocation.getArgument(0));

        assertThat(service.createInviteCode(PATIENT_ID).code()).hasSize(8);
    }

    @Test
    @DisplayName("소문자로 입력한 코드도 연결하고, 요청자가 보호자가 된다")
    void connect() {
        given(inviteCodeRepository.findByCode("SOONJA72")).willReturn(Optional.of(inviteCode(PATIENT_ID, null, null)));
        given(guardianUserReader.hasAgreedGuardianShare(PATIENT_ID)).willReturn(true);
        given(guardianLinkRepository.saveAndFlush(any())).willAnswer(invocation -> {
            GuardianLink saved = invocation.getArgument(0);
            ReflectionTestUtils.setField(saved, "id", 5L);
            return saved;
        });
        given(guardianUserReader.findName(PATIENT_ID)).willReturn(Optional.of("김순자"));

        GuardianLinkCreateResponse response = service.connect(GUARDIAN_ID, " soonja72 ");

        assertThat(response.linkId()).isEqualTo(5L);
        assertThat(response.patient().name()).isEqualTo("김순자");
        assertThat(response.connectedAt().getOffset().getTotalSeconds()).isEqualTo(9 * 3600);
    }

    @Test
    @DisplayName("없는 코드, 만료·폐기된 코드, 내 코드는 INVITE_CODE_INVALID")
    void connectInvalidCode() {
        OffsetDateTime past = OffsetDateTime.now().minusDays(1);

        given(inviteCodeRepository.findByCode("NOPE0000")).willReturn(Optional.empty());
        assertErrorCode(() -> service.connect(GUARDIAN_ID, "NOPE0000"), ErrorCode.INVITE_CODE_INVALID);

        given(inviteCodeRepository.findByCode("SOONJA72")).willReturn(Optional.of(inviteCode(PATIENT_ID, past, null)));
        assertErrorCode(() -> service.connect(GUARDIAN_ID, "SOONJA72"), ErrorCode.INVITE_CODE_INVALID);

        given(inviteCodeRepository.findByCode("SOONJA72")).willReturn(Optional.of(inviteCode(PATIENT_ID, null, past)));
        assertErrorCode(() -> service.connect(GUARDIAN_ID, "SOONJA72"), ErrorCode.INVITE_CODE_INVALID);

        given(inviteCodeRepository.findByCode("SOONJA72")).willReturn(Optional.of(inviteCode(PATIENT_ID, null, null)));
        assertErrorCode(() -> service.connect(PATIENT_ID, "SOONJA72"), ErrorCode.INVITE_CODE_INVALID);
    }

    @Test
    @DisplayName("복약자가 보호자 공유에 동의하지 않았으면 GUARDIAN_SHARE_NOT_AGREED")
    void connectWithoutConsent() {
        given(inviteCodeRepository.findByCode("SOONJA72")).willReturn(Optional.of(inviteCode(PATIENT_ID, null, null)));
        given(guardianUserReader.hasAgreedGuardianShare(PATIENT_ID)).willReturn(false);

        assertErrorCode(() -> service.connect(GUARDIAN_ID, "SOONJA72"), ErrorCode.GUARDIAN_SHARE_NOT_AGREED);
    }

    @Test
    @DisplayName("이미 연결이 있거나 동시에 연결돼 DB가 막으면 GUARDIAN_ALREADY_CONNECTED")
    void connectAlreadyConnected() {
        given(inviteCodeRepository.findByCode("SOONJA72")).willReturn(Optional.of(inviteCode(PATIENT_ID, null, null)));
        given(guardianUserReader.hasAgreedGuardianShare(PATIENT_ID)).willReturn(true);

        given(guardianLinkRepository.existsByPatientIdAndLinkStatus(PATIENT_ID, GuardianLinkStatus.CONNECTED))
            .willReturn(true);
        assertErrorCode(() -> service.connect(GUARDIAN_ID, "SOONJA72"), ErrorCode.GUARDIAN_ALREADY_CONNECTED);

        given(guardianLinkRepository.existsByPatientIdAndLinkStatus(PATIENT_ID, GuardianLinkStatus.CONNECTED))
            .willReturn(false);
        given(guardianLinkRepository.saveAndFlush(any())).willThrow(new DataIntegrityViolationException("ux"));
        assertErrorCode(() -> service.connect(GUARDIAN_ID, "SOONJA72"), ErrorCode.GUARDIAN_ALREADY_CONNECTED);
    }

    @Test
    @DisplayName("연결 해제는 DISCONNECTED로 바꾸고 해제한 사용자를 남긴다")
    void disconnect() {
        GuardianLink link = connectedLink();
        given(guardianLinkRepository.findById(5L)).willReturn(Optional.of(link));

        GuardianLinkDisconnectResponse response = service.disconnect(PATIENT_ID, 5L);

        assertThat(response.linkStatus()).isEqualTo(GuardianLinkStatus.DISCONNECTED);
        assertThat(response.disconnectedAt()).isNotNull();
        assertThat(link.getDisconnectedById()).isEqualTo(PATIENT_ID);
    }

    @Test
    @DisplayName("연결 해제 오류: 없는 연결 404, 당사자 아님 403, 이미 해제 409")
    void disconnectErrors() {
        given(guardianLinkRepository.findById(99L)).willReturn(Optional.empty());
        assertErrorCode(() -> service.disconnect(PATIENT_ID, 99L), ErrorCode.LINK_NOT_FOUND);

        GuardianLink link = connectedLink();
        given(guardianLinkRepository.findById(5L)).willReturn(Optional.of(link));
        assertErrorCode(() -> service.disconnect(OTHER_ID, 5L), ErrorCode.FORBIDDEN);

        link.disconnect(GUARDIAN_ID, OffsetDateTime.now());
        assertErrorCode(() -> service.disconnect(PATIENT_ID, 5L), ErrorCode.ALREADY_DISCONNECTED);
    }

    private static void assertErrorCode(Runnable action, ErrorCode expected) {
        assertThatThrownBy(action::run)
            .isInstanceOf(BusinessException.class)
            .extracting(e -> ((BusinessException) e).getErrorCode())
            .isEqualTo(expected);
    }

    // protected 기본 생성자로 테스트용 엔티티를 만든다
    private static final class BeanUtilsHelper {
        static <T> T newInstance(Class<T> type) {
            return org.springframework.beans.BeanUtils.instantiateClass(type);
        }
    }
}
