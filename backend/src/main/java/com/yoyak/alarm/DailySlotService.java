package com.yoyak.alarm;

import com.yoyak.medication.AlarmTime;
import com.yoyak.medication.DoseTimeCalculator;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationScheduleRepository;
import com.yoyak.medication.MedicationStatus;
import java.time.LocalDate;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// ALM-03 매일 회차 생성: 사용자 한 명의 그날 dose_slot·dose_record를 만든다
@Service
@RequiredArgsConstructor
public class DailySlotService {

    private final MedicationRepository medicationRepository;
    private final MedicationScheduleRepository medicationScheduleRepository;
    private final DoseTimeCalculator doseTimeCalculator;
    private final DoseSlotGenerator doseSlotGenerator;
    private final DoseSlotRepository doseSlotRepository;

    // ALM-03: end_date가 지난 약은 COMPLETED로 바꾼다
    @Transactional
    public int completeExpired(LocalDate date) {
        List<Medication> expired = medicationRepository.findAllByMedicationStatusAndEndDateBefore(
            MedicationStatus.ACTIVE, date);
        expired.forEach(Medication::complete);
        return expired.size();
    }

    @Transactional(readOnly = true)
    public List<Long> findTargetUserIds(LocalDate date) {
        return medicationRepository.findSlotTargetUserIds(date);
    }

    // 사용자 한 명 = 트랜잭션 하나. 반환값은 새로 만든 기록 수 (이미 있던 기록은 세지 않음)
    @Transactional
    public int createSlots(Long deviceUserId, LocalDate date) {
        int createdCount = 0;
        for (Medication medication : medicationRepository.findSlotTargets(deviceUserId, date)) {
            createdCount += doseSlotGenerator.createSlots(
                medication.getDeviceUser(), medication, date, alarmTimes(medication));
        }
        return createdCount;
    }

    @Transactional(readOnly = true)
    public List<Long> findSkippedCheckUserIds(LocalDate today) {
        return medicationRepository.findSkippedCheckUserIds(today);
    }

    // 마지막 회차가 있는 날의 다음 날부터 어제까지 채운다. 회차가 하나도 없으면 가장 먼저 등록한 약의 다음 날부터.
    // 이미 회차가 있는 날은 건드리지 않는다 (식사 시간을 바꿨으면 같은 약의 회차가 두 번 생길 수 있음)
    @Transactional
    public int createSkippedSlots(Long deviceUserId, LocalDate today) {
        LocalDate lastDate = doseSlotRepository.findLastSlotDateBefore(deviceUserId, today)
            .or(() -> medicationRepository.findFirstStartDate(deviceUserId))
            .orElse(today);
        int createdCount = 0;
        for (LocalDate date = lastDate.plusDays(1); date.isBefore(today); date = date.plusDays(1)) {
            createdCount += createSlots(deviceUserId, date);
        }
        return createdCount;
    }

    // 알림 시각 = 사용자 식사·취침 시간 ± offset (약 등록 때와 같은 계산)
    private List<AlarmTime> alarmTimes(Medication medication) {
        return medicationScheduleRepository.findAllByMedicationId(medication.getId()).stream()
            .map(schedule -> new AlarmTime(schedule.getSlotType(), doseTimeCalculator.alarmTime(
                medication.getDeviceUser(), schedule.getTimingType(), schedule.getSlotType(),
                schedule.getOffsetMinutes())))
            .toList();
    }
}
