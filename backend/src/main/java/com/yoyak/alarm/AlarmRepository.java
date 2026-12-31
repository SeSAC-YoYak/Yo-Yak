package com.yoyak.alarm;

import com.yoyak.config.ClockConfig;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import java.time.LocalDate;
import java.time.OffsetDateTime;

import java.util.List;


public interface AlarmRepository extends JpaRepository<Alarm, Long> {
    List<Alarm> findAllByDoseSlotId(Long doseSlotId);

    // ALM-01 돌려주는 알림 규칙 (12/9 결정)
    // - 회차마다 가장 최근 알림 1개. 그 알림에 이미 응답했으면 이전 단계도 돌려주지 않는다
    // - 처리가 끝난 회차(next_alarm_at 없음)는 같은 복약자의 더 새로운 알림이 없을 때만 남긴다
    // - 날짜가 지난 끝난 회차의 복용 알림은 뺀다. 체크할 수 없고(SLT-02) 지난 미복용 카드에서 고친다(DOS-01)
    // - 연결이 해제된 보호자 알림과 알림을 끈 복약자의 알림은 뺀다
    @Query("""
        select a from Alarm a
        join fetch a.doseSlot s
        join fetch s.deviceUser patient
        left join fetch a.sender
        left join a.guardianLink link
        where a.receiver.id = :receiverId
          and a.deliverAt <= :now
          and a.response is null
          and patient.alarmEnabled = true
          and not (s.nextAlarmAt is null
                   and s.slotDate < :today
                   and a.alarmType in (com.yoyak.alarm.AlarmType.DOSE, com.yoyak.alarm.AlarmType.NUDGE))
          and (a.guardianLink is null
               or link.linkStatus = com.yoyak.guardian.domain.GuardianLinkStatus.CONNECTED)
          and not exists (
              select newer.id from Alarm newer
              join newer.doseSlot newerSlot
              left join newer.guardianLink newerLink
              where newer.receiver.id = :receiverId
                and newer.deliverAt <= :now
                and (newer.guardianLink is null
                     or newerLink.linkStatus = com.yoyak.guardian.domain.GuardianLinkStatus.CONNECTED)
                and (newer.deliverAt > a.deliverAt
                     or (newer.deliverAt = a.deliverAt and newer.id > a.id))
                and (newerSlot.id = s.id
                     or (s.nextAlarmAt is null and newerSlot.deviceUser.id = patient.id))
          )
        order by a.deliverAt desc, a.id desc
        """)
    List<Alarm> findPendingAlarms(@Param("receiverId") Long receiverId, @Param("now") OffsetDateTime now,
                                  @Param("today") LocalDate today);

    default List<Alarm> findPendingAlarms(Long receiverId, OffsetDateTime now) {
        return findPendingAlarms(receiverId, now, now.atZoneSameInstant(ClockConfig.KST).toLocalDate());
    }
}
