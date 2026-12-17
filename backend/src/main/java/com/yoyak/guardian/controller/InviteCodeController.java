package com.yoyak.guardian.controller;

import com.yoyak.common.response.ApiResponse;
import com.yoyak.guardian.dto.InviteCodeCreateResponse;
import com.yoyak.guardian.dto.InviteCodeResponse;
import com.yoyak.guardian.service.GuardianLinkService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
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

    // GDN-02
    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public ApiResponse<InviteCodeCreateResponse> createInviteCode(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(guardianLinkService.createInviteCode(deviceUserId), "새 초대 코드를 만들었어요.");
    }
}
