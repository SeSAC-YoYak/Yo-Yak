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
    private static final int LAST_STEP = 4;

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
        if (alarmStep < FIRST_STEP || alarmStep > LAST_STEP) {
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
}
