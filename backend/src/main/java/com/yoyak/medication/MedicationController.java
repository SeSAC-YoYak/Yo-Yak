package com.yoyak.medication;

import com.yoyak.common.response.ApiResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/medications")
@RequiredArgsConstructor
public class MedicationController {

    private final MedicationService medicationService;
    private final DrawerService drawerService;

    // DRW-01 약 서랍 조회
    @GetMapping
    public ApiResponse<DrawerResponse> drawer(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(drawerService.getDrawer(deviceUserId), "조회했어요.");
    }

    // DRW-02 약 상세 조회
    @GetMapping("/{medicationId}")
    public ApiResponse<MedicationDetailResponse> detail(
        @AuthenticationPrincipal Long deviceUserId,
        @PathVariable Long medicationId) {
        return ApiResponse.success(drawerService.getDetail(deviceUserId, medicationId), "조회했어요.");
    }

    @PostMapping("/preview")
    public ApiResponse<MedicationPreviewResponse> preview(
        @AuthenticationPrincipal Long deviceUserId,
        @Valid @RequestBody MedicationPreviewRequest request) {

        return ApiResponse.success(medicationService.preview(deviceUserId, request), "이렇게 알려드릴게요.");
    }

    @PostMapping
    public ResponseEntity<ApiResponse<MedicationCreateResponse>> create(
        @AuthenticationPrincipal Long deviceUserId,
        @Valid @RequestBody MedicationCreateRequest request) {

        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(medicationService.create(deviceUserId, request), "약을 등록했어요."));
    }

}
