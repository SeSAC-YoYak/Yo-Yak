package com.yoyak.record;

import com.yoyak.alarm.DoseSlot;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.Prescription;
import com.yoyak.medication.SlotType;
import jakarta.persistence.EntityManager;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Repository;

// 본인의 회차별 복용 기록을 읽기만 한다 (REC-01·02).
// 약·회차·기록은 약·알림 담당 엔티티(#40)로 읽고, 화면 계산에 필요한 값만 Row로 옮긴다.
// 회차가 없는 약 기록('필요할 때만' 약을 먹은 기록)은 예정이 아니라서 읽지 않는다.
// 영양제는 알림·회차 없이 '먹었음' 기록만 남으므로(정책정의서 4번) 영양제 목록과 먹은 기록을 따로 읽는다.
@Repository
@RequiredArgsConstructor
public class RecordReader {

    private static final ZoneId KST = ZoneId.of("Asia/Seoul");

    private final EntityManager entityManager;

    // from~to 날짜 회차의 기록 (약·영양제 모두)
    public List<SlotRecordRow> findSlotRecords(Long deviceUserId, LocalDate from, LocalDate to) {
        return entityManager.createQuery("""
                SELECT dr FROM DoseRecord dr
                JOIN FETCH dr.doseSlot ds
                JOIN FETCH dr.medication m
                LEFT JOIN FETCH m.prescription
                WHERE ds.deviceUser.id = :deviceUserId
                  AND ds.slotDate BETWEEN :from AND :to
                ORDER BY ds.scheduledAt, m.id
                """, DoseRecord.class)
            .setParameter("deviceUserId", deviceUserId)
            .setParameter("from", from)
            .setParameter("to", to)
            .getResultList()
            .stream()
            .map(RecordReader::toRow)
            .toList();
    }

    // 본인의 영양제 (그만 먹은 것 포함: 지난 날짜 계산에 필요)
    public List<SupplementRow> findSupplements(Long deviceUserId) {
        return entityManager.createQuery("""
                SELECT m FROM Medication m
                WHERE m.deviceUser.id = :deviceUserId
                  AND m.medicationType = :supplement
                ORDER BY m.id
                """, Medication.class)
            .setParameter("deviceUserId", deviceUserId)
            .setParameter("supplement", MedicationType.SUPPLEMENT)
            .getResultList()
            .stream()
            .map(RecordReader::toSupplementRow)
            .toList();
    }

    // from 이상 to 미만 시각에 먹은 영양제 기록
    public List<SupplementTakeRow> findSupplementTakes(Long deviceUserId, OffsetDateTime from, OffsetDateTime to) {
        return entityManager.createQuery("""
                SELECT dr FROM DoseRecord dr
                JOIN FETCH dr.medication m
                WHERE dr.deviceUser.id = :deviceUserId
                  AND m.medicationType = :supplement
                  AND dr.doseStatus = :taken
                  AND dr.takenAt >= :from AND dr.takenAt < :to
                ORDER BY dr.takenAt
                """, DoseRecord.class)
            .setParameter("deviceUserId", deviceUserId)
            .setParameter("supplement", MedicationType.SUPPLEMENT)
            .setParameter("taken", DoseStatus.TAKEN)
            .setParameter("from", from)
            .setParameter("to", to)
            .getResultList()
            .stream()
            .map(record -> new SupplementTakeRow(record.getMedication().getId(), record.getTakenAt()))
            .toList();
    }

    private static SupplementRow toSupplementRow(Medication medication) {
        LocalDate lastDate = medication.getEndDate();
        if (medication.getStoppedAt() != null) {
            // 그만둔 날부터는 먹을 예정이 아니다
            LocalDate stopped = medication.getStoppedAt().atZoneSameInstant(KST).toLocalDate().minusDays(1);
            lastDate = lastDate == null || stopped.isBefore(lastDate) ? stopped : lastDate;
        }
        Integer frequency = medication.getDailyFrequency();
        return new SupplementRow(
            medication.getId(),
            medication.getDisplayName(),
            frequency == null || frequency < 1 ? 1 : frequency,
            medication.getStartDate(),
            lastDate);
    }

    private static SlotRecordRow toRow(DoseRecord record) {
        DoseSlot slot = record.getDoseSlot();
        Medication medication = record.getMedication();
        Prescription prescription = medication.getPrescription();
        return new SlotRecordRow(
            slot.getId(),
            slot.getSlotDate(),
            slot.getSlotType(),
            slot.getScheduledAt(),
            slot.getAlarmStep(),
            medication.getId(),
            medication.getDisplayName(),
            medication.getMedicationType(),
            prescription == null ? null : prescription.getId(),
            prescription == null ? null : prescription.getPrescriptionName(),
            record.getDoseStatus(),
            record.getTakenAt(),
            record.getCheckedVia());
    }

    public record SlotRecordRow(
        Long slotId,
        LocalDate slotDate,
        SlotType slotType,
        OffsetDateTime scheduledAt,
        int alarmStep,
        Long medicationId,
        String displayName,
        MedicationType medicationType,
        Long prescriptionId,
        String prescriptionName,
        DoseStatus doseStatus,
        OffsetDateTime takenAt,
        CheckedVia checkedVia
    ) {

        boolean isSupplement() {
            return medicationType == MedicationType.SUPPLEMENT;
        }

        // 예정 시각(첫 알림 시각)이 지났으면 색·복용률에 넣는다 (12/9 결정)
        boolean isElapsed(OffsetDateTime now) {
            return !scheduledAt.isAfter(now);
        }
    }

    // lastDate가 null이면 계속 먹는 영양제
    public record SupplementRow(
        Long medicationId,
        String displayName,
        int dailyFrequency,
        LocalDate startDate,
        LocalDate lastDate
    ) {

        boolean isPlannedOn(LocalDate date) {
            return !date.isBefore(startDate) && (lastDate == null || !date.isAfter(lastDate));
        }
    }

    public record SupplementTakeRow(Long medicationId, OffsetDateTime takenAt) {
    }
}
