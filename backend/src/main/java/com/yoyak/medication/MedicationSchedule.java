package com.yoyak.medication;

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
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;
import org.hibernate.type.SqlTypes;

@Entity
@Table(
    name = "medication_schedule",
    uniqueConstraints = @UniqueConstraint(columnNames = {"medication_id", "slot_type"}),
    indexes = @Index(name = "ix_medication_schedule_medication_id", columnList = "medication_id")
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class MedicationSchedule {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "medication_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Medication medication;

    @Enumerated(EnumType.STRING)
    @Column(name = "timing_type", nullable = false, length = 15)
    private TimingType timingType;

    @Enumerated(EnumType.STRING)
    @Column(name = "slot_type", nullable = false, length = 10)
    private SlotType slotType;

    @JdbcTypeCode(SqlTypes.SMALLINT)
    @Column(name = "offset_minutes", nullable = false)
    private Integer offsetMinutes;

    public static MedicationSchedule create(Medication medication, TimingType timingType,
                                            SlotType slotType, int offsetMinutes) {
        MedicationSchedule schedule = new MedicationSchedule();
        schedule.medication = medication;
        schedule.timingType = timingType;
        schedule.slotType = slotType;
        schedule.offsetMinutes = offsetMinutes;
        return schedule;
    }
}
