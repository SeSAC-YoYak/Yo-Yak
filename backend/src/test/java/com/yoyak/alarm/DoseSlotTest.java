package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.yoyak.device.DeviceUser;
import com.yoyak.medication.SlotType;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

// DB 없이 엔티티 메서드만 확인하는 단위 테스트
class DoseSlotTest {

    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final OffsetDateTime SCHEDULED_AT = OffsetDateTime.of(2026, 12, 21, 13, 0, 0, 0, KST);

    private DoseSlot doseSlot;

    @BeforeEach
    void setUp() {
        doseSlot = DoseSlot.create(DeviceUser.create("hash"), LocalDate.of(2026, 12, 21), SlotType.LUNCH, SCHEDULED_AT);
    }

    @Test
    @DisplayName("새 회차는 0단계이고 첫 알림 시각에 처리된다")
    void createdSlot() {
        assertThat(doseSlot.getAlarmStep()).isZero();
        assertThat(doseSlot.getNextAlarmAt()).isEqualTo(SCHEDULED_AT);
    }

    @Test
    @DisplayName("advanceTo는 단계와 다음 처리 시각을 같이 바꾼다")
    void advanceTo() {
        doseSlot.advanceTo(1, SCHEDULED_AT.plusMinutes(15));

        assertThat(doseSlot.getAlarmStep()).isEqualTo(1);
        assertThat(doseSlot.getNextAlarmAt()).isEqualTo(SCHEDULED_AT.plusMinutes(15));
    }

    @Test
    @DisplayName("밀린 회차는 단계를 건너뛸 수 있다 (0 → 3)")
    void skipSteps() {
        doseSlot.advanceTo(3, SCHEDULED_AT.plusMinutes(60));

        assertThat(doseSlot.getAlarmStep()).isEqualTo(3);
    }

    @Test
    @DisplayName("단계를 되돌리거나 같은 단계로 가거나 4를 넘으면 막는다")
    void rejectInvalidStep() {
        doseSlot.advanceTo(2, SCHEDULED_AT.plusMinutes(30));

        assertThatThrownBy(() -> doseSlot.advanceTo(1, SCHEDULED_AT.plusMinutes(15)))
            .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> doseSlot.advanceTo(2, SCHEDULED_AT.plusMinutes(30)))
            .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> doseSlot.advanceTo(5, SCHEDULED_AT.plusMinutes(90)))
            .isInstanceOf(IllegalArgumentException.class);
        assertThat(doseSlot.getAlarmStep()).isEqualTo(2);
    }

    @Test
    @DisplayName("다음 처리 시각 없이 단계만 바꿀 수 없다")
    void rejectNullNextAlarmAt() {
        assertThatThrownBy(() -> doseSlot.advanceTo(1, null))
            .isInstanceOf(NullPointerException.class);
    }

    @Test
    @DisplayName("stopAlarm은 다음 처리 시각을 지우고 단계는 그대로 둔다")
    void stopAlarm() {
        doseSlot.advanceTo(2, SCHEDULED_AT.plusMinutes(30));

        doseSlot.stopAlarm();

        assertThat(doseSlot.getNextAlarmAt()).isNull();
        assertThat(doseSlot.getAlarmStep()).isEqualTo(2);
    }
}
