package com.yoyak.alarm;

import com.yoyak.common.response.ApiResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/today")
public class TodayController {

    private final TodayService todayService;

    // TDY-01
    @GetMapping
    public ApiResponse<TodayResponse> getToday(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(todayService.getToday(deviceUserId), "조회했어요.");
    }
}
