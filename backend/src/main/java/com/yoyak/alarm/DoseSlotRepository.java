package com.yoyak.alarm;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface DoseSlotRepository extends JpaRepository<DoseSlot, Long> {

    Optional<DoseSlot> findByDeviceUserIdAndScheduledAt(Long deviceUserId, OffsetDateTime scheduledAt);
    List<DoseSlot> findAllByDeviceUserIdAndSlotDate(Long deviceUserId, LocalDate slotDate);

    @Query("""
        select s.id from DoseSlot s
        where s.nextAlarmAt <= :now and s.alarmStep < :lastStep
        order by s.nextAlarmAt
           """)
    List<Long> findDueSlotIds(@Param("now") OffsetDateTime now, @Param("lastStep") int lastStep);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select s from DoseSlot s where s.id = :id")
    Optional<DoseSlot> findByIdForUpdate(@Param("id") Long id);

}
