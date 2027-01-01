package com.yoyak.record;

import com.yoyak.alarm.DoseSlot;
import com.yoyak.device.DeviceUser;
import com.yoyak.medication.Medication;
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
import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.Objects;

import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;
import org.hibernate.annotations.UpdateTimestamp;

@Entity
@Table(
    name = "dose_record",
    uniqueConstraints = @UniqueConstraint(columnNames = {"dose_slot_id", "medication_id"}),
    indexes = {
        @Index(name = "ix_dose_record_device_user_id", columnList = "device_user_id"),
        @Index(name = "ix_dose_record_medication_id", columnList = "medication_id"),
        @Index(name = "ix_dose_record_dose_slot_id", columnList = "dose_slot_id"),
        @Index(name = "ix_dose_record_user_taken", columnList = "device_user_id, taken_at"),
        @Index(name = "ix_dose_record_medication", columnList = "medication_id, dose_status")
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class DoseRecord {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "medication_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Medication medication;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "dose_slot_id")
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DoseSlot doseSlot;

    @Enumerated(EnumType.STRING)
    @Column(name = "dose_status", nullable = false, length = 10)
    private DoseStatus doseStatus;

    @Column(name = "meal_taken")
    private Boolean mealTaken;

    @Column(name = "dose_amount", nullable = false, precision = 6, scale = 2)
    private BigDecimal doseAmount;

    @Column(name = "dose_unit", nullable = false, length = 20)
    private String doseUnit;

    @Column(name = "taken_at")
    private OffsetDateTime takenAt;

    @Column(name = "checked_at")
    private OffsetDateTime checkedAt;

    @Enumerated(EnumType.STRING)
    @Column(name = "checked_via", length = 15)
    private CheckedVia checkedVia;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at", nullable = false)
    private OffsetDateTime updatedAt;

    public static DoseRecord scheduled(DoseSlot doseSlot, Medication medication) {
        DoseRecord doseRecord = new DoseRecord();
        doseRecord.deviceUser = medication.getDeviceUser();
        doseRecord.medication = medication;
        doseRecord.doseSlot = doseSlot;
        doseRecord.doseStatus = DoseStatus.SCHEDULED;
        doseRecord.doseAmount = medication.getDoseAmount();
        doseRecord.doseUnit = medication.getDoseUnit();
        return doseRecord;
    }

    // '필요할 때만' 약은 회차가 없고, 먹었을 때 바로 TAKEN으로 만든다 (DOS-02)
    public static DoseRecord asNeeded(Medication medication, BigDecimal doseAmount,
                                      OffsetDateTime takenAt, CheckedVia checkedVia, OffsetDateTime checkedAt) {
        DoseRecord doseRecord = new DoseRecord();
        doseRecord.deviceUser = medication.getDeviceUser();
        doseRecord.medication = medication;
        doseRecord.doseStatus = DoseStatus.TAKEN;
        doseRecord.doseAmount = Objects.requireNonNull(doseAmount);
        doseRecord.doseUnit = medication.getDoseUnit();
        doseRecord.takenAt = Objects.requireNonNull(takenAt);
        doseRecord.checkedVia = Objects.requireNonNull(checkedVia);
        doseRecord.checkedAt = Objects.requireNonNull(checkedAt);
        return doseRecord;
    }

    public void startReminding() {
        if (doseStatus == DoseStatus.SCHEDULED) {
            doseStatus = DoseStatus.REMINDING;
        }
    }

    public void markMissed() {
        if( doseStatus == DoseStatus.REMINDING) {
            doseStatus = DoseStatus.MISSED;
        }
    }

    public boolean isTaken() {
        return doseStatus == DoseStatus.TAKEN;
    }

    public void take(boolean mealTaken, CheckedVia checkedVia, OffsetDateTime takenAt) {
        if (isTaken()) {
            throw new IllegalStateException("이미 먹었다고 기록한 약입니다: " + id);
        }
        this.takenAt = Objects.requireNonNull(takenAt);
        this.checkedAt = takenAt;
        this.checkedVia = Objects.requireNonNull(checkedVia);
        this.mealTaken = mealTaken;
        this.doseStatus = DoseStatus.TAKEN;
    }

    public boolean isCorrectable() {
        return doseStatus == DoseStatus.MISSED || doseStatus == DoseStatus.TAKEN || doseStatus == DoseStatus.NOT_TAKEN;
    }

    public void correctToTaken(OffsetDateTime takenAt, CheckedVia checkedVia, OffsetDateTime correctedAt) {
        correct(DoseStatus.TAKEN, checkedVia, correctedAt);
        this.takenAt = Objects.requireNonNull(takenAt);
    }

    public void correctToNotTaken(CheckedVia checkedVia, OffsetDateTime correctedAt) {
        correct(DoseStatus.NOT_TAKEN, checkedVia, correctedAt);
        this.takenAt = null;
    }

    private void correct(DoseStatus result, CheckedVia checkedVia, OffsetDateTime correctedAt) {
        if (!isCorrectable() || doseStatus == result) {
            throw new IllegalStateException("정정할 수 없는 기록입니다: " + id + ", " + doseStatus + " → " + result);
        }
        this.doseStatus = result;
        this.mealTaken = null;
        this.checkedVia = Objects.requireNonNull(checkedVia);
        this.checkedAt = Objects.requireNonNull(correctedAt);
    }

}
