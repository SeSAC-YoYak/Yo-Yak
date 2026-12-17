package com.yoyak.device;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Slf4j
@Service
@RequiredArgsConstructor
public class DeviceService {

    private final DeviceUserRepository deviceUserRepository;
    private final DeviceTokenProvider deviceTokenProvider;

    @Transactional
    public DeviceCreateResponse createDevice() {
        String rawToken = deviceTokenProvider.generate();
        DeviceUser deviceUser = deviceUserRepository.save(
            DeviceUser.create(deviceTokenProvider.hash(rawToken)));

        log.info("기기 계정 생성: deviceUserId={}", deviceUser.getId());
        return new DeviceCreateResponse(rawToken, deviceUser.getOnboardingStep());
    }

}
