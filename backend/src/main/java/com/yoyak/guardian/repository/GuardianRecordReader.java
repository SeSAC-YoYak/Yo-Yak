package com.yoyak.guardian.repository;

import java.math.BigDecimal;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

// 복약자의 약·복용 기록을 읽기만 한다 (GDN-06·08).
// medication·dose_slot·dose_record·alarm은 약·알림 담당(정종일) 엔티티가 아직 없어 SQL로 읽는다.
// 엔티티가 생기면 그쪽 Repository로 바꾼다. 같은 이름의 엔티티를 여기서 만들면 충돌하므로 만들지 않는다.
@Repository
@RequiredArgsConstructor
public class GuardianRecordReader {

    private final JdbcClient jdbcClient;

    // 회차별 약 복용 기록 (영양제 기록은 빼서, 영양제만 있는 회차는 나오지 않는다)
    public List<SlotRecordRow> findSlotRecords(Long patientId, LocalDate from, LocalDate to) {
        return jdbcClient.sql("""
                SELECT ds.id AS slot_id, ds.slot_date, ds.slot_type, ds.scheduled_at, ds.alarm_step,
                       ds.missed_processed_at, m.id AS medication_id, m.display_name, p.prescription_name,
                       dr.dose_status, dr.taken_at, dr.checked_via
                FROM dose_slot ds
                JOIN dose_record dr ON dr.dose_slot_id = ds.id
                JOIN medication m ON m.id = dr.medication_id
                LEFT JOIN prescription p ON p.id = m.prescription_id
                WHERE ds.device_user_id = :patientId
                  AND ds.slot_date BETWEEN :from AND :to
                  AND m.medication_type <> 'SUPPLEMENT'
                ORDER BY ds.scheduled_at, m.id
                """)
            .param("patientId", patientId)
            .param("from", from)
            .param("to", to)
            .query(GuardianRecordReader::toSlotRecordRow)
            .list();
    }

    // 복용 중(ACTIVE)인 약 목록 (영양제 포함)
    public List<MedicationRow> findActiveMedications(Long patientId) {
        return jdbcClient.sql("""
                SELECT m.id, m.display_name, m.medication_type, p.prescription_name, m.dose_amount, m.dose_unit,
                       m.daily_frequency, m.duration_type, m.registered_by_id
                FROM medication m
                LEFT JOIN prescription p ON p.id = m.prescription_id
                WHERE m.device_user_id = :patientId AND m.medication_status = 'ACTIVE'
                ORDER BY m.id
                """)
            .param("patientId", patientId)
            .query((rs, rowNum) -> new MedicationRow(
                rs.getLong("id"),
                rs.getString("display_name"),
                rs.getString("medication_type"),
                rs.getString("prescription_name"),
                rs.getBigDecimal("dose_amount"),
                rs.getString("dose_unit"),
                (Integer) rs.getObject("daily_frequency", Integer.class),
                rs.getString("duration_type"),
                (Long) rs.getObject("registered_by_id", Long.class)))
            .list();
    }

    // 그 회차에 보호자가 마지막으로 '알림 한 번 더'를 보낸 시각
    public Optional<OffsetDateTime> findLastNudgedAt(Long slotId) {
        return jdbcClient.sql("""
                SELECT max(created_at) FROM alarm
                WHERE dose_slot_id = :slotId AND alarm_type = 'NUDGE'
                """)
            .param("slotId", slotId)
            .query((rs, rowNum) -> rs.getObject(1, OffsetDateTime.class))
            .optional();
    }

    private static SlotRecordRow toSlotRecordRow(ResultSet rs, int rowNum) throws SQLException {
        return new SlotRecordRow(
            rs.getLong("slot_id"),
            rs.getObject("slot_date", LocalDate.class),
            rs.getString("slot_type"),
            rs.getObject("scheduled_at", OffsetDateTime.class),
            rs.getInt("alarm_step"),
            rs.getObject("missed_processed_at", OffsetDateTime.class),
            rs.getLong("medication_id"),
            rs.getString("display_name"),
            rs.getString("prescription_name"),
            rs.getString("dose_status"),
            rs.getObject("taken_at", OffsetDateTime.class),
            rs.getString("checked_via"));
    }

    public record SlotRecordRow(
        Long slotId,
        LocalDate slotDate,
        String slotType,
        OffsetDateTime scheduledAt,
        int alarmStep,
        OffsetDateTime missedProcessedAt,
        Long medicationId,
        String displayName,
        String prescriptionName,
        String doseStatus,
        OffsetDateTime takenAt,
        String checkedVia
    ) {
    }

    public record MedicationRow(
        Long medicationId,
        String displayName,
        String medicationType,
        String prescriptionName,
        BigDecimal doseAmount,
        String doseUnit,
        Integer dailyFrequency,
        String durationType,
        Long registeredById
    ) {
    }
}
