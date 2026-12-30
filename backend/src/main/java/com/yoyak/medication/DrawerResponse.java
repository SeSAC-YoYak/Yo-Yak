package com.yoyak.medication;

import java.time.LocalDate;
import java.util.List;

// DRW-01 약 서랍 조회 응답
public record DrawerResponse(
    Counts counts,
    // SAF-02 결과 요약. AI 서버 실패 시, SAF-02 연결 전에는 null
    WarningSummary warningSummary,
    // true면 화면이 경고 요약 자리에 "잠시 후 다시 시도해 주세요"를 보여 준다 (목록은 그대로)
    boolean warningUnavailable,
    List<PrescriptionGroup> prescriptions,
    List<Card> otc,
    List<SupplementCard> supplements
) {

    public record Counts(int prescription, int otc, int supplement) {
    }

    public record WarningSummary(
        int duplicateIngredientCount,
        int alcoholCautionCount,
        List<String> alcoholMedicationNames,
        int contraindicationCount
    ) {
    }

    // 처방 이름으로 묶은 처방약
    public record PrescriptionGroup(
        Long prescriptionId,
        String prescriptionName,
        LocalDate dispensedDate,
        List<Card> medications
    ) {
    }

    // 처방약·일반의약품 카드
    public record Card(
        Long medicationId,
        String displayName,
        String doseText,
        DurationType durationType,
        LocalDate endDate,
        // D-n. 끝나는 날이 없는 약(CONTINUOUS·AS_NEEDED)은 null
        Integer remainingDays,
        // 시작일부터 끝나는 날까지 일수. 끝나는 날이 없는 약은 null
        Integer totalDays,
        // true면 카드에 [먹었어요] → DOS-02
        boolean isAsNeeded,
        boolean isRegisteredByGuardian,
        // SAF-02 byMedication 값. SAF-02 연결 전에는 빈 목록
        List<String> warningTypes
    ) {
    }

    // 영양제 카드. 성분 합계·주의는 DRW-03
    public record SupplementCard(
        Long medicationId,
        String displayName,
        String doseText,
        boolean isRegisteredByGuardian
    ) {
    }
}
