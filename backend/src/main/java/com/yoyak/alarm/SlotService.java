package com.yoyak.alarm;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.medication.DoseTimeCalculator;
import com.yoyak.medication.MedicationSchedule;
import com.yoyak.medication.MedicationScheduleRepository;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.Prescription;
import com.yoyak.medication.TimingType;
import com.yoyak.record.CheckedVia;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import java.time.Clock;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Slf4j
@Service
@RequiredArgsConstructor
public class SlotService {

    private final DoseSlotRepository doseSlotRepository;
    private final DoseRecordRepository doseRecordRepository;
    private final MedicationScheduleRepository medicationScheduleRepository;
    private final DoseTimeCalculator doseTimeCalculator;
    private final AlarmRepository alarmRepository;
    private final Clock clock;

    // SLT-01
    @Transactional(readOnly = true)
    public SlotDetailResponse getSlot(Long deviceUserId, Long slotId) {
        DoseSlot doseSlot = doseSlotRepository.findById(slotId)
            .orElseThrow(() -> new BusinessException(ErrorCode.SLOT_NOT_FOUND));
        checkOwner(doseSlot, deviceUserId);

        // 중단(STOPPED)한 약은 재알림과 같이 목록에서 뺀다
        List<DoseRecord> doseRecords = doseRecordRepository.findChecklistRecords(
            slotId, AlarmReminderService.ALARM_TARGET_STATUSES);
        Map<Long, TimingType> timingTypes = findTimingTypes(doseSlot, doseRecords);

        return new SlotDetailResponse(
            doseSlot.getId(),
            doseSlot.getSlotType(),
            toKst(doseSlot.getScheduledAt()),
            doseSlot.getAlarmStep(),
            timingTypes.containsValue(TimingType.AFTER_MEAL),
            timingTypes.containsValue(TimingType.BEFORE_MEAL),
            toGroups(doseRecords, timingTypes));
    }

    // SLT-02. 회차를 잠가서 스케줄러의 재알림·미복용 처리와 겹치지 않게 한다
    @Transactional
    public SlotTakeResponse take(Long deviceUserId, Long slotId, SlotTakeRequest request) {
        DoseSlot doseSlot = doseSlotRepository.findByIdForUpdate(slotId)
            .orElseThrow(() -> new BusinessException(ErrorCode.SLOT_NOT_FOUND));
        checkOwner(doseSlot, deviceUserId);

        OffsetDateTime now = OffsetDateTime.now(clock);
        checkTakeable(doseSlot, now);

        List<DoseRecord> doseRecords = doseRecordRepository.findChecklistRecords(
            slotId, AlarmReminderService.ALARM_TARGET_STATUSES);
        List<DoseRecord> selected = selectRecords(doseRecords, request.doseRecordIds());
        Alarm alarm = request.alarmId() == null ? null : findSlotAlarm(doseSlot, request.alarmId());

        List<DoseRecord> targets = selected.stream()
            .filter(doseRecord -> !doseRecord.isTaken())
            .toList();
        List<Long> alreadyRecordedIds = selected.stream()
            .filter(DoseRecord::isTaken)
            .map(DoseRecord::getId)
            .toList();
        if (targets.isEmpty()) {
            throw new BusinessException(ErrorCode.ALREADY_RECORDED);
        }

        targets.forEach(doseRecord -> doseRecord.take(request.mealTaken(), CheckedVia.CHECKLIST, now));
        if (alarm != null) {
            alarm.take(now);
        }

        int remainingCount = countRemaining(doseRecords);
        if (remainingCount == 0) {
            finish(doseSlot, now);
        }

        boolean mealWarning = !request.mealTaken()
            && findTimingTypes(doseSlot, targets).containsValue(TimingType.AFTER_MEAL);
        log.info("복용 체크 완료: doseSlotId={}, takenCount={}, remainingCount={}",
            slotId, targets.size(), remainingCount);

        return new SlotTakeResponse(
            targets.size(),
            remainingCount,
            doseSlot.hasNextReminder() ? toKst(doseSlot.getNextAlarmAt()) : null,
            mealWarning,
            alreadyRecordedIds);
    }

    // 오늘 회차만 체크한다. 자정을 넘겨 아직 알림 중인 회차(예: 23:30)는 어제 날짜여도 받는다.
    // 끝난 지난 회차는 지난 미복용 정정(DOS-01)에서 고친다
    private void checkTakeable(DoseSlot doseSlot, OffsetDateTime now) {
        boolean isPast = doseSlot.getSlotDate().isBefore(toKst(now).toLocalDate());
        if (isPast && doseSlot.getNextAlarmAt() == null) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
    }

    // 다른 회차의 기록이나 중단한 약이 섞여 있으면 아무것도 기록하지 않는다
    private List<DoseRecord> selectRecords(List<DoseRecord> doseRecords, List<Long> doseRecordIds) {
        Set<Long> ids = new HashSet<>(doseRecordIds);
        List<DoseRecord> selected = doseRecords.stream()
            .filter(doseRecord -> ids.contains(doseRecord.getId()))
            .toList();
        if (selected.size() != ids.size()) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        return selected;
    }

    // 이 회차에서 복약자가 받은 알림만 응답할 수 있다 (보호자 알림 제외)
    private Alarm findSlotAlarm(DoseSlot doseSlot, Long alarmId) {
        return alarmRepository.findById(alarmId)
            .filter(alarm -> alarm.getDoseSlot().getId().equals(doseSlot.getId()))
            .filter(alarm -> !alarm.isForGuardian())
            .orElseThrow(() -> new BusinessException(ErrorCode.INVALID_INPUT));
    }

