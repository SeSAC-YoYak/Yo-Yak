package com.yoyak.device;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.temporal.ChronoUnit;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.annotations.UpdateTimestamp;
import org.hibernate.type.SqlTypes;

@Entity
@Table(name = "device_user")
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class DeviceUser {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @JdbcTypeCode(SqlTypes.CHAR)
    @Column(name = "device_token_hash", nullable = false, unique = true, length = 64)
    private String deviceTokenHash;

    @Enumerated(EnumType.STRING)
    @Column(name = "user_status", nullable = false, length = 10)
    private UserStatus userStatus;

    // 온보딩 1단계
    @Column(name = "name", length = 50)
    private String name;

    @Column(name = "birth_date")
    private LocalDate birthDate;

    @Column(name = "phone", length = 20)
    private String phone;

    @Column(name = "breakfast_time")
    private LocalTime breakfastTime;

    @Column(name = "lunch_time")
    private LocalTime lunchTime;

    @Column(name = "dinner_time")
    private LocalTime dinnerTime;

    @Column(name = "bed_time")
    private LocalTime bedTime;

    @Column(name = "alarm_enabled", nullable = false)
    private boolean alarmEnabled;

    @Column(name = "is_pregnant")
    private Boolean isPregnant;

    @Column(name = "is_lactating")
    private Boolean isLactating;

    @JdbcTypeCode(SqlTypes.SMALLINT)
    @Column(name = "onboarding_step", nullable = false)
    private Integer onboardingStep;

    @Column(name = "onboarded_at")
    private OffsetDateTime onboardedAt;

    @Column(name = "health_checked_at")
    private OffsetDateTime healthCheckedAt;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at", nullable = false)
    private OffsetDateTime updatedAt;

    // 온보딩 0단계로 만듦
    public static DeviceUser create(String deviceTokenHash) {
        DeviceUser deviceUser = new DeviceUser();
        deviceUser.deviceTokenHash = deviceTokenHash;
        deviceUser.userStatus = UserStatus.ACTIVE;
        deviceUser.alarmEnabled = true;
        deviceUser.onboardingStep = 0;
        return deviceUser;
    }

    // 온보딩 동의 누르면
    public void saveBasicInfo(String name, LocalDate birthDate) {
        this.name = name;
        this.birthDate = birthDate;
        if(this.onboardedAt == null) {
            this.onboardingStep = 1;
        }
    }

    // 취침, 식사 시간
    public void saveMealTimes(LocalTime breakfastTime,
                              LocalTime lunchTime,
                              LocalTime dinnerTime,
                              LocalTime bedTime) {

        this.breakfastTime = breakfastTime;
        this.lunchTime = lunchTime;
        this.dinnerTime = dinnerTime;
        this.bedTime = bedTime;

        if(this.onboardedAt == null && this.onboardingStep >=1) {
            this.onboardingStep = 2;
        }


    }

    // ONB-03·HLT-02: 임신·수유 여부 저장. 건강 정보 최근 확인 시각도 갱신한다
    public void saveHealthStatus(Boolean isPregnant, Boolean isLactating) {
        this.isPregnant = isPregnant;
        this.isLactating = isLactating;
        this.healthCheckedAt = OffsetDateTime.now();
    }

    // ONB-03: 온보딩 완료. 이미 마쳤으면 처음 완료 시각을 그대로 둔다
    public void completeOnboarding() {
        if (this.onboardedAt == null) {
            this.onboardedAt = OffsetDateTime.now().truncatedTo(ChronoUnit.SECONDS);
        }
        this.onboardingStep = 3;
    }
}
