package com.yoyak.device;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class DeviceTokenProviderTest {

    private final DeviceTokenProvider deviceTokenProvider = new DeviceTokenProvider();

    @Test
    @DisplayName("토큰은 부를 때마다 다른 값이 나온다")
    void generateUniqueToken() {
        assertThat(deviceTokenProvider.generate()).isNotEqualTo(deviceTokenProvider.generate());
    }

    @Test
    @DisplayName("해시는 64자이고 같은 토큰은 항상 같은 해시가 나온다")
    void hashIsStable() {
        String hashed = deviceTokenProvider.hash("abc");

        // "abc"의 SHA-256 표준 결과값
        assertThat(hashed)
            .hasSize(64)
            .isEqualTo("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
            .isEqualTo(deviceTokenProvider.hash("abc"));
    }
}
