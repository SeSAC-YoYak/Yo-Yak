package com.yoyak.guardian.repository;

import com.yoyak.device.ConsentType;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.device.UserConsent;
import com.yoyak.device.UserConsentRepository;
import java.util.Comparator;
import java.util.Optional;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

// 보호자 연결에 필요한 기기 계정 정보(이름, 보호자 공유 동의)를 읽는다
@Component
@RequiredArgsConstructor
public class GuardianUserReader {

    private final DeviceUserRepository deviceUserRepository;
    private final UserConsentRepository userConsentRepository;

    public Optional<String> findName(Long userId) {
        return deviceUserRepository.findById(userId).map(DeviceUser::getName);
    }

    // 가장 최근 GUARDIAN_SHARE 동의 행이 동의(true)인지
    public boolean hasAgreedGuardianShare(Long userId) {
        return userConsentRepository.findAllByDeviceUserId(userId).stream()
            .filter(consent -> consent.getConsentType() == ConsentType.GUARDIAN_SHARE)
            .max(Comparator.comparing(UserConsent::getAgreedAt))
            .map(UserConsent::isAgreed)
            .orElse(false);
    }
}
