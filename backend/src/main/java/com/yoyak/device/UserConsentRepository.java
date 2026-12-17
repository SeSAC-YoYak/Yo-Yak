package com.yoyak.device;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface UserConsentRepository extends JpaRepository<UserConsent, Long> {

    Optional<UserConsent> findByDeviceUserIdAndConsentTypeAndTermsVersion(
        Long deviceUserId, ConsentType consentType, String termsVersion);

    List<UserConsent> findAllByDeviceUserId(Long deviceUserId);

}
