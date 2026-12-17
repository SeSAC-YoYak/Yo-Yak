package com.yoyak.guardian.controller;

import com.yoyak.common.response.ApiResponse;
import com.yoyak.guardian.dto.GuardianLinkCreateRequest;
import com.yoyak.guardian.dto.GuardianLinkCreateResponse;
import com.yoyak.guardian.dto.GuardianLinkDisconnectResponse;
import com.yoyak.guardian.dto.MyGuardianLinkResponse;
import com.yoyak.guardian.service.GuardianLinkService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/guardian/links")
public class GuardianLinkController {

    private final GuardianLinkService guardianLinkService;

    // GDN-03
    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public ApiResponse<GuardianLinkCreateResponse> connect(
        @AuthenticationPrincipal Long deviceUserId,
        @Valid @RequestBody GuardianLinkCreateRequest request
    ) {
        return ApiResponse.success(guardianLinkService.connect(deviceUserId, request.inviteCode()), "연결했어요.");
    }

    // GDN-04
    @GetMapping("/me")
    public ApiResponse<MyGuardianLinkResponse> getMyLinks(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(guardianLinkService.getMyLinks(deviceUserId), "조회했어요.");
    }

    // GDN-05
    @DeleteMapping("/{linkId}")
    public ApiResponse<GuardianLinkDisconnectResponse> disconnect(
        @AuthenticationPrincipal Long deviceUserId,
        @PathVariable Long linkId
    ) {
        return ApiResponse.success(guardianLinkService.disconnect(deviceUserId, linkId), "연결을 해제했어요.");
    }
}
