package com.yoyak.record;

import com.yoyak.common.response.ApiResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

// 본인 기록만 본다. 기기 토큰의 사용자 ID로만 조회한다
@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/records")
public class RecordController {

    private final RecordService recordService;

    // REC-01 (month 없으면 이번 달)
    @GetMapping
    public ApiResponse<MonthlyRecordResponse> getMonthlyRecords(
        @AuthenticationPrincipal Long deviceUserId,
        @RequestParam(required = false) String month
    ) {
        return ApiResponse.success(recordService.getMonthlyRecords(deviceUserId, month), "조회했어요.");
    }

    // REC-02
    @GetMapping("/{date}")
    public ApiResponse<DayRecordResponse> getDayRecord(
        @AuthenticationPrincipal Long deviceUserId,
        @PathVariable String date
    ) {
        return ApiResponse.success(recordService.getDayRecord(deviceUserId, date), "조회했어요.");
    }
}
