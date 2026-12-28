package com.yoyak.health;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface ProcedureHeldMedicationRepository extends JpaRepository<ProcedureHeldMedication, Long> {

    // 일정 여러 개의 멈춤 약을 약 이름과 함께 한 번에 읽는다
    @Query("""
        select h from ProcedureHeldMedication h
        join fetch h.medication
        where h.procedureSchedule.id in :scheduleIds
        order by h.id
        """)
    List<ProcedureHeldMedication> findAllWithMedication(@Param("scheduleIds") List<Long> scheduleIds);
}
