package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.medication.SlotType;
import jakarta.persistence.EntityManager;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

@SpringBootTest
@Transactional
class AlarmEntityTest {

    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final OffsetDateTime SCHEDULED_AT = OffsetDateTime.of(2026, 12, 21, 13, 0, 0, 0, KST);

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @Autowired
    private DoseSlotRepository doseSlotRepository;

    @Autowired
    private AlarmRepository alarmRepository;

    @Autowired
    private EntityManager entityManager;

    private DoseSlot doseSlot;

    @BeforeEach
    void setUp() {
        DeviceUser deviceUser = deviceUserRepository.save(
            DeviceUser.create(deviceTokenProvider.hash("alarm-entity-test")));
        doseSlot = doseSlotRepository.save(
            DoseSlot.create(deviceUser, LocalDate.of(2026, 12, 21), SlotType.LUNCH, SCHEDULED_AT));
    }

    @Test
    @DisplayName("복용 알림을 저장하면 DB CHECK를 통과하고 회차 주인이 받는 사람이 된다")
    void saveDoseAlarm() {
        alarmRepository.save(Alarm.dose(doseSlot, 1, SCHEDULED_AT));
        entityManager.flush();
        entityManager.clear();

        List<Alarm> alarms = alarmRepository.findAllByDoseSlotId(doseSlot.getId());

        assertThat(alarms).hasSize(1);
        Alarm alarm = alarms.get(0);
        assertThat(alarm.getAlarmType()).isEqualTo(AlarmType.DOSE);
        assertThat(alarm.getAlarmStep()).isEqualTo(1);
        assertThat(alarm.getReceiver().getId()).isEqualTo(doseSlot.getDeviceUser().getId());
        assertThat(alarm.getSender()).isNull();
        assertThat(alarm.getGuardianLink()).isNull();
        assertThat(alarm.getDeliverAt()).isEqualTo(SCHEDULED_AT);
        assertThat(alarm.getDeliveredAt()).isNull();
        assertThat(alarm.getResponse()).isNull();
    }

    @Test
    @DisplayName("복용 알림 단계가 1~4가 아니면 만들 수 없다")
    void rejectInvalidStep() {
        assertThatThrownBy(() -> Alarm.dose(doseSlot, 0, SCHEDULED_AT))
            .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> Alarm.dose(doseSlot, 5, SCHEDULED_AT))
            .isInstanceOf(IllegalArgumentException.class);
    }
}
