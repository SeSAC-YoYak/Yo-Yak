package com.yoyak.health;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

// HLT-01 내 건강 정보 조회, HLT-02 수정 응답 (같은 구조)
public record MyHealthResponse(
    List<DrugAllergy> drugAllergies,
    List<FoodAllergy> foodAllergies,
    List<Disease> diseases,
    List<Surgery> surgeries,
    Boolean isPregnant,
    Boolean isLactating,
    OffsetDateTime healthCheckedAt,
    String guardianName
) {

    public record DrugAllergy(Long allergyId, String inputName, String ingredientCode, String atcCode) {
    }

    public record FoodAllergy(Long allergyId, String allergenGroupCode, String name) {
    }

    // 질환은 온보딩 칩에서만 고른다 (직접 입력 없음, 12/11)
    public record Disease(String diseaseCode, String name) {
    }

    public record Surgery(Long surgeryId, String surgeryName, LocalDate surgeryDate) {
    }
}
