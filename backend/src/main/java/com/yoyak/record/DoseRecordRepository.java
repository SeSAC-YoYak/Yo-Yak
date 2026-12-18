package com.yoyak.record;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface DoseRecordRepository extends JpaRepository<DoseRecord, Long> {

    List<DoseRecord> findAllByDoseSlotId(Long doseSlotId);
    List<DoseRecord> findAllByMedicationId(Long medicationId);
}
