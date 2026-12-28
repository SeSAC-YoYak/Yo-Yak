package com.yoyak.health;

import com.yoyak.common.response.ApiResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/procedures")
@RequiredArgsConstructor
public class ProcedureController {

    private final ProcedureService procedureService;

    // HLT-03 시술·수술 일정 목록
    @GetMapping
    public ApiResponse<ProcedureListResponse> getProcedures(@AuthenticationPrincipal Long deviceUserId) {
        return ApiResponse.success(procedureService.getProcedures(deviceUserId), "조회했어요.");
    }

    // HLT-04 시술·수술 일정 등록
    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public ApiResponse<ProcedureCreateResponse> createProcedure(@AuthenticationPrincipal Long deviceUserId,
                                                                @Valid @RequestBody ProcedureCreateRequest request) {
        return ApiResponse.success(procedureService.createProcedure(deviceUserId, request), "저장했어요.");
    }
}
