package com.yoyak.guardian.repository;

import com.yoyak.alarm.DoseSlot;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.Prescription;
import com.yoyak.medication.SlotType;
import com.yoyak.record.CheckedVia;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseStatus;
import jakarta.persistence.EntityManager;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

// 복약자의 약·복용 기록을 읽기만 한다 (GDN-06·08).
// 약·회차·기록은 약·알림 담당(정종일) 엔티티(#40)로 읽고, 화면 계산에 필요한 값만 Row로 옮긴다.
@Repository
@RequiredArgsConstructor
public class GuardianRecordReader {

    private final EntityManager entityManager;
    private final JdbcClient jdbcClient;

    // 회차별 약 복용 기록 (영양제 기록은 빼서, 영양제만 있는 회차는 나오지 않는다)
    public List<SlotRecordRow> findSlotRecords(Long patientId, LocalDate from, LocalDate to) {
        return entityManager.createQuery("""
                SELECT dr FROM DoseRecord dr
                JOIN FETCH dr.doseSlot ds
                JOIN FETCH dr.medication m
                LEFT JOIN FETCH m.prescription
                WHERE ds.deviceUser.id = :patientId
                  AND ds.slotDate BETWEEN :from AND :to
                  AND m.medicationType <> :supplement
                ORDER BY ds.scheduledAt, m.id
                """, DoseRecord.class)
            .setParameter("patientId", patientId)
            .setParameter("from", from)
            .setParameter("to", to)
            .setParameter("supplement", MedicationType.SUPPLEMENT)
            .getResultList()
            .stream()
            .map(GuardianRecordReader::toSlotRecordRow)
            .toList();
    }

    // 복용 중(ACTIVE)인 약 목록 (영양제 포함)
    public List<MedicationRow> findActiveMedications(Long patientId) {
        return entityManager.createQuery("""
                SELECT m FROM Medication m
                LEFT JOIN FETCH m.prescription
                WHERE m.deviceUser.id = :patientId AND m.medicationStatus = :active
                ORDER BY m.id
                """, Medication.class)
            .setParameter("patientId", patientId)
            .setParameter("active", MedicationStatus.ACTIVE)
            .getResultList()
            .stream()
            .map(medication -> new MedicationRow(
                medication.getId(),
                medication.getDisplayName(),
                medication.getMedicationType(),
                prescriptionName(medication),
                medication.getDoseAmount(),
                medication.getDoseUnit(),
                medication.getDailyFrequency(),
                medication.getDurationType(),
                medication.getRegisteredBy() == null ? null : medication.getRegisteredBy().getId()))
            .toList();
    }

    // 그 회차에 보호자가 마지막으로 '알림 한 번 더'를 보낸 시각
    // 알림 한 번 더(NUDGE)는 보낸 즉시 전달 대상이라 deliver_at이 보낸 시각이다 (GDN-07)
    public Optional<OffsetDateTime> findLastNudgedAt(Long slotId) {
        return jdbcClient.sql("""
                SELECT max(deliver_at) FROM alarm
                WHERE dose_slot_id = :slotId AND alarm_type = 'NUDGE'
                """)
            .param("slotId", slotId)
            .query((rs, rowNum) -> rs.getObject(1, OffsetDateTime.class))
            .optional();
    }

    private static SlotRecordRow toSlotRecordRow(DoseRecord record) {
        DoseSlot slot = record.getDoseSlot();
        Medication medication = record.getMedication();
        return new SlotRecordRow(
            slot.getId(),
            slot.getSlotDate(),
            slot.getSlotType(),
            slot.getScheduledAt(),
            slot.getAlarmStep(),
            slot.getMissedProcessedAt(),
            medication.getId(),
            medication.getDisplayName(),
            prescriptionName(medication),
            record.getDoseStatus(),
            record.getTakenAt(),
            record.getCheckedVia());
    }

    private static String prescriptionName(Medication medication) {
        Prescription prescription = medication.getPrescription();
        return prescription == null ? null : prescription.getPrescriptionName();
    }

    public record SlotRecordRow(
        Long slotId,
        LocalDate slotDate,
        SlotType slotType,
        OffsetDateTime scheduledAt,
        int alarmStep,
        OffsetDateTime missedProcessedAt,
        Long medicationId,
        String displayName,
        String prescriptionName,
        DoseStatus doseStatus,
        OffsetDateTime takenAt,
        CheckedVia checkedVia
    ) {
    }

    public record MedicationRow(
        Long medicationId,
        String displayName,
        MedicationType medicationType,
        String prescriptionName,
        BigDecimal doseAmount,
        String doseUnit,
        Integer dailyFrequency,
        DurationType durationType,
        Long registeredById
    ) {
    }
}
