package com.yoyak.alarm;

import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceUser;
import com.yoyak.medication.AlarmTime;
import com.yoyak.medication.Medication;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

@Component
@RequiredArgsConstructor
public class DoseSlotGenerator {

    private final DoseSlotRepository doseSlotRepository;
    private final DoseRecordRepository doseRecordRepository;

    public int createSlots(DeviceUser deviceUser,
                           Medication medication,
                           LocalDate slotDate,
                           List<AlarmTime> alarmTimes) {

        int createdCount = 0;

        for (AlarmTime alarmTime : alarmTimes) {
            OffsetDateTime scheduledAt = slotDate.atTime(alarmTime.alarmTime())
                .atZone(ClockConfig.KST)
                .toOffsetDateTime();

            DoseSlot doseSlot = doseSlotRepository
                .findByDeviceUserIdAndScheduledAt(deviceUser.getId(), scheduledAt)
                .orElseGet(() ->
                    doseSlotRepository
                        .save(DoseSlot.create(deviceUser, slotDate, alarmTime.slotType(), scheduledAt)));
            if (doseRecordRepository.existsByDoseSlotIdAndMedicationId(doseSlot.getId(), medication.getId())) {
                continue;
            }
            doseRecordRepository.save(DoseRecord.scheduled(doseSlot, medication));
            createdCount++;
        }

        return createdCount;

    }

}
