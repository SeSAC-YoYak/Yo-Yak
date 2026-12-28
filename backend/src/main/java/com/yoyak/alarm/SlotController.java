package com.yoyak.alarm;

import com.yoyak.common.response.ApiResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/slots")
public class SlotController {

    private final SlotService slotService;

    @GetMapping("/{slotId}")
    public ApiResponse<SlotDetailResponse> getSlot(@AuthenticationPrincipal Long deviceUserId,
                                                   @PathVariable Long slotId) {
        return ApiResponse.success(slotService.getSlot(deviceUserId, slotId), "조회했어요.");
    }

    @PostMapping("/{slotId}/take")
    public ApiResponse<SlotTakeResponse> take(@AuthenticationPrincipal Long deviceUserId,
                                              @PathVariable Long slotId,
                                              @Valid @RequestBody SlotTakeRequest request) {
        return ApiResponse.success(slotService.take(deviceUserId, slotId, request), "기록했어요.");
    }
}
