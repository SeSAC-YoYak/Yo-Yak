package com.yoyak.alarm;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationSchedule;
import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.Prescription;
import com.yoyak.record.CheckedVia;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.device.DeviceUser;
import com.yoyak.medication.DurationType;
import com.yoyak.record.DoseStatus;
import java.util.Optional;
import java.util.function.Function;
import java.time.Clock;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// TDY-01 오늘 화면 (SCR-020)
@Service
@RequiredArgsConstructor
public class TodayService {

    private final DeviceUserRepository deviceUserRepository;
    private final MedicationRepository medicationRepository;
    private final DoseRecordRepository doseRecordRepository;
    private final AlarmRepository alarmRepository;
    private final TimingTypeResolver timingTypeResolver;
    private final Clock clock;

    @Transactional(readOnly = true)
    public TodayResponse getToday(Long deviceUserId) {
        return getToday(deviceUserId, OffsetDateTime.now(clock));
    }

    // 테스트에서 시각을 정해 부를 수 있게 나눈다 (RecordService와 같은 방식)
    @Transactional(readOnly = true)
    TodayResponse getToday(Long deviceUserId, OffsetDateTime now) {
        LocalDate today = toKst(now).toLocalDate();
        DeviceUser deviceUser = deviceUserRepository.findById(deviceUserId)
            .orElseThrow(() -> new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID));

        List<Medication> medications = findActiveMedications(deviceUserId, today);
        // 어제 회차는 지난 미복용과, 자정을 넘겨 아직 알림 중인 회차(예: 23:30)에 쓴다
        List<DoseRecord> doseRecords = doseRecordRepository.findSlotRecords(
            deviceUserId, today.minusDays(1), today, AlarmReminderService.ALARM_TARGET_STATUSES);
        List<DoseRecord> todayRecords = doseRecords.stream()
            .filter(doseRecord -> doseRecord.getDoseSlot().getSlotDate().equals(today))
            .filter(doseRecord -> doseRecord.getMedication().getMedicationStatus() == MedicationStatus.ACTIVE)
            .toList();

        // 알림을 끄면 다시 알리지 않으므로 알림 카드도 없다. 체크는 일정에서 한다 (정책정의서 3번, 12/11 결정)
        TodayResponse.ActiveAlarm activeAlarm = deviceUser.isAlarmEnabled()
            ? findActiveAlarm(doseRecords, today, now)
            : null;
        List<TodayResponse.PastMissed> pastMissed = toPastMissed(doseRecords, today);
        // 마지막 약이 어제 끝났어도 고칠 기록이나 울리는 알림이 있으면 빈 화면 대신 카드를 보여준다
        boolean hasMedication = !medications.isEmpty() || !pastMissed.isEmpty() || activeAlarm != null;

