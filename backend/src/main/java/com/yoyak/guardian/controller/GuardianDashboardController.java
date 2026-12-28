package com.yoyak.guardian.controller;

import com.yoyak.common.response.ApiResponse;
import com.yoyak.guardian.dto.GuardianDashboardResponse;
import com.yoyak.guardian.dto.GuardianDayRecordResponse;
import com.yoyak.guardian.dto.GuardianNudgeRequest;
import com.yoyak.guardian.dto.GuardianNudgeResponse;
import com.yoyak.guardian.service.GuardianDashboardService;
import com.yoyak.guardian.service.GuardianNudgeService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/guardian")
public class GuardianDashboardController {

    private final GuardianDashboardService guardianDashboardService;
    private final GuardianNudgeService guardianNudgeService;

    // GDN-06
    @GetMapping("/dashboard")
    public ApiResponse<GuardianDashboardResponse> getDashboard(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(guardianDashboardService.getDashboard(deviceUserId), "조회했어요.");
    }

    // GDN-07
    @PostMapping("/nudge")
    @ResponseStatus(HttpStatus.CREATED)
    public ApiResponse<GuardianNudgeResponse> nudge(
        @AuthenticationPrincipal Long deviceUserId,
        @Valid @RequestBody GuardianNudgeRequest request
    ) {
        GuardianNudgeService.NudgeResult result = guardianNudgeService.nudge(deviceUserId, request.slotId());
        // 화면 설계서 SCR-060: "○○ 님께 알림을 보냈어요 · 답을 기다리는 중"
        return ApiResponse.success(result.response(), result.patientName() + " 님께 알림을 보냈어요 · 답을 기다리는 중");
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
