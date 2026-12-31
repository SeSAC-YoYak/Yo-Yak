package com.yoyak.common.exception;

import lombok.Getter;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;

@Getter
@RequiredArgsConstructor
public enum ErrorCode {

    DEVICE_TOKEN_INVALID(HttpStatus.UNAUTHORIZED, "처음부터 다시 시작해 주세요."),
    GUARDIAN_NOT_CONNECTED(HttpStatus.FORBIDDEN, "접근 권한이 없습니다."),
    INVITE_CODE_INVALID(HttpStatus.BAD_REQUEST, "초대 코드를 다시 확인해 주세요."),
    // API 명세 GDN-03·GDN-05
    GUARDIAN_SHARE_NOT_AGREED(HttpStatus.FORBIDDEN, "상대방이 보호자 공유에 동의하지 않았어요."),
    GUARDIAN_ALREADY_CONNECTED(HttpStatus.CONFLICT, "이미 연결된 보호자가 있어요. 연결을 해제한 뒤 다시 시도해 주세요."),
    LINK_NOT_FOUND(HttpStatus.NOT_FOUND, "연결 정보를 찾을 수 없어요."),
    ALREADY_DISCONNECTED(HttpStatus.CONFLICT, "이미 해제됐어요."),
    // API 명세 GDN-07 (SLOT_NOT_FOUND는 SLT-01·02와 같이 씀)
    ALREADY_TAKEN(HttpStatus.CONFLICT, "이미 드셨어요."),
    NUDGE_TOO_FREQUENT(HttpStatus.TOO_MANY_REQUESTS, "잠시 후 다시 보낼 수 있어요."),
    // GDN-07 (명세 '확인 필요' → #112 리뷰에서 정함): 알림을 끈 복약자에게는 알림 한 번 더가 뜨지 않는다 (정책정의서 3번 알림 끄기)
    PATIENT_ALARM_DISABLED(HttpStatus.CONFLICT, "알림을 꺼 두셔서 보낼 수 없어요. 전화로 확인해 주세요."),
    FORBIDDEN(HttpStatus.FORBIDDEN, "접근 권한이 없습니다."),
    DOSAGE_LIMIT_EXCEEDED(HttpStatus.BAD_REQUEST, "허가된 용법을 넘었어요. 약사에게 먼저 확인해 주세요."),
    RECOGNITION_FAILED(HttpStatus.BAD_REQUEST, "약 이름을 읽지 못했어요. 이름으로 검색해 주세요."),
    AI_UNAVAILABLE(HttpStatus.SERVICE_UNAVAILABLE, "잠시 후 다시 시도해 주세요."),
    INVALID_INPUT(HttpStatus.BAD_REQUEST, "입력 값을 확인해 주세요."),
    INVALID_IMAGE(HttpStatus.BAD_REQUEST, "사진 파일(JPG, PNG)만 올릴 수 있어요."),
    ONBOARDING_STEP_INVALID(HttpStatus.CONFLICT, "처음부터 다시 시작해 주세요."),
    CONSENT_REQUIRED(HttpStatus.BAD_REQUEST, "필수 항목에 동의해 주세요."),
    // API 명세 REG-06
    DRUG_NOT_FOUND(HttpStatus.NOT_FOUND, "의약품 정보에서 찾지 못했어요. 약사에게 확인해 주세요."),
    DRUG_NOT_CONFIRMED(HttpStatus.BAD_REQUEST, "의약품 정보에서 찾지 못했어요. 약사에게 확인해 주세요."),
    DRUG_TYPE_MISMATCH(HttpStatus.BAD_REQUEST, "일반의약품만 이름으로 등록할 수 있어요."),
    SAFETY_CHECK_REQUIRED(HttpStatus.BAD_REQUEST, "등록 전 확인을 다시 해 주세요."),
    DOSAGE_LIMIT_UNAVAILABLE(HttpStatus.BAD_REQUEST, "허가 용법을 확인하지 못해 등록할 수 없어요. 약사에게 확인해 주세요."),
    SNOOZE_NOT_ALLOWED(HttpStatus.BAD_REQUEST, "마지막 알림이라 더 미룰 수 없어요."),
    ALARM_NOT_FOUND(HttpStatus.NOT_FOUND, "알림을 찾을 수 없어요."),
    ALREADY_RESPONDED(HttpStatus.CONFLICT, "이미 기록했어요."),
    SLOT_NOT_FOUND(HttpStatus.NOT_FOUND, "약 정보를 찾을 수 없습니다."),
    // API 명세 DRW-02
    MEDICATION_NOT_FOUND(HttpStatus.NOT_FOUND, "약 정보를 찾을 수 없습니다."),
    // API 명세 DOS-02
    NOT_AS_NEEDED(HttpStatus.BAD_REQUEST, "일정이 있는 약은 체크리스트에서 기록해 주세요."),
    ALREADY_RECORDED(HttpStatus.CONFLICT, "이미 기록했어요."),
    CHAT_SESSION_NOT_FOUND(HttpStatus.NOT_FOUND, "상담을 다시 시작해 주세요."),

    DOSE_NOT_FOUND(HttpStatus.NOT_FOUND, "약 정보를 찾을 수 없습니다."),
    CORRECTION_PERIOD_EXPIRED(HttpStatus.BAD_REQUEST, "전날 기록까지만 고칠 수 있어요.");

    private final HttpStatus status;
    private final String message;

}
