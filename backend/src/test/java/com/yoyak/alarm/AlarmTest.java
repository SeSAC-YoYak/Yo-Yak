package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.yoyak.device.DeviceUser;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.medication.SlotType;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

// DB 없이 엔티티 메서드만 확인하는 단위 테스트
class AlarmTest {

    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final OffsetDateTime SCHEDULED_AT = OffsetDateTime.of(2026, 12, 21, 13, 0, 0, 0, KST);

    private DoseSlot doseSlot;

    @BeforeEach
    void setUp() {
        doseSlot = DoseSlot.create(DeviceUser.create("hash"), LocalDate.of(2026, 12, 21), SlotType.LUNCH, SCHEDULED_AT);
    }

    @Test
    @DisplayName("표시 확인은 처음 띄운 시각만 남긴다")
    void markDeliveredOnce() {
        Alarm alarm = Alarm.dose(doseSlot, 1, SCHEDULED_AT);

        alarm.markDelivered(SCHEDULED_AT.plusSeconds(10));
        alarm.markDelivered(SCHEDULED_AT.plusSeconds(40));

        assertThat(alarm.getDeliveredAt()).isEqualTo(SCHEDULED_AT.plusSeconds(10));
        assertThat(alarm.isResponded()).isFalse();
    }

    @Test
    @DisplayName("미루면 응답과 시각을 남기고 회차의 다음 알림 시각은 그대로 둔다")
    void snooze() {
        doseSlot.advanceTo(1, SCHEDULED_AT.plusMinutes(15));
        Alarm alarm = Alarm.dose(doseSlot, 1, SCHEDULED_AT);

        alarm.snooze(SCHEDULED_AT.plusMinutes(2));

        assertThat(alarm.isResponded()).isTrue();
        assertThat(alarm.getResponse()).isEqualTo(AlarmResponse.SNOOZE);
        assertThat(alarm.getRespondedAt()).isEqualTo(SCHEDULED_AT.plusMinutes(2));
        assertThat(doseSlot.getNextAlarmAt()).isEqualTo(SCHEDULED_AT.plusMinutes(15));
        assertThat(doseSlot.getAlarmStep()).isEqualTo(1);
    }

    @Test
    @DisplayName("1~3단계는 미룰 수 있고 마지막 4단계는 미룰 수 없다")
    void lastStepCannotSnooze() {
        Alarm lastAlarm = Alarm.dose(doseSlot, 4, SCHEDULED_AT.plusMinutes(60));

        assertThat(Alarm.dose(doseSlot, 3, SCHEDULED_AT.plusMinutes(30)).canSnooze()).isTrue();
        assertThat(lastAlarm.canSnooze()).isFalse();
        assertThatThrownBy(() -> lastAlarm.snooze(SCHEDULED_AT.plusMinutes(61)))
            .isInstanceOf(IllegalStateException.class);
        assertThat(lastAlarm.isResponded()).isFalse();
    }

    @Test
    @DisplayName("보호자 알림은 미룰 수 없다")
    void guardianAlarmCannotSnooze() {
        GuardianLink guardianLink = GuardianLink.connect(1L, 2L, null, SCHEDULED_AT.minusDays(1));
        Alarm alarm = Alarm.guardianUnchecked(
            doseSlot, DeviceUser.create("guardian-hash"), guardianLink, SCHEDULED_AT.plusMinutes(30));

        assertThat(alarm.canSnooze()).isFalse();
        assertThatThrownBy(() -> alarm.snooze(SCHEDULED_AT.plusMinutes(31)))
            .isInstanceOf(IllegalStateException.class);
    }

    @Test
    @DisplayName("이미 미룬 알림은 다시 미룰 수 없고 처음 시각이 남는다")
    void rejectSecondSnooze() {
        Alarm alarm = Alarm.dose(doseSlot, 2, SCHEDULED_AT.plusMinutes(15));
        alarm.snooze(SCHEDULED_AT.plusMinutes(16));

        assertThatThrownBy(() -> alarm.snooze(SCHEDULED_AT.plusMinutes(17)))
            .isInstanceOf(IllegalStateException.class);
        assertThat(alarm.getRespondedAt()).isEqualTo(SCHEDULED_AT.plusMinutes(16));
    }

    @Test
    @DisplayName("[먹었어요]로 응답하면 TAKE와 시각이 남는다 (마지막 4단계도 됨)")
    void take() {
        Alarm alarm = Alarm.dose(doseSlot, 4, SCHEDULED_AT.plusMinutes(60));

        alarm.take(SCHEDULED_AT.plusMinutes(61));

        assertThat(alarm.getResponse()).isEqualTo(AlarmResponse.TAKE);
        assertThat(alarm.getRespondedAt()).isEqualTo(SCHEDULED_AT.plusMinutes(61));
    }

    @Test
    @DisplayName("이미 미룬 알림은 처음 응답이 그대로 남는다")
    void takeAfterSnooze() {
        Alarm alarm = Alarm.dose(doseSlot, 1, SCHEDULED_AT);
        alarm.snooze(SCHEDULED_AT.plusMinutes(1));

        alarm.take(SCHEDULED_AT.plusMinutes(5));

        assertThat(alarm.getResponse()).isEqualTo(AlarmResponse.SNOOZE);
        assertThat(alarm.getRespondedAt()).isEqualTo(SCHEDULED_AT.plusMinutes(1));
    }

    @Test
    @DisplayName("보호자 알림에는 복용 응답을 남길 수 없다")
    void guardianAlarmCannotTake() {
        GuardianLink guardianLink = GuardianLink.connect(1L, 2L, null, SCHEDULED_AT.minusDays(1));
        Alarm alarm = Alarm.guardianUnchecked(
            doseSlot, DeviceUser.create("guardian-hash"), guardianLink, SCHEDULED_AT.plusMinutes(30));

        assertThatThrownBy(() -> alarm.take(SCHEDULED_AT.plusMinutes(31)))
            .isInstanceOf(IllegalStateException.class);
        assertThat(alarm.isResponded()).isFalse();
    }
}
