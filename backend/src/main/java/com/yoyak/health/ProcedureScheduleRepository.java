package com.yoyak.health;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ProcedureScheduleRepository extends JpaRepository<ProcedureSchedule, Long> {

    List<ProcedureSchedule> findAllByDeviceUserIdOrderByScheduledDateAscIdAsc(Long deviceUserId);
}
