package com.yoyak.health;

import com.yoyak.medication.Medication;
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
import jakarta.persistence.UniqueConstraint;
import java.time.LocalDate;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

// 시술 전 멈춤 약: 의료진이 멈추라고 한 약과 기간 (SCR-074 약별 멈춤 토글)
@Entity
@Table(name = "procedure_held_medication",
    uniqueConstraints = @UniqueConstraint(columnNames = {"procedure_schedule_id", "medication_id"}),
    indexes = {
        @Index(name = "ix_procedure_held_medication_procedure_schedule_id", columnList = "procedure_schedule_id"),
        @Index(name = "ix_procedure_held_medication_medication_id", columnList = "medication_id")
    })
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class ProcedureHeldMedication {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "procedure_schedule_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private ProcedureSchedule procedureSchedule;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "medication_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Medication medication;

    @Column(name = "hold_start_date", nullable = false)
    private LocalDate holdStartDate;

    @Column(name = "hold_end_date", nullable = false)
    private LocalDate holdEndDate;

    public static ProcedureHeldMedication create(ProcedureSchedule procedureSchedule, Medication medication,
                                                 LocalDate holdStartDate, LocalDate holdEndDate) {
        ProcedureHeldMedication held = new ProcedureHeldMedication();
        held.procedureSchedule = procedureSchedule;
        held.medication = medication;
        held.holdStartDate = holdStartDate;
        held.holdEndDate = holdEndDate;
        return held;
    }
}
