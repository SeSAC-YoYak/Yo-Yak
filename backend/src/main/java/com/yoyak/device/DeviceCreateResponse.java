package com.yoyak.device;

public record DeviceCreateResponse (
    String deviceToken,
    Integer onboardingStep) {

}
