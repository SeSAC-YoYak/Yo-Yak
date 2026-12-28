package com.yoyak.medication;

import java.util.Collection;
import java.util.List;

import org.hibernate.dialect.lock.internal.CockroachLockingSupport;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MedicationScheduleRepository extends JpaRepository<MedicationSchedule, Long> {

    List<MedicationSchedule> findAllByMedicationId(Long medicationId);
    List<MedicationSchedule> findAllByMedicationIdIn(Collection<Long> medicationIds);
}
