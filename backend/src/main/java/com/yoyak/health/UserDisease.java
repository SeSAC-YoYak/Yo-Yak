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
import jakarta.persistence.UniqueConstraint;
import java.time.OffsetDateTime;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

// 사용자 질환: 온보딩 칩 16개 중에서만 고름 (직접 입력 없음, 12/11). 연결된 보호자에게 공개
@Entity
@Table(
    name = "user_disease",
    uniqueConstraints = @UniqueConstraint(columnNames = {"device_user_id", "disease_code"}),
    indexes = {
        @Index(name = "ix_user_disease_device_user_id", columnList = "device_user_id"),
        @Index(name = "ix_user_disease_disease_code", columnList = "disease_code")
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class UserDisease {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @Column(name = "disease_code", nullable = false, length = 30)
    private String diseaseCode;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    public static UserDisease create(DeviceUser deviceUser, String diseaseCode) {
        UserDisease userDisease = new UserDisease();
        userDisease.deviceUser = deviceUser;
        userDisease.diseaseCode = diseaseCode;
        return userDisease;
    }
}
