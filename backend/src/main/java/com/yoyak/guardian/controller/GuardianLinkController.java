package com.yoyak.guardian.controller;

import com.yoyak.common.response.ApiResponse;
import com.yoyak.guardian.auth.TempDeviceTokenResolver;
import com.yoyak.guardian.dto.GuardianLinkCreateRequest;
import com.yoyak.guardian.dto.GuardianLinkCreateResponse;
import com.yoyak.guardian.dto.GuardianLinkDisconnectResponse;
import com.yoyak.guardian.dto.MyGuardianLinkResponse;
import com.yoyak.guardian.service.GuardianLinkService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/guardian/links")
public class GuardianLinkController {

    private static final String DEVICE_TOKEN_HEADER = "X-Device-Token";

    private final GuardianLinkService guardianLinkService;
    private final TempDeviceTokenResolver tempDeviceTokenResolver;

    // GDN-03
    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public ApiResponse<GuardianLinkCreateResponse> connect(
        @RequestHeader(value = DEVICE_TOKEN_HEADER, required = false) String deviceToken,
        @Valid @RequestBody GuardianLinkCreateRequest request
    ) {
        Long userId = tempDeviceTokenResolver.resolveUserId(deviceToken);
        return ApiResponse.success(guardianLinkService.connect(userId, request.inviteCode()), "연결했어요.");
    }

    // GDN-04
    @GetMapping("/me")
    public ApiResponse<MyGuardianLinkResponse> getMyLinks(
        @RequestHeader(value = DEVICE_TOKEN_HEADER, required = false) String deviceToken
    ) {
        Long userId = tempDeviceTokenResolver.resolveUserId(deviceToken);
        return ApiResponse.success(guardianLinkService.getMyLinks(userId), "조회했어요.");
    }

    // GDN-05
    @DeleteMapping("/{linkId}")
    public ApiResponse<GuardianLinkDisconnectResponse> disconnect(
        @RequestHeader(value = DEVICE_TOKEN_HEADER, required = false) String deviceToken,
        @PathVariable Long linkId
    ) {
        Long userId = tempDeviceTokenResolver.resolveUserId(deviceToken);
        return ApiResponse.success(guardianLinkService.disconnect(userId, linkId), "연결을 해제했어요.");
    }
}
