package com.yoyak.device;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.health.HealthInfoService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Map;

@Slf4j
@Service
@RequiredArgsConstructor
public class OnboardingService {

    // ONB-03은 1단계(동의)와 2단계(식사 시간)를 마친 뒤에만 부를 수 있다
    private static final int REQUIRED_STEP_FOR_COMPLETE = 2;

    private final DeviceUserRepository deviceUserRepository;
    private final UserConsentRepository userConsentRepository;
    private final HealthInfoService healthInfoService;

    // 온보딩 필수 동의 3개
    @Transactional
    public OnboardingStepResponse saveConsent(Long deviceUserId,
                                              OnboardingConsentRequest request) {

        Map<ConsentType, Boolean> consents = request.consents().toMap();
        validateRequiredConsents(consents);

        DeviceUser deviceUser = deviceUserRepository.findById(deviceUserId)
            .orElseThrow(() ->
                new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID));

        deviceUser.saveBasicInfo(request.name(), request.birthDate());

        String termsVersion = request.termsVersion();
        consents.forEach((consentType, isAgreed) ->
            userConsentRepository
                .findByDeviceUserIdAndConsentTypeAndTermsVersion(deviceUserId, consentType, termsVersion)
                .ifPresentOrElse(
                    userConsent -> userConsent.changeAgreement(isAgreed),
                    () -> userConsentRepository.save(
                        UserConsent.create(deviceUser, consentType, termsVersion, isAgreed))));

        log.info("온보딩 동의·기본 정보 저장: deviceUserId= {}, onboardingStep={}",
            deviceUserId, deviceUser.getOnboardingStep());

        return new OnboardingStepResponse((deviceUser.getOnboardingStep()));

    }

    // 온보딩 식사 시간 취침 저장
    @Transactional
    public MealTimesResponse saveMealTimes(Long deviceUserId,
                                           MealTimesRequest request) {

        DeviceUser deviceUser = deviceUserRepository.findById(deviceUserId)
            .orElseThrow(() ->
                new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID));

        deviceUser.saveMealTimes(request.breakfastTime(),
                                 request.lunchTime(),
                                 request.dinnerTime(),
                                 request.bedTime());

        int regeneratedSlotCount = 0;

        log.info("식사·취침 시간 저장: deviceUSerId={}, onboardingStep={}",
            deviceUserId, deviceUser.getOnboardingStep());

        return new MealTimesResponse(deviceUser.getOnboardingStep(), regeneratedSlotCount);

    }

    // ONB-03: 건강 정보 저장(건너뛰기 가능) → 온보딩 완료
    @Transactional
    public OnboardingCompleteResponse completeOnboarding(Long deviceUserId,
                                                         OnboardingCompleteRequest request) {

        DeviceUser deviceUser = deviceUserRepository.findById(deviceUserId)
            .orElseThrow(() ->
                new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID));

        if (deviceUser.getOnboardingStep() < REQUIRED_STEP_FOR_COMPLETE) {
            throw new BusinessException(ErrorCode.ONBOARDING_STEP_INVALID);
        }

        if (!request.skipped() && request.health() != null) {
            healthInfoService.replaceHealthInfo(deviceUser, request.health());
        }
        deviceUser.completeOnboarding();

        // 약 등록 API를 만든 뒤 medication 테이블에서 확인한다
        boolean hasMedication = false;

        log.info("온보딩 완료: deviceUserId={}, skipped={}", deviceUserId, request.skipped());

        return new OnboardingCompleteResponse(deviceUser.getOnboardedAt(), hasMedication);
    }


    private void validateRequiredConsents(Map<ConsentType, Boolean> consents) {
        boolean isAllRequiredAgreed = consents.entrySet().stream()
            .filter(entry ->
                entry.getKey().isRequired())
            .allMatch(Map.Entry::getValue);
        if (!isAllRequiredAgreed) {
            throw new BusinessException(ErrorCode.CONSENT_REQUIRED);
        }
    }

}
