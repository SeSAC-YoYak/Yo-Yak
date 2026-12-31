package com.yoyak.record;

import com.yoyak.common.response.ApiResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/medications/{medicationId}/doses")
public class AsNeededDoseController {

    private final AsNeededDoseService asNeededDoseService;

    @PostMapping
    public ResponseEntity<ApiResponse<AsNeededDoseResponse>> take(@AuthenticationPrincipal Long deviceUserId,
                                                                  @PathVariable Long medicationId,
                                                                  @Valid @RequestBody AsNeededDoseRequest request) {


        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(asNeededDoseService.take(deviceUserId, medicationId, request), "기록했어요."));

    }

}
