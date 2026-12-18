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

// 지난 수술 이력. 보호자에게 공개
@Entity
@Table(name = "user_surgery", indexes = @Index(name = "ix_user_surgery_device_user_id", columnList = "device_user_id"))
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class UserSurgery {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @Column(name = "surgery_name", nullable = false, length = 100)
    private String surgeryName;

    // 모르면 null
    @Column(name = "surgery_date")
    private LocalDate surgeryDate;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    public static UserSurgery create(DeviceUser deviceUser, String surgeryName, LocalDate surgeryDate) {
        UserSurgery userSurgery = new UserSurgery();
        userSurgery.deviceUser = deviceUser;
        userSurgery.surgeryName = surgeryName;
        userSurgery.surgeryDate = surgeryDate;
        return userSurgery;
    }
}
