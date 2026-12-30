package com.yoyak.alarm;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.Clock;
import java.time.LocalDate;
import java.util.List;

@Slf4j
@Component
@RequiredArgsConstructor
@ConditionalOnProperty(prefix = "app.alarm", name = "scheduler-enabled", havingValue = "true", matchIfMissing = true)
public class DailySlotScheduler {

    private final DailySlotService dailySlotService;
    private final Clock clock;

    // ALM-03: 매일 00:00 (KST) 빠진 날을 채우고, 기간 끝난 약을 정리하고, 그날 회차를 만든다
    @Scheduled(cron = "0 0 0 * * *", zone = "Asia/Seoul")
    public void createTodaySlots() {
        LocalDate today = LocalDate.now(clock);

        // 약이 COMPLETED로 바뀌면 회차를 만들 수 없으므로, 빠진 날을 먼저 채운다
        createSkippedSlots(today);
        int completedCount = dailySlotService.completeExpired(today);
        int createdCount = 0;

        List<Long> deviceUserIds = dailySlotService.findTargetUserIds(today);

        for (Long deviceUserId : deviceUserIds) {
            try {
                createdCount += dailySlotService.createSlots(deviceUserId, today);
            } catch (RuntimeException exception) {
                log.warn("회차 생성 실패: deviceUserId={}", deviceUserId, exception);
            }
        }
        log.info("오늘 회차 생성: date={}, completedMedicationCount={}, userCount={}, doseRecordCount={}",
            today, completedCount, deviceUserIds.size(), createdCount);
    }

    // 서버가 하루 넘게 꺼져 있던 날의 회차를 만든다. 미복용 처리는 재알림 스케줄러가 한다 (이슈 #95)
    private void createSkippedSlots(LocalDate today) {
        int createdCount = 0;
        for (Long deviceUserId : dailySlotService.findSkippedCheckUserIds(today)) {
            try {
                createdCount += dailySlotService.createSkippedSlots(deviceUserId, today);
            } catch (RuntimeException exception) {
                log.warn("빠진 날 회차 생성 실패: deviceUserId={}", deviceUserId, exception);
            }
        }
        if (createdCount > 0) {
            log.info("빠진 날 회차 생성: date={}, doseRecordCount={}", today, createdCount);
        }
    }

    // 00:00에 서버가 꺼져 있던 날을 위해 켜질 때 한 번 더 돈다. 이미 만든 기록은 건너뛴다
    // 여기서 예외가 나가면 서버가 꺼지므로, 실패는 로그만 남기고 다음 00:00에 다시 한다
    @EventListener(ApplicationReadyEvent.class)
    public void createTodaySlotsOnStartup() {
        try {
            createTodaySlots();
        } catch (RuntimeException exception) {
            log.warn("서버 시작 회차 생성 실패", exception);
        }
    }

}