    // 영양제는 알림 대상이 아니라서 남은 개수에 넣지 않는다
    private int countRemaining(List<DoseRecord> doseRecords) {
        return (int) doseRecords.stream()
            .filter(doseRecord -> AlarmReminderService.ALARM_TARGET_TYPES.contains(
                doseRecord.getMedication().getMedicationType()))
            .filter(doseRecord -> !doseRecord.isTaken())
            .count();
    }

    // 오늘 화면에서 체크하면 alarmId가 없다. 응답을 남기지 않으면 다 먹은 뒤에도 알림이 다시 뜬다
    private void finish(DoseSlot doseSlot, OffsetDateTime now) {
        doseSlot.stopAlarm();
        alarmRepository.findAllByDoseSlotId(doseSlot.getId()).stream()
            .filter(alarm -> !alarm.isForGuardian())
            .forEach(alarm -> alarm.take(now));
    }

    // 화면 순서: 처방약(처방마다) → 일반의약품 → 영양제
    private List<SlotDetailResponse.Group> toGroups(List<DoseRecord> doseRecords,
                                                    Map<Long, TimingType> timingTypes) {
        List<SlotDetailResponse.Group> groups = new ArrayList<>();

        Map<Prescription, List<DoseRecord>> byPrescription = new LinkedHashMap<>();
        recordsOf(doseRecords, MedicationType.PRESCRIPTION).forEach(doseRecord -> byPrescription
            .computeIfAbsent(doseRecord.getMedication().getPrescription(), key -> new ArrayList<>())
            .add(doseRecord));
        byPrescription.forEach((prescription, records) -> groups.add(new SlotDetailResponse.Group(
            MedicationType.PRESCRIPTION,
            prescription == null ? null : prescription.getId(),
            prescription == null ? null : prescription.getPrescriptionName(),
            toItems(records, timingTypes))));

        for (MedicationType type : List.of(MedicationType.OTC, MedicationType.SUPPLEMENT)) {
            List<DoseRecord> records = recordsOf(doseRecords, type);
            if (!records.isEmpty()) {
                groups.add(new SlotDetailResponse.Group(type, null, null, toItems(records, timingTypes)));
            }
        }
        return groups;
    }

    private List<DoseRecord> recordsOf(List<DoseRecord> doseRecords, MedicationType type) {
        return doseRecords.stream()
            .filter(doseRecord -> doseRecord.getMedication().getMedicationType() == type)
            .toList();
    }

    private List<SlotDetailResponse.Item> toItems(List<DoseRecord> doseRecords, Map<Long, TimingType> timingTypes) {
        return doseRecords.stream()
            .map(doseRecord -> new SlotDetailResponse.Item(
                doseRecord.getId(),
                doseRecord.getMedication().getDisplayName(),
                doseRecord.getDoseAmount(),
                doseRecord.getDoseUnit(),
                timingTypes.get(doseRecord.getMedication().getId()),
                doseRecord.getDoseStatus()))
            .toList();
    }

    // 약 ID → 이 회차에서의 복용 시점 (식후·식전·취침 전)
    private Map<Long, TimingType> findTimingTypes(DoseSlot doseSlot, List<DoseRecord> doseRecords) {
        List<Long> medicationIds = doseRecords.stream()
            .map(doseRecord -> doseRecord.getMedication().getId())
            .toList();
        Map<Long, List<MedicationSchedule>> schedules = medicationScheduleRepository
            .findAllByMedicationIdIn(medicationIds)
            .stream()
            .collect(Collectors.groupingBy(schedule -> schedule.getMedication().getId()));

        Map<Long, TimingType> timingTypes = new LinkedHashMap<>();
        schedules.forEach((medicationId, medicationSchedules) ->
            timingTypes.put(medicationId, timingTypeAt(doseSlot, medicationSchedules)));
        return timingTypes;
    }

    // 시각이 같으면 시간대가 달라도 한 회차로 합쳐진다 (예: 저녁 식후 30분 = 취침 전).
    // 그래서 시각이 같은 일정을 먼저 찾고, 식사 시간을 바꿔 시각이 달라졌으면 시간대로 찾는다
    private TimingType timingTypeAt(DoseSlot doseSlot, List<MedicationSchedule> schedules) {
        LocalTime slotTime = toKst(doseSlot.getScheduledAt()).toLocalTime();
        return schedules.stream()
            .filter(schedule -> alarmTime(doseSlot, schedule).equals(slotTime))
            .findFirst()
            .or(() -> schedules.stream()
                .filter(schedule -> schedule.getSlotType() == doseSlot.getSlotType())
                .findFirst())
            .orElseGet(schedules::getFirst)
            .getTimingType();
    }

    private LocalTime alarmTime(DoseSlot doseSlot, MedicationSchedule schedule) {
        return doseTimeCalculator.alarmTime(doseSlot.getDeviceUser(), schedule.getTimingType(),
            schedule.getSlotType(), schedule.getOffsetMinutes());
    }

    private void checkOwner(DoseSlot doseSlot, Long deviceUserId) {
        if (!doseSlot.getDeviceUser().getId().equals(deviceUserId)) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
    }

    private static OffsetDateTime toKst(OffsetDateTime time) {
        return time.atZoneSameInstant(ClockConfig.KST).toOffsetDateTime();
    }
}
