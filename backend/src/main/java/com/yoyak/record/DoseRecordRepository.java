package com.yoyak.record;

import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.MedicationType;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.Collection;
import java.util.List;
import java.util.Optional;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface DoseRecordRepository extends JpaRepository<DoseRecord, Long> {

    List<DoseRecord> findAllByDoseSlotId(Long doseSlotId);
    List<DoseRecord> findAllByMedicationId(Long medicationId);

    boolean existsByDoseSlotIdAndMedicationId(Long doseSlotId, Long medicationId);

    // DOS-01 기록을 읽기 전에 주인과 회차만 확인한다. 회차를 잠근 뒤에 기록을 읽어야 최신 상태가 보인다
    @Query("""
        select r.deviceUser.id as deviceUserId, s.id as doseSlotId
        from DoseRecord r
        left join r.doseSlot s
        where r.id = :id
        """)
    Optional<DoseRecordKey> findKeyById(@Param("id") Long id);

    interface DoseRecordKey {
        Long getDeviceUserId();

        // 회차 없는 기록('필요할 때만' 약)은 null
        Long getDoseSlotId();
    }


    // 회차의 알림 대상 기록. 약을 같이 읽어 와서(join fetch) 약마다 따로 조회하지 않는다
    @Query("""
        select r from DoseRecord r
        join fetch r.medication m
        where r.doseSlot.id = :doseSlotId
          and m.medicationType in :types
          and m.medicationStatus in :statuses
        """)
    List<DoseRecord> findAlarmTargets(@Param("doseSlotId") Long doseSlotId,
                                      @Param("types") Collection<MedicationType> types,
                                      @Param("statuses") Collection<MedicationStatus> statuses);

    // SLT-01 체크리스트에 보여줄 기록. 약과 처방 이름을 같이 읽어 온다 (처방이 없는 약도 있어 left join)
    @Query("""
        select r from DoseRecord r
        join fetch r.medication m
        left join fetch m.prescription
        where r.doseSlot.id = :doseSlotId
          and m.medicationStatus in :statuses
        order by m.id
        """)
    List<DoseRecord> findChecklistRecords(@Param("doseSlotId") Long doseSlotId,
                                          @Param("statuses") Collection<MedicationStatus> statuses);

    // TDY-01 오늘 화면. 기간 안 회차의 기록을 회차·약·처방 이름까지 한 번에 읽는다
    @Query("""
        select r from DoseRecord r
        join fetch r.doseSlot s
        join fetch r.medication m
        left join fetch m.prescription
        where s.deviceUser.id = :deviceUserId
          and s.slotDate between :from and :to
          and m.medicationStatus in :statuses
        order by s.scheduledAt, m.id
        """)
    List<DoseRecord> findSlotRecords(@Param("deviceUserId") Long deviceUserId,
                                     @Param("from") LocalDate from,
                                     @Param("to") LocalDate to,
                                     @Param("statuses") Collection<MedicationStatus> statuses);

    // TDY-01 '필요할 때만' 약을 오늘 몇 번 먹었는지 세는 데 쓴다. 먹을 때마다 약 ID가 하나씩 나온다 (회차 없는 기록)
    @Query("""
        select r.medication.id from DoseRecord r
        where r.deviceUser.id = :deviceUserId
          and r.doseSlot is null
          and r.doseStatus = com.yoyak.record.DoseStatus.TAKEN
          and r.takenAt >= :from
          and r.takenAt < :to
        """)
    List<Long> findTakenMedicationIdsWithoutSlot(@Param("deviceUserId") Long deviceUserId,
                                                 @Param("from") OffsetDateTime from,
                                                 @Param("to") OffsetDateTime to);
}
