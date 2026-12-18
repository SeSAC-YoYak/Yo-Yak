package com.yoyak.device;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

@SpringBootTest
@Transactional
class DeviceUserRepositoryTest {

    private static final String TOKEN_HASH = "a".repeat(64);

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private UserConsentRepository userConsentRepository;

    @Test
    @DisplayName("새 기기 사용자는 ACTIVE, 알림 켜짐, 온보딩 0단계로 저장되고 토큰 해시로 찾을 수 있다")
    void saveAndFindByTokenHash() {
        DeviceUser saved = deviceUserRepository.save(DeviceUser.create(TOKEN_HASH));

        DeviceUser found = deviceUserRepository.findByDeviceTokenHash(TOKEN_HASH).orElseThrow();

        assertThat(found.getId()).isEqualTo(saved.getId());
        assertThat(found.getUserStatus()).isEqualTo(UserStatus.ACTIVE);
        assertThat(found.isAlarmEnabled()).isTrue();
        assertThat(found.getOnboardingStep()).isZero();
        assertThat(found.getName()).isNull();
    }

    @Test
    @DisplayName("동의 이력을 사용자·항목·버전으로 찾을 수 있다")
    void saveAndFindConsent() {
        DeviceUser deviceUser = deviceUserRepository.save(DeviceUser.create(TOKEN_HASH));
        userConsentRepository.save(UserConsent.create(deviceUser, ConsentType.TERMS, "v1", true));

        UserConsent found = userConsentRepository
            .findByDeviceUserIdAndConsentTypeAndTermsVersion(deviceUser.getId(), ConsentType.TERMS, "v1")
            .orElseThrow();

        assertThat(found.isAgreed()).isTrue();
        assertThat(found.getAgreedAt()).isNotNull();
    }
}
