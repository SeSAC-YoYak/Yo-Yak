package com.yoyak.guardian.controller;

import com.yoyak.common.response.ApiResponse;
import com.yoyak.guardian.auth.TempDeviceTokenResolver;
import com.yoyak.guardian.dto.InviteCodeResponse;
import com.yoyak.guardian.service.GuardianLinkService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/me/invite-code")
public class InviteCodeController {

    private final GuardianLinkService guardianLinkService;
    private final TempDeviceTokenResolver tempDeviceTokenResolver;

    // GDN-01
    @GetMapping
    public ApiResponse<InviteCodeResponse> getMyInviteCode(
        @RequestHeader(value = "X-Device-Token", required = false) String deviceToken
    ) {
        Long userId = tempDeviceTokenResolver.resolveUserId(deviceToken);
        return ApiResponse.success(guardianLinkService.getMyInviteCode(userId), "조회했어요.");
    }
}
