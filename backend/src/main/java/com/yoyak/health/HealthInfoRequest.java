package com.yoyak.health;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.PastOrPresent;
import jakarta.validation.constraints.Size;
import java.time.LocalDate;
import java.util.List;

// 건강 정보 요청. ONB-03의 health와 HLT-02 본문이 같은 구조라 같이 쓴다
// 모든 필드는 선택이고, 안 보낸 목록은 빈 목록으로 본다
public record HealthInfoRequest(
    List<@Valid DrugAllergy> drugAllergies,
    List<@NotBlank String> foodAllergenCodes,
    List<@NotBlank String> diseaseCodes,
    List<@Valid Surgery> surgeries,
    Boolean isPregnant,
    Boolean isLactating
) {

    // 약 알레르기 칩 4개 중 하나. ingredientCode나 atcCode 중 하나는 있어야 한다 (allergy_chips.csv)
    public record DrugAllergy(
        @NotBlank @Size(max = 100) String inputName,
        @Size(max = 20) String ingredientCode,
        @Size(max = 10) String atcCode
    ) {
    }

    public record Surgery(
        @NotBlank @Size(max = 100) String surgeryName,
        @PastOrPresent LocalDate surgeryDate
    ) {
    }
}
