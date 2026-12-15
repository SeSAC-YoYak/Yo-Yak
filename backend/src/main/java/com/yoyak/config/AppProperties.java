package com.yoyak.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.util.List;

@ConfigurationProperties(prefix = "app")
public record AppProperties(

    String aiServerUrl,
    String internalApiKey,
    Alarm alarm
) {

    public record  Alarm(
        int pollSeconds,
        List<Integer> reminderMinutes,
        int guardianNotifyMinutes,
        int missedAfterLastMinutes
    ){

    }

}
