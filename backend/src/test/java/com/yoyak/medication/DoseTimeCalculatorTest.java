package com.yoyak.medication;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceUser;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

// 스프링 없이 계산만 확인한다
class DoseTimeCalculatorTest {

    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);
    private static final List<ScheduleRequest> THREE_MEALS = List.of(
        new ScheduleRequest(TimingType.AFTER_MEAL, SlotType.BREAKFAST, 30),
        new ScheduleRequest(TimingType.AFTER_MEAL, SlotType.LUNCH, 30),
        new ScheduleRequest(TimingType.AFTER_MEAL, SlotType.DINNER, 30));

    private final DoseTimeCalculator calculator = new DoseTimeCalculator();
    private DeviceUser deviceUser;

    @BeforeEach
    void setUp() {
        deviceUser = DeviceUser.create("hash");
        deviceUser.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(12, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));
    }

    @Test
    @DisplayName("식후는 +, 식전·취침 전은 −")
    void alarmTime() {
        assertThat(calculator.alarmTime(deviceUser, TimingType.AFTER_MEAL, SlotType.LUNCH, 30)).isEqualTo("13:00");
        assertThat(calculator.alarmTime(deviceUser, TimingType.BEFORE_MEAL, SlotType.BREAKFAST, 30)).isEqualTo("07:30");
        assertThat(calculator.alarmTime(deviceUser, TimingType.BEDTIME, SlotType.BEDTIME, 30)).isEqualTo("21:30");
        assertThat(calculator.alarmTime(deviceUser, TimingType.AFTER_MEAL, SlotType.DINNER, 0)).isEqualTo("18:30");
    }

    @Test
    @DisplayName("기간: TODAY 오늘, THREE_DAYS +2, CUSTOM +n−1, CONTINUOUS·AS_NEEDED null")
    void endDate() {
        assertThat(calculator.endDate(DurationType.TODAY, TODAY, null)).isEqualTo(TODAY);
        assertThat(calculator.endDate(DurationType.THREE_DAYS, TODAY, null)).isEqualTo("2026-12-23");
        assertThat(calculator.endDate(DurationType.CUSTOM, TODAY, 3)).isEqualTo("2026-12-23");
        assertThat(calculator.endDate(DurationType.CUSTOM, TODAY, 90)).isEqualTo(TODAY.plusDays(89));
        assertThat(calculator.endDate(DurationType.CONTINUOUS, TODAY, null)).isNull();
        assertThat(calculator.endDate(DurationType.AS_NEEDED, TODAY, null)).isNull();
    }

    @Test
    @DisplayName("입력 오류는 400 INVALID_INPUT: BEDTIME 조합, offset, 같은 시간대 두 번, customDays 0·91, 없는 첫 복용 시점")
    void validate() {
        assertInvalid(List.of(new ScheduleRequest(TimingType.BEDTIME, SlotType.DINNER, 30)), DurationType.TODAY, null, null);
        assertInvalid(List.of(new ScheduleRequest(TimingType.AFTER_MEAL, SlotType.BEDTIME, 30)), DurationType.TODAY, null, null);
        assertInvalid(List.of(new ScheduleRequest(TimingType.AFTER_MEAL, SlotType.LUNCH, 15)), DurationType.TODAY, null, null);
        assertInvalid(List.of(new ScheduleRequest(TimingType.AFTER_MEAL, SlotType.LUNCH, 30),
            new ScheduleRequest(TimingType.BEFORE_MEAL, SlotType.LUNCH, 30)), DurationType.TODAY, null, null);
        assertInvalid(THREE_MEALS, DurationType.CUSTOM, 0, null);
        assertInvalid(THREE_MEALS, DurationType.CUSTOM, 91, null);
        assertInvalid(THREE_MEALS, DurationType.CUSTOM, null, null);
        assertInvalid(List.of(), DurationType.TODAY, null, null);
        assertInvalid(List.of(new ScheduleRequest(TimingType.AFTER_MEAL, SlotType.BREAKFAST, 30),
            new ScheduleRequest(TimingType.AFTER_MEAL, SlotType.DINNER, 30)), DurationType.TODAY, null, SlotType.LUNCH);
        assertInvalid(THREE_MEALS, DurationType.AS_NEEDED, null, null);

        calculator.validate(THREE_MEALS, DurationType.CUSTOM, 90, SlotType.LUNCH);
        calculator.validate(List.of(), DurationType.AS_NEEDED, null, null);
    }

    @Test
    @DisplayName("오늘 시간대: 첫 복용 시점 이전과 지난 시간대는 뺀다")
    void todayAlarmTimes() {
        // 10시에 점심부터 → 점심·저녁
        assertThat(calculator.todayAlarmTimes(deviceUser, THREE_MEALS, SlotType.LUNCH, LocalTime.of(10, 0)))
            .extracting(AlarmTime::slotType)
            .containsExactly(SlotType.LUNCH, SlotType.DINNER);
        // 14시에 점심부터 → 점심(13:00)은 지남, 오늘 저녁부터 (12/17 결정)
        assertThat(calculator.todayAlarmTimes(deviceUser, THREE_MEALS, SlotType.LUNCH, LocalTime.of(14, 0)))
            .extracting(AlarmTime::slotType)
            .containsExactly(SlotType.DINNER);
        // 첫 복용 시점이 없으면 지난 것만 뺀다
        assertThat(calculator.todayAlarmTimes(deviceUser, THREE_MEALS, null, LocalTime.of(9, 0)))
            .extracting(AlarmTime::slotType)
            .containsExactly(SlotType.LUNCH, SlotType.DINNER);
    }

    @Test
    @DisplayName("첫 알림: 오늘 남은 첫 시간대, 없으면 내일 첫 시간대, 오늘로 끝나면 null")
    void firstAlarmAt() {
        LocalDate endDate = TODAY.plusDays(2);

        assertThat(calculator.firstAlarmAt(deviceUser, THREE_MEALS, SlotType.LUNCH, TODAY, endDate, LocalTime.of(10, 0)))
            .hasToString("2026-12-21T13:00+09:00");
        assertThat(calculator.firstAlarmAt(deviceUser, THREE_MEALS, SlotType.LUNCH, TODAY, endDate, LocalTime.of(20, 0)))
            .hasToString("2026-12-22T08:30+09:00");
        assertThat(calculator.firstAlarmAt(deviceUser, THREE_MEALS, null, TODAY, TODAY, LocalTime.of(20, 0)))
            .isNull();
        assertThat(calculator.firstAlarmAt(deviceUser, List.of(), null, TODAY, null, LocalTime.of(10, 0)))
            .isNull();
    }

    @Test
    @DisplayName("식사 시간이 없으면 409 ONBOARDING_STEP_INVALID")
    void noMealTimes() {
        DeviceUser newUser = DeviceUser.create("new");

        assertThatThrownBy(() -> calculator.alarmTime(newUser, TimingType.AFTER_MEAL, SlotType.LUNCH, 30))
            .isInstanceOf(BusinessException.class)
            .extracting("errorCode").isEqualTo(ErrorCode.ONBOARDING_STEP_INVALID);
    }

    private void assertInvalid(List<ScheduleRequest> schedules, DurationType durationType,
                               Integer customDays, SlotType firstDoseSlot) {
        assertThatThrownBy(() -> calculator.validate(schedules, durationType, customDays, firstDoseSlot))
            .isInstanceOf(BusinessException.class)
            .extracting("errorCode").isEqualTo(ErrorCode.INVALID_INPUT);
    }
}
