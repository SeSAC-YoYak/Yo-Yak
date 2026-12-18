package com.yoyak.medication;

import com.yoyak.device.DeviceUser;
import jakarta.persistence.*;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

import java.time.LocalDate;
import java.time.OffsetDateTime;

@Entity
@Table(
    name="prescription",
    indexes = {
        @Index(name = "ix_prescription_device_user_id", columnList = "device_user_id"),
        @Index(name = "ix_prescription_registered_by_id", columnList = "registered_by_id")
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class Prescription {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @Column(name = "prescription_name", nullable = false, length = 50)
    private String prescriptionName;

    @Column(name = "dispensed_date")
    private LocalDate dispensedDate;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "registered_by_id")
    @OnDelete(action = OnDeleteAction.SET_NULL)
    private DeviceUser registeredBy;

    @Column(name = "created_at", nullable = false, updatable = false)
    @CreationTimestamp
    private OffsetDateTime createdAt;

    public static Prescription create(DeviceUser deviceUser,
                                      String prescriptionName,
                                      LocalDate dispensedDate,
                                      DeviceUser registeredBy) {

        Prescription prescription = new Prescription();
        prescription.deviceUser = deviceUser;
        prescription.prescriptionName = prescriptionName;
        prescription.dispensedDate = dispensedDate;
        prescription.registeredBy = registeredBy;

        return prescription;

    }

}
