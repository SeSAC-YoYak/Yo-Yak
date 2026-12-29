package com.yoyak.medication;

import java.time.LocalDate;
import java.util.List;

// DRW-02 약 상세 조회 응답
public record MedicationDetailResponse(
    Long medicationId,
    MedicationType medicationType,
    String displayName,
    // 처방약일 때만. 일반의약품·영양제는 null
    String prescriptionName,
    RegistrationChannel registrationChannel,
    boolean isRegisteredByGuardian,
    LocalDate dispensedDate,
    // 시작일부터 끝나는 날까지 일수. 끝나는 날이 없으면 null (DRW-01과 같은 기준)
    Integer totalDays,
    String doseText,
    LocalDate startDate,
    LocalDate endDate,
    Integer remainingDays,
    // DRG-01 문서. 연결 전·AI 서버 실패 시 null → 화면은 "확인된 정보가 없어요"
    Info info,
    // SAF-02 음주 주의. 연결 전에는 null (확인하지 않은 상태에서 hasCaution false로 보내지 않는다)
    AlcoholCaution alcoholCaution,
    // SAF-02 함께 먹는 약. 연결 전·AI 서버 실패 시 null → 화면은 "지금은 확인하지 못했어요".
    // 빈 목록은 "확인한 결과 없음"이라서 확인하지 않았을 때는 쓰지 않는다
    List<WithOtherMedication> withOtherMedications
) {

    public record Info(String efficacy, String caution, String sourceName) {
    }

    public record AlcoholCaution(boolean hasCaution, String sentence, String sourceName) {
    }

    public record WithOtherMedication(
        String warningType,
        Long relatedMedicationId,
        String relatedName,
        String detail
    ) {
    }
}
