package com.yoyak.medication;

import com.yoyak.device.DeviceUser;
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
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import lombok.AccessLevel;
import lombok.Builder;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;
import org.hibernate.annotations.UpdateTimestamp;
import org.hibernate.type.SqlTypes;

@Entity
@Table(
    name = "medication",
    indexes = {
        @Index(name = "ix_medication_device_user_id", columnList = "device_user_id"),
        @Index(name = "ix_medication_prescription_id", columnList = "prescription_id"),
        @Index(name = "ix_medication_item_seq", columnList = "item_seq"),
        @Index(name = "ix_medication_supplement_report_no", columnList = "supplement_report_no"),
        @Index(name = "ix_medication_registered_by_id", columnList = "registered_by_id"),
        @Index(name = "ix_medication_restarted_from_id", columnList = "restarted_from_id"),
        @Index(name = "ix_medication_user_status", columnList = "device_user_id, medication_status")
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class Medication {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "prescription_id")
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Prescription prescription;

    @Enumerated(EnumType.STRING)
    @Column(name = "medication_type", nullable = false, length = 15)
    private MedicationType medicationType;

    @Column(name = "item_seq", length = 9)
    private String itemSeq;

    @Column(name = "supplement_report_no", length = 20)
    private String supplementReportNo;

    @Column(name = "display_name", nullable = false, length = 200)
    private String displayName;

    @Column(name = "recognized_name", length = 200)
    private String recognizedName;

    @Column(name = "is_name_corrected", nullable = false)
    private boolean isNameCorrected;

    @Column(name = "dose_amount", nullable = false, precision = 6, scale = 2)
    private BigDecimal doseAmount;

    @Column(name = "dose_unit", nullable = false, length = 20)
    private String doseUnit;

    @JdbcTypeCode(SqlTypes.SMALLINT)
    @Column(name = "daily_frequency")
    private Integer dailyFrequency;

    @JdbcTypeCode(SqlTypes.SMALLINT)
    @Column(name = "total_days")
    private Integer totalDays;

    @Enumerated(EnumType.STRING)
    @Column(name = "duration_type", nullable = false, length = 15)
    private DurationType durationType;

    @Enumerated(EnumType.STRING)
    @Column(name = "first_dose_slot", length = 10)
    private SlotType firstDoseSlot;

    @Column(name = "start_date", nullable = false)
    private LocalDate startDate;

    @Column(name = "end_date")
    private LocalDate endDate;

    @Enumerated(EnumType.STRING)
    @Column(name = "medication_status", nullable = false, length = 15)
    private MedicationStatus medicationStatus;

    @Column(name = "stopped_at")
    private OffsetDateTime stoppedAt;

    @Enumerated(EnumType.STRING)
    @Column(name = "registration_channel", nullable = false, length = 10)
    private RegistrationChannel registrationChannel;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "registered_by_id")
    @OnDelete(action = OnDeleteAction.SET_NULL)
    private DeviceUser registeredBy;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "restarted_from_id")
    @OnDelete(action = OnDeleteAction.SET_NULL)
    private Medication restartedFrom;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at", nullable = false)
    private OffsetDateTime updatedAt;

    @Builder
    private Medication(DeviceUser deviceUser, Prescription prescription, MedicationType medicationType,
                       String itemSeq, String displayName, String recognizedName, boolean isNameCorrected,
                       BigDecimal doseAmount, String doseUnit, Integer dailyFrequency, Integer totalDays,
                       DurationType durationType, SlotType firstDoseSlot, LocalDate startDate,
                       LocalDate endDate, RegistrationChannel registrationChannel, DeviceUser registeredBy) {
        this.deviceUser = deviceUser;
        this.prescription = prescription;
        this.medicationType = medicationType;
        this.itemSeq = itemSeq;
        this.displayName = displayName;
        this.recognizedName = recognizedName;
        this.isNameCorrected = isNameCorrected;
        this.doseAmount = doseAmount;
        this.doseUnit = doseUnit;
        this.dailyFrequency = dailyFrequency;
        this.totalDays = totalDays;
        this.durationType = durationType;
        this.firstDoseSlot = firstDoseSlot;
        this.startDate = startDate;
        this.endDate = endDate;
        this.registrationChannel = registrationChannel;
        this.registeredBy = registeredBy;
        this.medicationStatus = MedicationStatus.ACTIVE;
    }

    public void complete() {
        if(medicationStatus == MedicationStatus.ACTIVE) {
            medicationStatus = MedicationStatus.COMPLETED;
        }
    }
}
