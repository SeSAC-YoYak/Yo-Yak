package com.yoyak.alarm;

import com.yoyak.common.response.ApiResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

import java.time.format.DateTimeFormatter;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/alarms")
public class AlarmController {

    private static final DateTimeFormatter TIME_FORMAT = DateTimeFormatter.ofPattern("HH:mm");
    private final AlarmService alarmService;

    @GetMapping("/pending")
    public ApiResponse<PendingAlarmsResponse> getPendingAlarms(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(alarmService.getPendingAlarms(deviceUserId), "조회했어요.");
    }

    // ALM-02
    @PostMapping("/{alarmId}/snooze")
    public ApiResponse<AlarmSnoozeResponse> snooze(
        @AuthenticationPrincipal Long deviceUserId,
        @PathVariable Long alarmId
    ) {
        AlarmSnoozeResponse response = alarmService.snooze(deviceUserId, alarmId);
        return ApiResponse.success(response, response.nextAlarmAt().format(TIME_FORMAT) + "에 다시 알려드릴게요.");
    }

    @PostMapping("/{alarmId}/displayed")
    public ApiResponse<Void> markDisplayed(@AuthenticationPrincipal Long deviceUserId,
                                           @PathVariable Long alarmId) {
        alarmService.markDisplayed(deviceUserId, alarmId);

        return ApiResponse.success(null, "기록했어요.");
    }


}
