package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThatCode;
import static org.mockito.BDDMockito.given;
import static org.mockito.BDDMockito.willThrow;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

import com.yoyak.config.ClockConfig;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;

// DB 없이 가짜(mock) 서비스로 매일 회차 생성 흐름만 확인한다
class DailySlotSchedulerTest {

    // 2026-12-21T15:00Z = 2026-12-22 00:00 KST
    private static final Instant MIDNIGHT_KST = Instant.parse("2026-12-21T15:00:00Z");
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 22);

    private final DailySlotService dailySlotService = mock(DailySlotService.class);
    private final DailySlotScheduler dailySlotScheduler = new DailySlotScheduler(
        dailySlotService, Clock.fixed(MIDNIGHT_KST, ClockConfig.KST));

    @Test
    @DisplayName("한국 시간 날짜로 기간 끝난 약을 먼저 정리하고, 사용자마다 회차를 만든다")
    void completeThenCreate() {
        given(dailySlotService.findTargetUserIds(TODAY)).willReturn(List.of(1L, 2L));

        dailySlotScheduler.createTodaySlots();

        InOrder inOrder = inOrder(dailySlotService);
        inOrder.verify(dailySlotService).completeExpired(TODAY);
        inOrder.verify(dailySlotService).findTargetUserIds(TODAY);
        inOrder.verify(dailySlotService).createSlots(1L, TODAY);
        inOrder.verify(dailySlotService).createSlots(2L, TODAY);
    }

    @Test
    @DisplayName("한 사용자가 실패해도 다음 사용자 회차는 만든다")
    void continueAfterFailure() {
        given(dailySlotService.findTargetUserIds(TODAY)).willReturn(List.of(1L, 2L, 3L));
        willThrow(new IllegalStateException("테스트 실패")).given(dailySlotService).createSlots(2L, TODAY);

        dailySlotScheduler.createTodaySlots();

        verify(dailySlotService).createSlots(1L, TODAY);
        verify(dailySlotService).createSlots(2L, TODAY);
        verify(dailySlotService).createSlots(3L, TODAY);
    }

    @Test
    @DisplayName("빠진 날 회차는 기간 끝난 약을 정리하기 전에 만들고, 실패해도 오늘 회차는 만든다")
    void createSkippedBeforeComplete() {
        given(dailySlotService.findSkippedCheckUserIds(TODAY)).willReturn(List.of(1L, 2L));
        given(dailySlotService.findTargetUserIds(TODAY)).willReturn(List.of(1L));
        willThrow(new IllegalStateException("테스트 실패")).given(dailySlotService).createSkippedSlots(1L, TODAY);

        dailySlotScheduler.createTodaySlots();

        InOrder inOrder = inOrder(dailySlotService);
        inOrder.verify(dailySlotService).createSkippedSlots(1L, TODAY);
        inOrder.verify(dailySlotService).createSkippedSlots(2L, TODAY);
        inOrder.verify(dailySlotService).completeExpired(TODAY);
        inOrder.verify(dailySlotService).createSlots(1L, TODAY);
    }

    @Test
    @DisplayName("서버가 켜질 때도 같은 작업을 한 번 한다")
    void runOnStartup() {
        given(dailySlotService.findTargetUserIds(TODAY)).willReturn(List.of(1L));

        dailySlotScheduler.createTodaySlotsOnStartup();

        verify(dailySlotService).completeExpired(TODAY);
        verify(dailySlotService).createSlots(1L, TODAY);
    }

    @Test
    @DisplayName("서버가 켜질 때 실패해도 예외를 밖으로 던지지 않는다 (서버가 꺼지지 않게)")
    void startupFailureDoesNotStopServer() {
        willThrow(new IllegalStateException("테스트 실패")).given(dailySlotService).completeExpired(TODAY);

        assertThatCode(dailySlotScheduler::createTodaySlotsOnStartup).doesNotThrowAnyException();
    }
}
