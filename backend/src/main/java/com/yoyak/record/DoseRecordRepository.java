package com.yoyak.record;

import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.MedicationType;
import java.util.Collection;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface DoseRecordRepository extends JpaRepository<DoseRecord, Long> {

    List<DoseRecord> findAllByDoseSlotId(Long doseSlotId);
    List<DoseRecord> findAllByMedicationId(Long medicationId);

    boolean existsByDoseSlotIdAndMedicationId(Long doseSlotId, Long medicationId);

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
}

