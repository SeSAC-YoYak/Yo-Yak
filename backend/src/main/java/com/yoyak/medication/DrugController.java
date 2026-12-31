package com.yoyak.medication;

import com.yoyak.common.client.AiServerClient;
import com.yoyak.common.client.DrugSearchResult;
import com.yoyak.common.response.ApiResponse;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/drugs")
@RequiredArgsConstructor
public class DrugController {

    private final AiServerClient aiServerClient;
    private final DrugConfirmService drugConfirmService;

    @GetMapping("/search")
    public ApiResponse<DrugSearchResult> search(@RequestParam @NotBlank @Size(max = 50) String q,
                                                @RequestParam(defaultValue = "OTC") DrugSearchType type,
                                                @RequestParam(defaultValue = "10") @Min(1) @Max(20) int limit) {

        return ApiResponse.success(aiServerClient.searchDrugs(q, type.name(), limit), "검색했어요.");
    }

    @GetMapping("/{itemSeq}")
    public ApiResponse<DrugConfirmResponse> confirm(@AuthenticationPrincipal Long deviceUserId,
                                                    @PathVariable @Pattern(regexp = "[0-9]{9}") String itemSeq,
                                                    @RequestParam(required = false) Long targetUserId) {
        return ApiResponse.success(drugConfirmService.confirm(deviceUserId, targetUserId, itemSeq), "조회했어요.");
    }

}
