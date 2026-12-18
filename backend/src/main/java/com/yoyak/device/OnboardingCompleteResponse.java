package com.yoyak.device;

import java.time.OffsetDateTime;

// ONB-03 응답. hasMedication이 false면 오늘 화면에 첫 약 등록 안내를 띄운다
public record OnboardingCompleteResponse(
    OffsetDateTime onboardedAt,
    Boolean hasMedication
) {
}
