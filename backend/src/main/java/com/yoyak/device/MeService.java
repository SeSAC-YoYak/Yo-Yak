package com.yoyak.device;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
public class MeService {

    private final DeviceUserRepository deviceUserRepository;

    // ME-01
    @Transactional(readOnly = true)
    public MeResponse getMe(Long deviceUserId) {
        return deviceUserRepository.findById(deviceUserId)
            .map(MeResponse::from)
            .orElseThrow(() -> new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID));
    }

}
