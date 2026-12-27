package com.yoyak.health;

import java.time.LocalDate;
import java.util.List;

// HLT-03 시술·수술 일정 목록
public record ProcedureListResponse(List<Procedure> procedures) {

    public record Procedure(Long procedureId, String procedureType, LocalDate scheduledDate,
                            List<HeldMedication> heldMedications) {
    }

    public record HeldMedication(Long medicationId, String displayName, LocalDate holdStartDate,
                                 LocalDate holdEndDate) {
    }
}
