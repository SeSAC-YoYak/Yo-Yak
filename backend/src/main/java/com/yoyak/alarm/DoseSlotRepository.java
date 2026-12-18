package com.yoyak.alarm;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface DoseSlotRepository extends JpaRepository<DoseSlot, Long> {

    Optional<DoseSlot> findByDeviceUserIdAndScheduledAt(Long deviceUserId, OffsetDateTime scheduledAt);
    List<DoseSlot> findAllByDeviceUserIdAndSlotDate(Long deviceUserId, LocalDate slotDate);
}
