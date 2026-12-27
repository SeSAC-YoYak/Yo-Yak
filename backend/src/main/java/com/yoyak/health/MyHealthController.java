package com.yoyak.health;

import com.yoyak.common.response.ApiResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/me")
@RequiredArgsConstructor
public class MyHealthController {

    private final MyHealthService myHealthService;

    // HLT-01 내 건강 정보 조회
    @GetMapping("/health")
    public ApiResponse<MyHealthResponse> getHealth(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(myHealthService.getHealth(deviceUserId), "조회했어요.");
    }

    // HLT-02 내 건강 정보 수정 (보낸 목록이 저장된 목록이 된다)
    @PutMapping("/health")
    public ApiResponse<MyHealthResponse> updateHealth(@AuthenticationPrincipal Long deviceUserId,
                                                      @Valid @RequestBody HealthInfoRequest request) {
        return ApiResponse.success(myHealthService.updateHealth(deviceUserId, request), "저장했어요.");
    }

    // HLT-05 응급 정보 카드
    @GetMapping("/emergency-card")
    public ApiResponse<EmergencyCardResponse> getEmergencyCard(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(myHealthService.getEmergencyCard(deviceUserId), "조회했어요.");
    }
}
