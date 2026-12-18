package com.yoyak.medication;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;

import java.util.List;

public record MedicationCreateRequest (
    Long targetUserId,
    @NotNull
    RegistrationChannel registrationChannel,
    Long draftId,
    String safetyCheckToken,
    @Valid
    PrescriptionRequest prescription,
    @NotEmpty
    List<@Valid @NotNull MedicationItemRequest> medications
){
}
