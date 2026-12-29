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
import jakarta.persistence.UniqueConstraint;
import java.time.Duration;
import java.time.OffsetDateTime;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;
import org.hibernate.annotations.UpdateTimestamp;
import org.hibernate.type.SqlTypes;

// 작성 중 등록. 작성자와 등록 대상 조합마다 1개라 다시 저장하면 덮어쓴다 (REG-01~04)
@Entity
@Table(
    name = "registration_draft",
    uniqueConstraints = @UniqueConstraint(columnNames = {"device_user_id", "target_user_id"}),
    indexes = {
        @Index(name = "ix_registration_draft_device_user_id", columnList = "device_user_id"),
        @Index(name = "ix_registration_draft_target_user_id", columnList = "target_user_id"),
        @Index(name = "ix_registration_draft_expires", columnList = "expires_at")
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class RegistrationDraft {

    // REG-02·03 (12/9 결정): 마지막 저장부터 1시간
    private static final Duration KEEP_DURATION = Duration.ofHours(1);

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    // 작성자. 대신 등록이면 보호자
    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    // 약이 들어갈 계정. 본인 등록이면 작성자와 같다
    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "target_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser targetUser;

    @Enumerated(EnumType.STRING)
    @Column(name = "draft_source", nullable = false, length = 10)
    private DraftSource draftSource;

    @Column(name = "current_step", nullable = false, length = 10)
    private String currentStep;

    // 구조는 프론트가 정하므로 JSON 문자열 그대로 보관한다 (REG-03 version 1)
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "draft_json", nullable = false)
    private String draftJson;

    @Column(name = "expires_at", nullable = false)
    private OffsetDateTime expiresAt;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at", nullable = false)
    private OffsetDateTime updatedAt;

    public static RegistrationDraft create(DeviceUser deviceUser, DeviceUser targetUser) {
        RegistrationDraft draft = new RegistrationDraft();
        draft.deviceUser = deviceUser;
        draft.targetUser = targetUser;
        return draft;
    }

    // 저장할 때마다 만료를 지금부터 1시간으로 다시 잡는다
    public void write(DraftSource draftSource, String currentStep, String draftJson, OffsetDateTime now) {
        this.draftSource = draftSource;
        this.currentStep = currentStep;
        this.draftJson = draftJson;
        this.expiresAt = now.plus(KEEP_DURATION);
    }
}
