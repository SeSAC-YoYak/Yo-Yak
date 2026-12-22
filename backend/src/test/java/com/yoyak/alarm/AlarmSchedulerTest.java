package com.yoyak.alarm;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.BDDMockito.given;
import static org.mockito.BDDMockito.willThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

import com.yoyak.config.ClockConfig;
import java.time.Clock;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

// DB 없이 가짜(mock) Repository·서비스로 스케줄러의 흐름만 확인한다
class AlarmSchedulerTest {

    private static final OffsetDateTime NOW = OffsetDateTime.of(2026, 12, 21, 13, 0, 0, 0, ZoneOffset.ofHours(9));

    private final DoseSlotRepository doseSlotRepository = mock(DoseSlotRepository.class);
    private final AlarmReminderService alarmReminderService = mock(AlarmReminderService.class);
    private final AlarmScheduler alarmScheduler = new AlarmScheduler(
        doseSlotRepository, alarmReminderService, Clock.fixed(NOW.toInstant(), ClockConfig.KST));

    @Test
    @DisplayName("지금 시각과 마지막 단계(4)로 회차를 찾고, 회차마다 서비스를 부른다")
    void processEachSlot() {
        given(doseSlotRepository.findDueSlotIds(any(), eq(4))).willReturn(List.of(1L, 2L));

        alarmScheduler.processDueSlots();

        verify(doseSlotRepository).findDueSlotIds(NOW, 4);
        verify(alarmReminderService).process(1L);
        verify(alarmReminderService).process(2L);
    }

    @Test
    @DisplayName("한 회차가 실패해도 다음 회차는 처리한다")
    void continueAfterFailure() {
        given(doseSlotRepository.findDueSlotIds(any(), eq(4))).willReturn(List.of(1L, 2L, 3L));
        willThrow(new IllegalStateException("테스트 실패")).given(alarmReminderService).process(2L);

        alarmScheduler.processDueSlots();

        verify(alarmReminderService).process(1L);
        verify(alarmReminderService).process(2L);
        verify(alarmReminderService).process(3L);
    }
}
