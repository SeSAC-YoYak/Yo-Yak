package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.repository.GuardianLinkRepository;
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
    private GuardianLinkRepository guardianLinkRepository;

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
    @DisplayName("표시 확인과 미루기를 저장하면 DB CHECK를 통과하고 값이 남는다")
    void saveDeliveredAndSnoozed() {
        Alarm alarm = alarmRepository.save(Alarm.dose(doseSlot, 3, SCHEDULED_AT.plusMinutes(30)));
        alarm.markDelivered(SCHEDULED_AT.plusMinutes(31));
        alarm.snooze(SCHEDULED_AT.plusMinutes(32));
        entityManager.flush();
        entityManager.clear();

        Alarm saved = alarmRepository.findById(alarm.getId()).orElseThrow();

        assertThat(saved.getDeliveredAt()).isEqualTo(SCHEDULED_AT.plusMinutes(31));
        assertThat(saved.getResponse()).isEqualTo(AlarmResponse.SNOOZE);
        assertThat(saved.getRespondedAt()).isEqualTo(SCHEDULED_AT.plusMinutes(32));
    }

    @Test
    @DisplayName("복용 알림 단계가 1~4가 아니면 만들 수 없다")
    void rejectInvalidStep() {
        assertThatThrownBy(() -> Alarm.dose(doseSlot, 0, SCHEDULED_AT))
            .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> Alarm.dose(doseSlot, 5, SCHEDULED_AT))
            .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    @DisplayName("보호자 알림을 저장하면 DB CHECK를 통과하고 보호자가 받는 사람이 된다")
    void saveGuardianAlarms() {
        DeviceUser guardian = deviceUserRepository.save(
            DeviceUser.create(deviceTokenProvider.hash("alarm-entity-guardian")));
        GuardianLink guardianLink = guardianLinkRepository.save(GuardianLink.connect(
            doseSlot.getDeviceUser().getId(), guardian.getId(), null, SCHEDULED_AT.minusDays(1)));

        alarmRepository.save(Alarm.guardianUnchecked(doseSlot, guardian, guardianLink, SCHEDULED_AT.plusMinutes(30)));
        alarmRepository.save(Alarm.guardianMissed(doseSlot, guardian, guardianLink, SCHEDULED_AT.plusMinutes(75)));
        entityManager.flush();
        entityManager.clear();

        List<Alarm> alarms = alarmRepository.findAllByDoseSlotId(doseSlot.getId());

        assertThat(alarms).extracting(Alarm::getAlarmType)
            .containsExactlyInAnyOrder(AlarmType.GUARDIAN_UNCHECKED, AlarmType.GUARDIAN_MISSED);
        assertThat(alarms).allSatisfy(alarm -> {
            assertThat(alarm.getReceiver().getId()).isEqualTo(guardian.getId());
            assertThat(alarm.getGuardianLink().getId()).isEqualTo(guardianLink.getId());
            assertThat(alarm.getAlarmStep()).isNull();
            assertThat(alarm.getSender()).isNull();
        });
    }

    @Test
    @DisplayName("연결이 해제된 보호자에게는 알림을 만들 수 없다")
    void rejectDisconnectedGuardian() {
        GuardianLink guardianLink = GuardianLink.connect(1L, 2L, null, SCHEDULED_AT.minusDays(1));
        guardianLink.disconnect(1L, SCHEDULED_AT);

        assertThatThrownBy(() -> Alarm.guardianUnchecked(doseSlot, doseSlot.getDeviceUser(), guardianLink, SCHEDULED_AT))
            .isInstanceOf(IllegalArgumentException.class);
    }
}
