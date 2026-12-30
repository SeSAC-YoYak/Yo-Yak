package com.yoyak.alarm;

import com.yoyak.device.DeviceUser;
import com.yoyak.medication.SlotType;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.Objects;

import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;
import org.hibernate.type.SqlTypes;

@Entity
@Table(
    name = "dose_slot",
    uniqueConstraints = @UniqueConstraint(columnNames = {"device_user_id", "scheduled_at"}),
    indexes = {
        @Index(name = "ix_dose_slot_device_user_id", columnList = "device_user_id"),
        @Index(name = "ix_dose_slot_user_date", columnList = "device_user_id, slot_date")
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class DoseSlot {

    // 정책정의서 3번·9번: 첫 알림 + 0·15·30·60분(마지막) = 4단계. schema.sql CHECK (alarm_step BETWEEN 0 AND 4)
    // 단계 수가 바뀌면 이 값과 app.alarm.reminder-minutes, schema.sql CHECK를 같이 바꾼다
    public static final int LAST_ALARM_STEP = 4;

    private static final int LATE_CREATION_GRACE_MINUTES = 1;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @Column(name = "slot_date", nullable = false)
    private LocalDate slotDate;

    @Enumerated(EnumType.STRING)
    @Column(name = "slot_type", nullable = false, length = 10)
    private SlotType slotType;

    @Column(name = "scheduled_at", nullable = false)
    private OffsetDateTime scheduledAt;

    @JdbcTypeCode(SqlTypes.SMALLINT)
    @Column(name = "alarm_step", nullable = false)
    private Integer alarmStep;

    @Column(name = "next_alarm_at")
    private OffsetDateTime nextAlarmAt;

    @Column(name = "guardian_notified_at")
    private OffsetDateTime guardianNotifiedAt;

    @Column(name = "missed_processed_at")
    private OffsetDateTime missedProcessedAt;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    public static DoseSlot create(DeviceUser deviceUser, LocalDate slotDate,
                                  SlotType slotType, OffsetDateTime scheduledAt) {
        DoseSlot doseSlot = new DoseSlot();
        doseSlot.deviceUser = deviceUser;
        doseSlot.slotDate = slotDate;
        doseSlot.slotType = slotType;
        doseSlot.scheduledAt = scheduledAt;
        doseSlot.alarmStep = 0;
        doseSlot.nextAlarmAt = scheduledAt;
        return doseSlot;
    }

    public void advanceTo(int alarmStep, OffsetDateTime nextAlarmAt) {
        if (alarmStep <= this.alarmStep || alarmStep > LAST_ALARM_STEP) {
            throw new IllegalArgumentException("알림 단계는 지금 (" + this.alarmStep
                + ")보다 크고 4 이하여야 합니다: " + alarmStep);
        }

        this.alarmStep = alarmStep;
        this.nextAlarmAt = Objects.requireNonNull(nextAlarmAt);

    }

    public void stopAlarm() {
        this.nextAlarmAt = null;
    }

    // 서버가 늦게 켜져 회차가 이 시각이 지난 뒤에 만들어졌는지. 그 시각의 알림은 건너뛴다
    public boolean isCreatedAfter(OffsetDateTime time) {
        return createdAt.isAfter(time.plusMinutes(LATE_CREATION_GRACE_MINUTES));
    }

    public boolean hasNextReminder() {
        return nextAlarmAt != null && alarmStep < LAST_ALARM_STEP;
    }

    public boolean isFinishedWithoutMissed() {
        return nextAlarmAt == null && missedProcessedAt == null;
    }

    public boolean isGuardianNotified() {
        return guardianNotifiedAt != null;
    }

    public void markGuardianNotified(OffsetDateTime notifiedAt) {
        if(isGuardianNotified()) {
            throw new IllegalStateException("이미 보호자 알림을 보낸 회차입니다: " + id);
        }
        this.guardianNotifiedAt = Objects.requireNonNull(notifiedAt);
    }

    public void markMissedProcessed(OffsetDateTime processedAt) {
        if(alarmStep != LAST_ALARM_STEP) {
            throw new IllegalStateException("미복용 처리는 마지막 알림(4단계) 뒤에만 합니다: " + alarmStep);
        }
        this.missedProcessedAt = Objects.requireNonNull(processedAt);
        this.nextAlarmAt = null;
    }
}
