package com.yoyak.alarm;

import com.yoyak.device.DeviceUser;
import com.yoyak.guardian.domain.GuardianLink;
import jakarta.persistence.*;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;
import org.hibernate.type.SqlTypes;

import java.time.OffsetDateTime;
import java.util.Objects;

@Entity
@Table(
    name = "alarm",
    indexes = {
        @Index(name = "ix_alarm_receiver_id", columnList = "receiver_id"),
        @Index(name = "ix_alarm_sender_id", columnList = "sender_id"),
        @Index(name = "ix_alarm_dose_slot_id", columnList = "dose_slot_id"),
        @Index(name = "ix_alarm_guardian_link_id", columnList = "guardian_link_id"),
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class Alarm {

    private static final int FIRST_STEP = 1;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "receiver_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser receiver;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "sender_id")
    @OnDelete(action = OnDeleteAction.SET_NULL)
    private DeviceUser sender;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name="dose_slot_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DoseSlot doseSlot;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "guardian_link_id")
    @OnDelete(action = OnDeleteAction.CASCADE)
    private GuardianLink guardianLink;

    @Enumerated(EnumType.STRING)
    @Column(name = "alarm_type", nullable = false, length = 20)
    private AlarmType alarmType;

    @JdbcTypeCode(SqlTypes.SMALLINT)
    @Column(name = "alarm_step")
    private Integer alarmStep;

    @Column(name = "delivered_at")
    private OffsetDateTime deliveredAt;

    @Column(name = "deliver_at", nullable = false)
    private OffsetDateTime deliverAt;

    @Enumerated(EnumType.STRING)
    @Column(name = "response", length = 10)
    private AlarmResponse response;

    @Column(name = "responded_at")
    private OffsetDateTime respondedAt;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    public static Alarm dose(DoseSlot doseSlot, int alarmStep, OffsetDateTime deliverAt) {
        if (alarmStep < FIRST_STEP || alarmStep > DoseSlot.LAST_ALARM_STEP) {
            throw new IllegalArgumentException("복용 알림 단계는 1~4입니다: " + alarmStep);
        }
        Alarm alarm = new Alarm();
        alarm.receiver = doseSlot.getDeviceUser();
        alarm.doseSlot = doseSlot;
        alarm.alarmType = AlarmType.DOSE;
        alarm.alarmStep = alarmStep;
        alarm.deliverAt = deliverAt;
        return alarm;
    }

    // 정책정의서 3번: 첫 알림 후 30분까지 체크하지 않은 약이 있으면 보호자에게 알린다
    public static Alarm guardianUnchecked(DoseSlot doseSlot, DeviceUser guardian,
                                          GuardianLink guardianLink, OffsetDateTime deliverAt) {
        return guardian(AlarmType.GUARDIAN_UNCHECKED, doseSlot, guardian, guardianLink, deliverAt);
    }

    // 정책정의서 3번: 마지막 알림 후 15분까지 체크가 없어 미복용 처리하면 보호자에게 알린다
    public static Alarm guardianMissed(DoseSlot doseSlot, DeviceUser guardian,
                                       GuardianLink guardianLink, OffsetDateTime deliverAt) {
        return guardian(AlarmType.GUARDIAN_MISSED, doseSlot, guardian, guardianLink, deliverAt);
    }

    // GDN-07 알림 한 번 더: 받는 사람은 복약자(회차 주인), 보낸 사람은 보호자. alarm CHECK: NUDGE면 sender 필수
    public static Alarm nudge(DoseSlot doseSlot, DeviceUser guardian,
                              GuardianLink guardianLink, OffsetDateTime deliverAt) {
        if (!guardianLink.isConnected()) {
            throw new IllegalArgumentException("연결이 해제된 보호자는 알림을 보낼 수 없습니다: " + guardianLink.getId());
        }
        Alarm alarm = new Alarm();
        alarm.receiver = doseSlot.getDeviceUser();
        alarm.sender = Objects.requireNonNull(guardian);
        alarm.doseSlot = doseSlot;
        alarm.guardianLink = guardianLink;
        alarm.alarmType = AlarmType.NUDGE;
        alarm.deliverAt = deliverAt;
        return alarm;
    }

    // 받는 사람은 보호자. alarm CHECK: DOSE가 아니면 guardian_link_id 필수, NUDGE가 아니면 sender 없음
    private static Alarm guardian(AlarmType alarmType, DoseSlot doseSlot, DeviceUser guardian,
                                  GuardianLink guardianLink, OffsetDateTime deliverAt) {
        if (!guardianLink.isConnected()) {
            throw new IllegalArgumentException("연결이 해제된 보호자에게는 알림을 만들지 않습니다: " + guardianLink.getId());
        }
        Alarm alarm = new Alarm();
        alarm.receiver = guardian;
        alarm.doseSlot = doseSlot;
        alarm.guardianLink = guardianLink;
        alarm.alarmType = alarmType;
        alarm.deliverAt = deliverAt;
        return alarm;
    }

    public void markDelivered(OffsetDateTime displayedAt) {
        if(deliveredAt == null) {
            this.deliveredAt = Objects.requireNonNull(displayedAt);
        }
    }

    public boolean isForGuardian() {
        return alarmType == AlarmType.GUARDIAN_UNCHECKED || alarmType == AlarmType.GUARDIAN_MISSED;
    }

    public boolean isResponded() {
        return response != null;
    }

    public boolean canSnooze() {
        return alarmType == AlarmType.DOSE && alarmStep < DoseSlot.LAST_ALARM_STEP;
    }

    public void snooze(OffsetDateTime snoozedAt) {
        if(!canSnooze()) {
            throw new IllegalStateException("미룰 수 없는 알림입니다." + id);
        }
        if(isResponded()) {
            throw new IllegalStateException("이미 응답한 알림입니다." + id);
        }
        this.response = AlarmResponse.SNOOZE;
        this.respondedAt = Objects.requireNonNull(snoozedAt);
    }

    public void take(OffsetDateTime takenAt) {
        if (isForGuardian()) {
            throw new IllegalStateException("보호자 알림에는 복용 응답을 남길 수 없습니다: " + id);
        }
        if (isResponded()) {
            return;
        }
        this.response = AlarmResponse.TAKE;
        this.respondedAt = Objects.requireNonNull(takenAt);
    }

}
