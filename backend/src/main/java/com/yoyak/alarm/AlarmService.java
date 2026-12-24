package com.yoyak.alarm;

import com.yoyak.config.AppProperties;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceUser;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Clock;
import java.time.OffsetDateTime;
import java.util.List;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;

@Service
@RequiredArgsConstructor
public class AlarmService {

    private final AlarmRepository alarmRepository;
    private final DoseRecordRepository doseRecordRepository;
    private final AppProperties appProperties;
    private final Clock clock;

    @Transactional(readOnly = true)
    public PendingAlarmsResponse getPendingAlarms(Long deviceUserId) {
        List<PendingAlarmsResponse.PendingAlarm> alarms = alarmRepository
            .findPendingAlarms(deviceUserId, OffsetDateTime.now(clock))
            .stream()
            .map(this::toPendingAlarm)
            .toList();

        return new PendingAlarmsResponse(alarms, appProperties.alarm().pollSeconds());
    }

    // ALM-02: 응답만 기록한다. 다음 알림 시각은 고정 규칙이라 회차는 바꾸지 않는다
    @Transactional
    public AlarmSnoozeResponse snooze(Long deviceUserId, Long alarmId) {
        Alarm alarm = findMyAlarm(deviceUserId, alarmId);
        DoseSlot doseSlot = alarm.getDoseSlot();

        if (!alarm.canSnooze()) {
            throw new BusinessException(ErrorCode.SNOOZE_NOT_ALLOWED);
        }
        // 이미 다 먹은 회차는 응답한 것과 같다
        if (alarm.isResponded() || doseSlot.isFinishedWithoutMissed()) {
            throw new BusinessException(ErrorCode.ALREADY_RESPONDED);
        }
        // 늦게 눌러서 회차가 이미 마지막 단계이거나 미복용 처리됐으면 더 울릴 알림이 없다
        if (!doseSlot.hasNextReminder()) {
            throw new BusinessException(ErrorCode.SNOOZE_NOT_ALLOWED);
        }

        alarm.snooze(OffsetDateTime.now(clock));
        return new AlarmSnoozeResponse(alarm.getId(), toKst(doseSlot.getNextAlarmAt()), doseSlot.getAlarmStep() + 1);
    }

    @Transactional
    public void markDisplayed(Long deviceUserId, Long alarmId) {
        findMyAlarm(deviceUserId, alarmId).markDelivered(OffsetDateTime.now(clock));
    }

    private PendingAlarmsResponse.PendingAlarm toPendingAlarm(Alarm alarm) {
        DoseSlot doseSlot = alarm.getDoseSlot();
        boolean canSnooze = alarm.canSnooze() && doseSlot.hasNextReminder();

        return new PendingAlarmsResponse.PendingAlarm(
            alarm.getId(),
            alarm.getAlarmType(),
            doseSlot.getId(),
            doseSlot.getSlotType(),
            toKst(doseSlot.getScheduledAt()),
            alarm.getAlarmStep(),
            canSnooze,
            canSnooze ? toKst(doseSlot.getNextAlarmAt()) : null,
            doseSlot.isGuardianNotified(),
            countUnchecked(doseSlot),
            nameOf(alarm.getSender()),
            alarm.isForGuardian() ? nameOf(doseSlot.getDeviceUser()) : null);
    }

    private int countUnchecked(DoseSlot doseSlot) {
        return (int) doseRecordRepository.findAlarmTargets(
            doseSlot.getId(),
            AlarmReminderService.ALARM_TARGET_TYPES,
            AlarmReminderService.ALARM_TARGET_STATUSES)
            .stream()
            .filter(doseRecord ->
                doseRecord.getDoseStatus() != DoseStatus.TAKEN)
            .count();
    }

    private Alarm findMyAlarm(Long deviceUserId, Long alarmId) {
        Alarm alarm = alarmRepository.findById(alarmId)
            .orElseThrow(() -> new BusinessException(ErrorCode.ALARM_NOT_FOUND));
        if (!alarm.getReceiver().getId().equals(deviceUserId)) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
        return alarm;
    }

    private static String nameOf(DeviceUser deviceUser) {
        return deviceUser == null ? null : deviceUser.getName();
    }

    private static OffsetDateTime toKst(OffsetDateTime time) {
        return time.atZoneSameInstant(ClockConfig.KST).toOffsetDateTime();
    }

}
