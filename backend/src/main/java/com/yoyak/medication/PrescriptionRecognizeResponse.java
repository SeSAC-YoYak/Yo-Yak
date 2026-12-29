package com.yoyak.medication;

import com.yoyak.common.client.PrescriptionRecognitionResult;
import java.time.LocalDate;
import java.util.List;

// REG-01 응답: AI 서버 결과 + draftId
public record PrescriptionRecognizeResponse(
    Long draftId,
    LocalDate dispensedDate,
    List<PrescriptionRecognitionResult.Item> medications
) {
}
