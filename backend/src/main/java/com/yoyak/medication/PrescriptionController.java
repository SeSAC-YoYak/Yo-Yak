package com.yoyak.medication;

import com.yoyak.common.response.ApiResponse;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/v1/prescriptions")
@RequiredArgsConstructor
public class PrescriptionController {

    private final PrescriptionRecognitionService prescriptionRecognitionService;

    // REG-01. 사진이 없거나 2장 이상인 경우도 INVALID_IMAGE로 알리려고 List로 받는다
    @PostMapping("/recognize")
    public ApiResponse<PrescriptionRecognizeResponse> recognize(
        @AuthenticationPrincipal Long deviceUserId,
        @RequestParam(required = false) List<MultipartFile> image,
        @RequestParam(required = false) Long targetUserId) {

        return ApiResponse.success(
            prescriptionRecognitionService.recognize(deviceUserId, targetUserId, image), "약 정보를 읽었어요.");
    }

}
