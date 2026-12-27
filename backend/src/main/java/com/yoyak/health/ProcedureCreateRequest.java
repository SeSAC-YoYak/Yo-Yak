package com.yoyak.health;

import jakarta.validation.Valid;
import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.time.LocalDate;
import java.util.List;

// HLT-04 시술·수술 일정 등록
public record ProcedureCreateRequest(
    @NotBlank @Size(max = 100) String procedureType,
    @NotNull LocalDate scheduledDate,
    List<@Valid @NotNull HeldMedication> heldMedications
) {

    public record HeldMedication(
        @NotNull Long medicationId,
        @NotNull LocalDate holdStartDate,
        @NotNull LocalDate holdEndDate
    ) {

        // 멈춤 종료일은 시작일과 같거나 뒤여야 한다
        @AssertTrue
        public boolean isValidPeriod() {
            return holdStartDate == null || holdEndDate == null || !holdEndDate.isBefore(holdStartDate);
        }
    }
}
