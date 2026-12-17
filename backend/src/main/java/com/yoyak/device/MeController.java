package com.yoyak.device;

import com.yoyak.common.response.ApiResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/me")
@RequiredArgsConstructor
public class MeController {

    private final OnboardingService onboardingService;

    // 식사,추침 시간 저장
    @PutMapping("/meal-times")
    public ApiResponse<MealTimesResponse> saveMealTimes(@AuthenticationPrincipal Long deviceUserId,
                                                        @Valid @RequestBody MealTimesRequest request) {

        return ApiResponse.success(onboardingService.saveMealTimes(deviceUserId, request), "저장했어요.");

    }

}
