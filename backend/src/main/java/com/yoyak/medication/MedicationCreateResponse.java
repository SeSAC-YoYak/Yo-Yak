package com.yoyak.medication;

import java.time.OffsetDateTime;
import java.util.List;

public record MedicationCreateResponse (
    Long targetUserId,
    Long prescriptionId,
    List<Long> medicationIds,
    OffsetDateTime firstAlarmAt,
    boolean isProxyRegistration
) {
}
