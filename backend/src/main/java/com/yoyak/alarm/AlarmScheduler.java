package com.yoyak.alarm;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.Clock;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.concurrent.TimeUnit;

@Slf4j
@Component
@RequiredArgsConstructor
@ConditionalOnProperty(prefix = "app.alarm", name = "scheduler-enabled", havingValue = "true", matchIfMissing = true)
public class AlarmScheduler {

    private final DoseSlotRepository doseSlotRepository;
    private final AlarmReminderService alarmReminderService;
    private final Clock clock;

    @Scheduled(fixedDelayString = "${app.alarm.poll-seconds}", timeUnit = TimeUnit.SECONDS)
    public void processDueSlots() {
        List<Long> doseSlotIds = doseSlotRepository.findDueSlotIds(
            OffsetDateTime.now(clock), AlarmStepPolicy.LAST_STEP);
        for(Long doseSlotId : doseSlotIds) {
            try{
                alarmReminderService.process(doseSlotId);
            } catch (RuntimeException exception) {
                log.warn("재알림 처리 실패: doseSlotId={}", doseSlotId, exception);
            }
        }
    }

}
