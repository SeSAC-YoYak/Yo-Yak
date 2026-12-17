package com.yoyak.device;

import com.yoyak.health.HealthInfoRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;

// ONB-03 요청. skipped가 true면 health는 무시한다
public record OnboardingCompleteRequest(
    @NotNull Boolean skipped,
    @Valid HealthInfoRequest health
) {
}
