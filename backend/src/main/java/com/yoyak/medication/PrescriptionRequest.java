package com.yoyak.medication;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.time.LocalDate;

public record PrescriptionRequest (
    @NotBlank
    @Size(max = 50)
    String prescriptionName,
    LocalDate dispensedDate
) {
}
