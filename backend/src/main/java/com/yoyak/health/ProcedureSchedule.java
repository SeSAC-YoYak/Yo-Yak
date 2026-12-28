package com.yoyak.health;

import com.yoyak.device.DeviceUser;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

// 앞으로 받을 시술·수술. 앱은 약을 멈출지 판단하지 않고 기록만 한다 (알림 자동 중지 없음)
@Entity
@Table(name = "procedure_schedule",
    indexes = @Index(name = "ix_procedure_schedule_device_user_id", columnList = "device_user_id"))
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class ProcedureSchedule {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @Column(name = "procedure_type", nullable = false, length = 100)
    private String procedureType;

    @Column(name = "scheduled_date", nullable = false)
    private LocalDate scheduledDate;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    public static ProcedureSchedule create(DeviceUser deviceUser, String procedureType, LocalDate scheduledDate) {
        ProcedureSchedule schedule = new ProcedureSchedule();
        schedule.deviceUser = deviceUser;
        schedule.procedureType = procedureType;
        schedule.scheduledDate = scheduledDate;
        return schedule;
    }
}
