package com.yoyak.alarm;

import com.yoyak.common.response.ApiResponse;
import com.yoyak.record.CheckedVia;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/doses")
public class DoseController {

    private final DoseService doseService;

    @PostMapping("/{doseRecordId}/correct")
    public ApiResponse<DoseCorrectResponse> correct (@AuthenticationPrincipal Long deviceUserId,
                                                     @PathVariable Long doseRecordId,
                                                     @Valid @RequestBody DoseCorrectRequest request) {

        return ApiResponse.success(doseService.correct(deviceUserId, doseRecordId, request, CheckedVia.PAST_CARD), "기록했어요.");
    }

}
