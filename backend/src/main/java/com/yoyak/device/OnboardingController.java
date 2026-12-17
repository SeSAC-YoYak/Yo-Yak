package com.yoyak.device;

import com.yoyak.common.response.ApiResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/onboarding")
@RequiredArgsConstructor
public class OnboardingController {

    private final OnboardingService onboardingService;

    @PostMapping("/consent")
    public ApiResponse<OnboardingStepResponse> saveConsent(
        @AuthenticationPrincipal Long deviceUserId,
        @Valid @RequestBody OnboardingConsentRequest request
    ) {
        return ApiResponse.success(onboardingService.saveConsent(deviceUserId, request), "저장했어요.");
    }

    @PostMapping("/complete")
    public ApiResponse<OnboardingCompleteResponse> completeOnboarding(
        @AuthenticationPrincipal Long deviceUserId,
        @Valid @RequestBody OnboardingCompleteRequest request
    ) {
        return ApiResponse.success(onboardingService.completeOnboarding(deviceUserId, request), "준비가 끝났어요.");
    }

}
