package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;

import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.medication.SlotType;
import jakarta.persistence.EntityManager;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.transaction.annotation.Transactional;

// ALM-01 돌려주는 알림 규칙. 부모님(patient)과 보호자(guardian)의 알림을 실제 로컬 DB에서 조회한다
@SpringBootTest
@Transactional
class AlarmPendingQueryTest {

    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);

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

    private DeviceUser patient;
    private DeviceUser guardian;
    private GuardianLink guardianLink;
    private DoseSlot lunch;

    @BeforeEach
    void setUp() {
        patient = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash("alarm-pending-patient")));
        guardian = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash("alarm-pending-guardian")));
        guardianLink = connect();
        lunch = slot(patient, SlotType.LUNCH, at(13, 0));
    }

    @Test
    @DisplayName("진행 중인 회차에 1~3단계가 쌓여 있으면 3단계만 돌려준다")
    void latestStepOnly() {
        dose(lunch, 1, at(13, 0));
        dose(lunch, 2, at(13, 15));
        Alarm third = dose(lunch, 3, at(13, 30));

        assertThat(pendingIds(patient, at(13, 40))).containsExactly(third.getId());
    }

    @Test
    @DisplayName("최근 알림을 미뤘으면 응답하지 않은 이전 단계가 다시 나오지 않는다")
    void snoozedLatest() {
        dose(lunch, 1, at(13, 0));
        dose(lunch, 2, at(13, 15));
        dose(lunch, 3, at(13, 30)).snooze(at(13, 31));

        assertThat(pendingIds(patient, at(13, 40))).isEmpty();
    }

    @Test
    @DisplayName("미룬 뒤 다음 단계 알림이 생기면 그 알림을 돌려준다")
    void nextStepAfterSnooze() {
        dose(lunch, 3, at(13, 30)).snooze(at(13, 31));
        Alarm last = dose(lunch, 4, at(14, 0));

        assertThat(pendingIds(patient, at(14, 0))).containsExactly(last.getId());
    }

    @Test
    @DisplayName("표시 시각이 아직 안 된 알림은 돌려주지 않고, 표시 시각부터 돌려준다")
    void beforeDeliverAt() {
        Alarm first = dose(lunch, 1, at(13, 0));

        assertThat(pendingIds(patient, at(12, 59))).isEmpty();
        assertThat(pendingIds(patient, at(13, 0))).containsExactly(first.getId());
    }

    @Test
    @DisplayName("진행 중인 회차가 둘이면 회차마다 1개씩, 최근 알림부터 돌려준다")
    void twoOngoingSlots() {
        DoseSlot another = slot(patient, SlotType.LUNCH, at(13, 20));
        Alarm lunchAlarm = dose(lunch, 2, at(13, 15));
        Alarm anotherAlarm = dose(another, 1, at(13, 20));

        assertThat(pendingIds(patient, at(13, 25))).containsExactly(anotherAlarm.getId(), lunchAlarm.getId());
    }

    @Test
    @DisplayName("끝난 회차의 알림은 다음 알림이 생기기 전까지 가장 최근 1개만 남는다")
    void finishedSlots() {
        DoseSlot breakfast = slot(patient, SlotType.BREAKFAST, at(8, 30));
        dose(breakfast, 4, at(9, 30));
        breakfast.stopAlarm();
        Alarm lunchLast = dose(lunch, 4, at(14, 0));
        lunch.stopAlarm();

        assertThat(pendingIds(patient, at(18, 0))).containsExactly(lunchLast.getId());

        DoseSlot dinner = slot(patient, SlotType.DINNER, at(19, 0));
        Alarm dinnerFirst = dose(dinner, 1, at(19, 0));

        assertThat(pendingIds(patient, at(19, 0))).containsExactly(dinnerFirst.getId());
    }

    @Test
    @DisplayName("끝난 회차의 복용 알림과 한 번 더 알림은 날짜가 지나면 돌려주지 않는다")
    void finishedSlotAfterMidnight() {
        dose(lunch, 4, at(14, 0));
        Alarm nudge = alarmRepository.save(Alarm.nudge(lunch, guardian, guardianLink, at(14, 10)));
        lunch.stopAlarm();

        assertThat(pendingIds(patient, at(23, 59))).containsExactly(nudge.getId());
        assertThat(pendingIds(patient, at(0, 0).plusDays(1))).isEmpty();
    }

    @Test
    @DisplayName("자정을 넘겨 아직 알림 중인 어제 회차와 보호자의 미복용 알림은 날짜가 지나도 남는다")
    void remainAfterMidnight() {
        lunch.stopAlarm();
        Alarm missed = missed(guardianLink, at(14, 15));
        Alarm bedtime = dose(slot(patient, SlotType.BEDTIME, at(23, 30)), 2, at(23, 45));

        assertThat(pendingIds(patient, at(0, 10).plusDays(1))).containsExactly(bedtime.getId());
        assertThat(pendingIds(guardian, at(0, 10).plusDays(1))).containsExactly(missed.getId());
    }

    @Test
    @DisplayName("보호자 본인의 약 알림이 더 새로워도 부모님의 미복용 알림은 남는다")
    void guardianOwnAlarmDoesNotHideMissed() {
        lunch.stopAlarm();
        Alarm missed = missed(guardianLink, at(14, 15));
        Alarm ownDose = dose(slot(guardian, SlotType.LUNCH, at(14, 30)), 1, at(14, 30));

        assertThat(pendingIds(guardian, at(14, 40))).containsExactly(ownDose.getId(), missed.getId());
    }

    @Test
    @DisplayName("연결을 해제하면 보호자 알림은 빠지고 본인 약 알림은 남는다")
    void disconnected() {
        missed(guardianLink, at(14, 15));
        Alarm ownDose = dose(slot(guardian, SlotType.LUNCH, at(13, 0)), 1, at(13, 0));
        guardianLink.disconnect(patient.getId(), at(14, 20));

        assertThat(pendingIds(guardian, at(14, 40))).containsExactly(ownDose.getId());
    }

    @Test
    @DisplayName("해제 후 다시 연결해도 옛 연결의 알림은 되살아나지 않는다")
    void reconnected() {
        missed(guardianLink, at(14, 15));
        guardianLink.disconnect(patient.getId(), at(14, 20));
        entityManager.flush();
        connect();

        assertThat(pendingIds(guardian, at(14, 40))).isEmpty();
    }

    @Test
    @DisplayName("부모님이 알림을 끄면 이미 쌓인 복용 알림과 보호자 알림을 모두 돌려주지 않는다")
    void alarmDisabled() {
        dose(lunch, 3, at(13, 30));
        missed(guardianLink, at(14, 15));
        // 알림 끄기 API(SET-01)가 아직 없어서 값을 직접 넣는다
        ReflectionTestUtils.setField(patient, "alarmEnabled", false);

        assertThat(pendingIds(patient, at(14, 40))).isEmpty();
        assertThat(pendingIds(guardian, at(14, 40))).isEmpty();
    }

    // 바꾼 값을 DB에 먼저 보내고 조회한다
    private List<Long> pendingIds(DeviceUser receiver, OffsetDateTime now) {
        entityManager.flush();
        return alarmRepository.findPendingAlarms(receiver.getId(), now).stream().map(Alarm::getId).toList();
    }

    private GuardianLink connect() {
        return guardianLinkRepository.save(
            GuardianLink.connect(patient.getId(), guardian.getId(), null, at(8, 0)));
    }

    // 다음 처리 시각(next_alarm_at)이 있으므로 진행 중인 회차다. 끝난 회차는 stopAlarm()을 부른다
    private DoseSlot slot(DeviceUser deviceUser, SlotType slotType, OffsetDateTime scheduledAt) {
        return doseSlotRepository.save(DoseSlot.create(deviceUser, TODAY, slotType, scheduledAt));
    }

    private Alarm dose(DoseSlot doseSlot, int alarmStep, OffsetDateTime deliverAt) {
        return alarmRepository.save(Alarm.dose(doseSlot, alarmStep, deliverAt));
    }

    private Alarm missed(GuardianLink link, OffsetDateTime deliverAt) {
        return alarmRepository.save(Alarm.guardianMissed(lunch, guardian, link, deliverAt));
    }

    private static OffsetDateTime at(int hour, int minute) {
        return OffsetDateTime.of(TODAY, LocalTime.of(hour, minute), KST);
    }
}
