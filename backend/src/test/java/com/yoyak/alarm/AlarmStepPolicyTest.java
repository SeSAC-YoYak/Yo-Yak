package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.yoyak.config.AppProperties;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

// 스프링 없이 계산만 확인하는 단위 테스트. 첫 알림 13:00 기준 (ALM-03 단계표)
class AlarmStepPolicyTest {

    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final OffsetDateTime SCHEDULED_AT = at(13, 0);

    private final AlarmStepPolicy policy = new AlarmStepPolicy(properties(List.of(15, 30, 60)));

    @Test
    @DisplayName("첫 알림 시각 전이면 보낼 단계가 없다")
    void beforeFirstAlarm() {
        assertThat(policy.dueStep(SCHEDULED_AT, 0, at(12, 59))).isEmpty();
    }

    @Test
    @DisplayName("13:00 1단계(다음 13:15), 13:15 2단계(다음 13:30), 13:30 3단계(다음 14:00), 14:00 4단계(다음 14:15)")
    void stepsOnTime() {
        assertStep(policy.dueStep(SCHEDULED_AT, 0, at(13, 0)), 1, at(13, 0), at(13, 15));
        assertStep(policy.dueStep(SCHEDULED_AT, 1, at(13, 15)), 2, at(13, 15), at(13, 30));
        assertStep(policy.dueStep(SCHEDULED_AT, 2, at(13, 30)), 3, at(13, 30), at(14, 0));
        assertStep(policy.dueStep(SCHEDULED_AT, 3, at(14, 0)), 4, at(14, 0), at(14, 15));
    }

    @Test
    @DisplayName("4단계를 보낸 뒤에는 보낼 단계가 없다 (14:15 미복용 처리는 12/22)")
    void afterLastStep() {
        assertThat(policy.dueStep(SCHEDULED_AT, 4, at(14, 15))).isEmpty();
        assertThat(policy.dueStep(SCHEDULED_AT, 4, at(18, 0))).isEmpty();
    }

    @Test
    @DisplayName("이미 보낸 단계는 다시 보내지 않는다 (1단계 보낸 뒤 13:10)")
    void alreadySent() {
        assertThat(policy.dueStep(SCHEDULED_AT, 1, at(13, 10))).isEmpty();
    }

    @Test
    @DisplayName("밀린 회차는 지금 시각에 맞는 단계로 건너뛴다 (13:40 → 3단계, 14:05 → 4단계)")
    void catchUp() {
        assertStep(policy.dueStep(SCHEDULED_AT, 0, at(13, 40)), 3, at(13, 30), at(14, 0));
        assertStep(policy.dueStep(SCHEDULED_AT, 0, at(14, 5)), 4, at(14, 0), at(14, 15));
        assertStep(policy.dueStep(SCHEDULED_AT, 1, at(14, 5)), 4, at(14, 0), at(14, 15));
    }

    @Test
    @DisplayName("다시 알림 간격이 3개가 아니면 서버가 켜지지 않게 막는다")
    void invalidReminderMinutes() {
        assertThatThrownBy(() -> new AlarmStepPolicy(properties(List.of(15, 30))))
            .isInstanceOf(IllegalStateException.class);
    }

    @Test
    @DisplayName("미복용 처리 시각은 첫 알림 + 75분 (13:00 → 14:15)")
    void missedAt() {
        assertThat(policy.missedAt(SCHEDULED_AT)).isEqualTo(at(14, 15));
    }

    @Test
    @DisplayName("보호자 미확인 알림 시각은 첫 알림 + 30분 (13:00 → 13:30)")
    void guardianNotifyAt() {
        assertThat(policy.guardianNotifyAt(SCHEDULED_AT)).isEqualTo(at(13, 30));
    }

    @Test
    @DisplayName("보호자 알림 시각이 알림 단계 시각이 아니면 서버가 켜지지 않게 막는다")
    void invalidGuardianNotifyMinutes() {
        AppProperties properties = new AppProperties("http://localhost:8000", "test-key",
            new AppProperties.Alarm(30, List.of(15, 30, 60), 20, 15));

        assertThatThrownBy(() -> new AlarmStepPolicy(properties))
            .isInstanceOf(IllegalStateException.class);
    }

    private static void assertStep(Optional<AlarmStep> actual, int step,
                                   OffsetDateTime deliverAt, OffsetDateTime nextAlarmAt) {
        assertThat(actual).contains(new AlarmStep(step, deliverAt, nextAlarmAt));
    }

    private static AppProperties properties(List<Integer> reminderMinutes) {
        return new AppProperties("http://localhost:8000", "test-key",
            new AppProperties.Alarm(30, reminderMinutes, 30, 15));
    }

    private static OffsetDateTime at(int hour, int minute) {
        return OffsetDateTime.of(2026, 12, 21, hour, minute, 0, 0, KST);
    }
}
