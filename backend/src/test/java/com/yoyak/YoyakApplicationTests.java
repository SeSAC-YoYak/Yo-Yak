package com.yoyak;

import static org.assertj.core.api.Assertions.assertThat;

import com.yoyak.config.AppProperties;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

@SpringBootTest
class YoyakApplicationTests {

    @Autowired
    private AppProperties appProperties;

    @Test
    @DisplayName("서버가 켜지고 application.yml의 알림의 값을 읽는다.")
    void contextLoads() {
        AppProperties.Alarm alarm = appProperties.alarm();

        assertThat(alarm.pollSeconds()).isEqualTo(30);
        assertThat(alarm.reminderMinutes()).containsExactly(15,30,60);
        assertThat(alarm.guardianNotifyMinutes()).isEqualTo(30);
        assertThat(alarm.missedAfterLastMinutes()).isEqualTo(15);

    }

}
