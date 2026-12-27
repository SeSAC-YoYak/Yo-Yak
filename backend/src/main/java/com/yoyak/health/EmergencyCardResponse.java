package com.yoyak.health;

import java.time.LocalDate;
import java.util.List;

// HLT-05 응급 정보 카드
public record EmergencyCardResponse(
    String name,
    LocalDate birthDate,
    List<String> allergies,
    List<Medication> medications,
    List<Supplement> supplements,
    List<String> diseases,
    Guardian guardian
) {

    public record Medication(String displayName, String doseText) {
    }

    public record Supplement(String displayName) {
    }

    // 연결된 보호자가 없으면 guardian 자체가 null, 번호를 안 넣었으면 phone만 null
    public record Guardian(String name, String phone) {
    }
}
