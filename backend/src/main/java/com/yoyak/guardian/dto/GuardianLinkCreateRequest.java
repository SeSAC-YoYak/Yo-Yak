package com.yoyak.guardian.dto;

import jakarta.validation.constraints.NotBlank;

public record GuardianLinkCreateRequest(
    @NotBlank String inviteCode
) {
}
