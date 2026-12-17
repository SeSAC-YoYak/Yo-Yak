package com.yoyak.device;

import com.yoyak.common.response.ApiResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/devices")
@RequiredArgsConstructor
public class DeviceController {

    private final DeviceService deviceService;

    @PostMapping
    public ResponseEntity<ApiResponse<DeviceCreateResponse>> createDevice() {
        DeviceCreateResponse response = deviceService.createDevice();
        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(response, "시작할게요."));
    }

}
