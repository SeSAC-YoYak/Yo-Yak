package com.yoyak.guardian.controller;

import com.yoyak.common.response.ApiResponse;
import com.yoyak.guardian.dto.InviteCodeResponse;
import com.yoyak.guardian.service.GuardianLinkService;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/me/invite-code")
public class InviteCodeController {

    private final GuardianLinkService guardianLinkService;

    // GDN-01
    @GetMapping
    public ApiResponse<InviteCodeResponse> getMyInviteCode(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(guardianLinkService.getMyInviteCode(deviceUserId), "조회했어요.");
    }

}
