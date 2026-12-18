package com.yoyak.guardian.service;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.domain.GuardianLinkStatus;
import com.yoyak.guardian.domain.InviteCode;
import com.yoyak.guardian.dto.GuardianLinkCreateResponse;
import com.yoyak.guardian.dto.InviteCodeCreateResponse;
import com.yoyak.guardian.dto.GuardianLinkDisconnectResponse;
import com.yoyak.guardian.dto.InviteCodeResponse;
import com.yoyak.guardian.dto.MyGuardianLinkResponse;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.guardian.repository.GuardianUserReader;
import com.yoyak.guardian.repository.InviteCodeRepository;
import java.security.SecureRandom;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.util.Locale;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Slf4j
@Service
@RequiredArgsConstructor
public class GuardianLinkService {

    private static final ZoneId KST = ZoneId.of("Asia/Seoul");
    // GDN-02 새 코드 유효 기간. 명세 "확인 필요"라 응답 예시(7일)를 따른다
    private static final Duration INVITE_CODE_VALIDITY = Duration.ofDays(7);
    // 영문 대문자+숫자 8자. 헷갈리는 0·O·1·I는 뺀다 (고령층이 보고 불러 주는 코드)
    private static final String INVITE_CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    private static final int INVITE_CODE_LENGTH = 8;
    private static final int INVITE_CODE_MAX_TRIES = 5;
    private static final SecureRandom RANDOM = new SecureRandom();

    private final InviteCodeRepository inviteCodeRepository;
    private final GuardianLinkRepository guardianLinkRepository;
    private final GuardianUserReader guardianUserReader;

    // GDN-01 내 초대 코드 조회. 코드가 없으면 code null
    @Transactional(readOnly = true)
    public InviteCodeResponse getMyInviteCode(Long userId) {
        boolean canShare = guardianUserReader.hasAgreedGuardianShare(userId);
        return inviteCodeRepository.findFirstByOwnerIdAndRevokedAtIsNullOrderByCreatedAtDesc(userId)
            .filter(code -> code.isUsableAt(now()))
            .map(code -> new InviteCodeResponse(code.getCode(), code.isFixed(), toKst(code.getExpiresAt()), canShare))
            .orElseGet(() -> new InviteCodeResponse(null, false, null, canShare));
    }

    // GDN-02 초대 코드 새로 만들기. 기존 코드(고정 코드 포함)는 폐기한다
    @Transactional
    public InviteCodeCreateResponse createInviteCode(Long userId) {
        OffsetDateTime now = now();
        inviteCodeRepository.findAllByOwnerIdAndRevokedAtIsNull(userId)
            .forEach(code -> code.revoke(now));

        InviteCode inviteCode = inviteCodeRepository.save(
            InviteCode.issue(userId, newUniqueCode(), now, now.plus(INVITE_CODE_VALIDITY)));

        log.info("초대 코드 새로 만듦: inviteCodeId={}", inviteCode.getId());
        return new InviteCodeCreateResponse(inviteCode.getCode(), inviteCode.isFixed(), toKst(inviteCode.getExpiresAt()));
    }

    private String newUniqueCode() {
        for (int i = 0; i < INVITE_CODE_MAX_TRIES; i++) {
            String code = randomCode();
            if (!inviteCodeRepository.existsByCode(code)) {
                return code;
            }
        }
        // 32^8 경우라 겹칠 일이 거의 없다. 계속 겹치면 서버 문제로 본다
        throw new IllegalStateException("초대 코드를 만들지 못했습니다.");
    }

    private static String randomCode() {
        StringBuilder code = new StringBuilder(INVITE_CODE_LENGTH);
        for (int i = 0; i < INVITE_CODE_LENGTH; i++) {
            code.append(INVITE_CODE_CHARS.charAt(RANDOM.nextInt(INVITE_CODE_CHARS.length())));
        }
        return code.toString();
    }

