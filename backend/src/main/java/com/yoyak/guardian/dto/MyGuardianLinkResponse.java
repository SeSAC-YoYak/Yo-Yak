package com.yoyak.guardian.dto;

import java.time.OffsetDateTime;

public record MyGuardianLinkResponse(
    AsPatient asPatient,
    AsGuardian asGuardian
) {
    // 내 보호자
    public record AsPatient(Long linkId, String guardianName, OffsetDateTime connectedAt) {
    }

    // 내가 보호자인 복약자
    public record AsGuardian(Long linkId, String patientName, OffsetDateTime connectedAt) {
    }
}
