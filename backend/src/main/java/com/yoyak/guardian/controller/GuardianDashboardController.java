package com.yoyak.guardian.controller;

import com.yoyak.common.response.ApiResponse;
import com.yoyak.guardian.dto.GuardianDashboardResponse;
import com.yoyak.guardian.dto.GuardianDayRecordResponse;
import com.yoyak.guardian.service.GuardianDashboardService;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/guardian")
public class GuardianDashboardController {

    private final GuardianDashboardService guardianDashboardService;

    // GDN-06
    @GetMapping("/dashboard")
    public ApiResponse<GuardianDashboardResponse> getDashboard(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(guardianDashboardService.getDashboard(deviceUserId), "조회했어요.");
    }

    // GDN-08
    @GetMapping("/records/{date}")
    public ApiResponse<GuardianDayRecordResponse> getDayRecord(
        @AuthenticationPrincipal Long deviceUserId,
        @PathVariable String date
    ) {
        return ApiResponse.success(guardianDashboardService.getDayRecord(deviceUserId, date), "조회했어요.");
    }
}