    // GDN-03 초대 코드로 보호자 연결. 요청자(guardianId)가 보호자가 된다
    @Transactional
    public GuardianLinkCreateResponse connect(Long guardianId, String rawInviteCode) {
        OffsetDateTime now = now();
        // 대소문자 구분 없이 비교 (GDN-03). 코드는 영문 대문자+숫자로 저장돼 있다
        String code = rawInviteCode.trim().toUpperCase(Locale.ROOT);

        InviteCode inviteCode = inviteCodeRepository.findByCode(code)
            .filter(found -> found.isUsableAt(now))
            .filter(found -> !found.getOwnerId().equals(guardianId))
            .orElseThrow(() -> new BusinessException(ErrorCode.INVITE_CODE_INVALID));
        Long patientId = inviteCode.getOwnerId();

        if (!guardianUserReader.hasAgreedGuardianShare(patientId)) {
            throw new BusinessException(ErrorCode.GUARDIAN_SHARE_NOT_AGREED);
        }
        if (guardianLinkRepository.existsByGuardianIdAndLinkStatus(guardianId, GuardianLinkStatus.CONNECTED)
            || guardianLinkRepository.existsByPatientIdAndLinkStatus(patientId, GuardianLinkStatus.CONNECTED)) {
            throw new BusinessException(ErrorCode.GUARDIAN_ALREADY_CONNECTED);
        }

        GuardianLink link;
        try {
            link = guardianLinkRepository.saveAndFlush(
                GuardianLink.connect(patientId, guardianId, inviteCode.getId(), now));
        } catch (DataIntegrityViolationException e) {
            // 동시에 두 번 연결하면 DB 부분 유니크 인덱스(CONNECTED 1:1)가 막는다
            throw new BusinessException(ErrorCode.GUARDIAN_ALREADY_CONNECTED);
        }

        log.info("보호자 연결: linkId={}", link.getId());
        String patientName = guardianUserReader.findName(patientId).orElse(null);
        return new GuardianLinkCreateResponse(
            link.getId(), new GuardianLinkCreateResponse.Patient(patientName), toKst(link.getConnectedAt()));
    }

    // GDN-04 내 보호자 연결 상태 조회. 한 사람이 복약자·보호자 양쪽일 수 있다
    @Transactional(readOnly = true)
    public MyGuardianLinkResponse getMyLinks(Long userId) {
        MyGuardianLinkResponse.AsPatient asPatient = guardianLinkRepository
            .findByPatientIdAndLinkStatus(userId, GuardianLinkStatus.CONNECTED)
            .map(link -> new MyGuardianLinkResponse.AsPatient(
                link.getId(),
                guardianUserReader.findName(link.getGuardianId()).orElse(null),
                toKst(link.getConnectedAt())))
            .orElse(null);
        MyGuardianLinkResponse.AsGuardian asGuardian = guardianLinkRepository
            .findByGuardianIdAndLinkStatus(userId, GuardianLinkStatus.CONNECTED)
            .map(link -> new MyGuardianLinkResponse.AsGuardian(
                link.getId(),
                guardianUserReader.findName(link.getPatientId()).orElse(null),
                toKst(link.getConnectedAt())))
            .orElse(null);
        return new MyGuardianLinkResponse(asPatient, asGuardian);
    }

    // GDN-05 보호자 연결 해제. 복약자·보호자 모두 가능
    @Transactional
    public GuardianLinkDisconnectResponse disconnect(Long userId, Long linkId) {
        GuardianLink link = guardianLinkRepository.findById(linkId)
            .orElseThrow(() -> new BusinessException(ErrorCode.LINK_NOT_FOUND));
        if (!link.isParticipant(userId)) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
        if (!link.isConnected()) {
            throw new BusinessException(ErrorCode.ALREADY_DISCONNECTED);
        }

        link.disconnect(userId, now());
        log.info("보호자 연결 해제: linkId={}", link.getId());
        return new GuardianLinkDisconnectResponse(link.getId(), link.getLinkStatus(), toKst(link.getDisconnectedAt()));
    }

    private OffsetDateTime now() {
        return OffsetDateTime.now(KST);
    }

    // DB에서 읽은 시각은 UTC로 올 수 있어 응답은 KST(+09:00)로 맞춘다
    private static OffsetDateTime toKst(OffsetDateTime time) {
        return time == null ? null : time.atZoneSameInstant(KST).toOffsetDateTime();
    }
}