        return new TodayResponse(
            today,
            hasMedication,
            countRemaining(todayRecords),
            toProgress(todayRecords, now),
            activeAlarm,
            pastMissed,
            toSlots(todayRecords),
            toAsNeeded(deviceUserId, medications, today),
            toEndedToday(medications, today));
    }

    // 기간이 끝난 약은 00:00 작업이 COMPLETED로 바꾼다. 아직 안 바뀐 약도 날짜로 한 번 더 거른다
    private List<Medication> findActiveMedications(Long deviceUserId, LocalDate today) {
        return medicationRepository
            .findAllByDeviceUserIdAndMedicationStatusOrderById(deviceUserId, MedicationStatus.ACTIVE)
            .stream()
            .filter(medication -> medication.getEndDate() == null || !medication.getEndDate().isBefore(today))
            .toList();
    }

    // 아직 먹지 않은 처방약·일반의약품. 앞으로 먹을 회차도 센다
    private int countRemaining(List<DoseRecord> todayRecords) {
        return (int) todayRecords.stream()
            .filter(TodayService::isAlarmTarget)
            .filter(doseRecord -> !doseRecord.isTaken())
            .count();
    }

    // 정책정의서 6번 (12/9 결정): 첫 알림 시각이 지난 회차만 넣고, 약과 영양제를 따로 센다
    private TodayResponse.Progress toProgress(List<DoseRecord> todayRecords, OffsetDateTime now) {
        Map<Boolean, List<DoseRecord>> elapsed = todayRecords.stream()
            .filter(doseRecord -> !doseRecord.getDoseSlot().getScheduledAt().isAfter(now))
            .collect(Collectors.partitioningBy(TodayService::isAlarmTarget));
        return new TodayResponse.Progress(toCount(elapsed.get(true)), toCount(elapsed.get(false)));
    }

    private TodayResponse.Count toCount(List<DoseRecord> doseRecords) {
        int taken = (int) doseRecords.stream().filter(DoseRecord::isTaken).count();
        return new TodayResponse.Count(taken, doseRecords.size());
    }

    private List<TodayResponse.Slot> toSlots(List<DoseRecord> todayRecords) {
        Map<Long, List<MedicationSchedule>> schedules = timingTypeResolver.findSchedules(todayRecords);
        return groupBySlot(todayRecords).entrySet().stream()
            .map(entry -> new TodayResponse.Slot(
                entry.getKey().getId(),
                entry.getKey().getSlotType(),
                toKst(entry.getKey().getScheduledAt()),
                entry.getValue().stream()
                    .map(doseRecord -> toItem(doseRecord, schedules))
                    .toList()))
            .toList();
    }

    private TodayResponse.Item toItem(DoseRecord doseRecord, Map<Long, List<MedicationSchedule>> schedules) {
        Medication medication = doseRecord.getMedication();
        Prescription prescription = medication.getPrescription();
        List<MedicationSchedule> medicationSchedules = schedules.get(medication.getId());
        return new TodayResponse.Item(
            doseRecord.getId(),
            medication.getId(),
            medication.getMedicationType(),
            medication.getDisplayName(),
            prescription == null ? null : prescription.getPrescriptionName(),
            doseRecord.getDoseAmount(),
            doseRecord.getDoseUnit(),
            medicationSchedules == null ? null
                : timingTypeResolver.resolve(doseRecord.getDoseSlot(), medicationSchedules),
            doseRecord.getDoseStatus());
    }

    // 카드는 하나다: 알림 중 → 가장 최근에 시작한 회차가 미복용이면 그것 → 다음 알림
    private TodayResponse.ActiveAlarm findActiveAlarm(List<DoseRecord> doseRecords, LocalDate today, OffsetDateTime now) {
        Map<DoseSlot, List<DoseRecord>> slots = groupBySlot(doseRecords.stream()
            .filter(TodayService::isAlarmTarget)
            .toList());

        Optional<DoseSlot> reminding = slots.keySet().stream()
            .filter(doseSlot -> slotState(doseSlot, slots.get(doseSlot)) == TodayResponse.SlotState.REMINDING)
            .reduce((earlier, later) -> later);
        if (reminding.isPresent()) {
            return toActiveAlarm(reminding.get(), TodayResponse.SlotState.REMINDING);
        }

        // 어제 회차의 미복용은 지난 미복용 카드에서 보여준다
        List<DoseSlot> todaySlots = slots.keySet().stream()
            .filter(doseSlot -> doseSlot.getSlotDate().equals(today))
            .toList();
        Optional<DoseSlot> lastStarted = todaySlots.stream()
            .filter(doseSlot -> !doseSlot.getScheduledAt().isAfter(now))
            .reduce((earlier, later) -> later);
        if (lastStarted.isPresent()
            && slotState(lastStarted.get(), slots.get(lastStarted.get())) == TodayResponse.SlotState.MISSED) {
            return toActiveAlarm(lastStarted.get(), TodayResponse.SlotState.MISSED);
        }

        return todaySlots.stream()
            .filter(doseSlot -> slotState(doseSlot, slots.get(doseSlot)) == TodayResponse.SlotState.UPCOMING)
            .findFirst()
            .map(doseSlot -> toActiveAlarm(doseSlot, TodayResponse.SlotState.UPCOMING))
            .orElse(null);
    }

    // 카드로 보여줄 것이 없는 회차(다 먹음, 알림이 끝남)는 null
    private TodayResponse.SlotState slotState(DoseSlot doseSlot, List<DoseRecord> doseRecords) {
        if (doseRecords.stream().allMatch(DoseRecord::isTaken)) {
            return null;
        }
        if (doseSlot.getNextAlarmAt() != null) {
            return doseSlot.getAlarmStep() == 0
                ? TodayResponse.SlotState.UPCOMING
                : TodayResponse.SlotState.REMINDING;
        }
        boolean hasMissed = doseRecords.stream()
            .anyMatch(doseRecord -> doseRecord.getDoseStatus() == DoseStatus.MISSED);
        return doseSlot.getMissedProcessedAt() != null && hasMissed ? TodayResponse.SlotState.MISSED : null;
    }

    // 마지막 알림 뒤의 next_alarm_at은 미복용 처리 시각이라 다음 알림으로 보내지 않는다 (SLT-02와 같다)
    private TodayResponse.ActiveAlarm toActiveAlarm(DoseSlot doseSlot, TodayResponse.SlotState slotState) {
        boolean hasNextReminder = doseSlot.hasNextReminder();
        return new TodayResponse.ActiveAlarm(
            slotState == TodayResponse.SlotState.UPCOMING ? null : findUnansweredAlarmId(doseSlot),
            doseSlot.getId(),
            doseSlot.getSlotType(),
            toKst(doseSlot.getScheduledAt()),
            doseSlot.getAlarmStep(),
            hasNextReminder ? toKst(doseSlot.getNextAlarmAt()) : null,
            slotState == TodayResponse.SlotState.REMINDING && hasNextReminder,
            slotState);
    }

    // 지금 단계의 복용 알림. 이미 미뤘으면 null이라 화면에 [미룰게요]가 다시 나오지 않는다 (ALM-02는 409)
    private Long findUnansweredAlarmId(DoseSlot doseSlot) {
        return alarmRepository.findAllByDoseSlotId(doseSlot.getId()).stream()
            .filter(alarm -> alarm.getAlarmType() == AlarmType.DOSE)
            .filter(alarm -> alarm.getAlarmStep().equals(doseSlot.getAlarmStep()))
            .filter(alarm -> !alarm.isResponded())
            .map(Alarm::getId)
            .findFirst()
            .orElse(null);
    }

    // 어제로 기간이 끝난(COMPLETED) 약도 넣는다. 전날 기록까지 고칠 수 있다 (정책정의서 3번)
    private List<TodayResponse.PastMissed> toPastMissed(List<DoseRecord> doseRecords, LocalDate today) {
        return doseRecords.stream()
            .filter(doseRecord -> doseRecord.getDoseSlot().getSlotDate().isBefore(today))
            .filter(TodayService::isPastCardTarget)
            .map(doseRecord -> new TodayResponse.PastMissed(
                doseRecord.getId(),
                doseRecord.getDoseSlot().getSlotDate(),
                doseRecord.getDoseSlot().getSlotType(),
                doseRecord.getMedication().getDisplayName(),
                doseRecord.getDoseStatus()))
            .toList();
    }

    private List<TodayResponse.AsNeededMedication> toAsNeeded(Long deviceUserId, List<Medication> medications,
                                                              LocalDate today) {
        List<Medication> asNeeded = medications.stream()
            .filter(medication -> medication.getDurationType() == DurationType.AS_NEEDED)
            .toList();
        if (asNeeded.isEmpty()) {
            return List.of();
        }
        Map<Long, Long> takenCounts = doseRecordRepository
            .findTakenMedicationIdsWithoutSlot(deviceUserId, startOf(today), startOf(today.plusDays(1)))
            .stream()
            .collect(Collectors.groupingBy(Function.identity(), Collectors.counting()));
        return asNeeded.stream()
            .map(medication -> new TodayResponse.AsNeededMedication(
                medication.getId(),
                medication.getDisplayName(),
                takenCounts.getOrDefault(medication.getId(), 0L).intValue()))
            .toList();
    }

    private List<TodayResponse.EndedMedication> toEndedToday(List<Medication> medications, LocalDate today) {
        return medications.stream()
            .filter(medication -> today.equals(medication.getEndDate()))
            .map(medication -> new TodayResponse.EndedMedication(medication.getId(), medication.getDisplayName()))
            .toList();
    }

    private static OffsetDateTime startOf(LocalDate date) {
        return date.atStartOfDay(ClockConfig.KST).toOffsetDateTime();
    }

    // 쿼리가 시각 순으로 돌려준 순서를 지킨다
    private static Map<DoseSlot, List<DoseRecord>> groupBySlot(List<DoseRecord> doseRecords) {
        return doseRecords.stream()
            .collect(Collectors.groupingBy(DoseRecord::getDoseSlot, LinkedHashMap::new, Collectors.toList()));
    }

    private static boolean isPastCardTarget(DoseRecord doseRecord) {
        return doseRecord.getDoseStatus() == DoseStatus.MISSED || doseRecord.getCheckedVia() == CheckedVia.PAST_CARD;
    }

    // 처방약·일반의약품이면 true, 영양제면 false
    private static boolean isAlarmTarget(DoseRecord doseRecord) {
        return AlarmReminderService.ALARM_TARGET_TYPES.contains(doseRecord.getMedication().getMedicationType());
    }

    private static OffsetDateTime toKst(OffsetDateTime time) {
        return time.atZoneSameInstant(ClockConfig.KST).toOffsetDateTime();
    }
}
