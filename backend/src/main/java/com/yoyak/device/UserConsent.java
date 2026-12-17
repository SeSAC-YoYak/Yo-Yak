package com.yoyak.device;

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
import java.time.OffsetDateTime;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

@Entity
@Table(
    name = "user_consent",
    uniqueConstraints = @UniqueConstraint(columnNames = {"device_user_id", "consent_type", "terms_version"}),
    indexes = @Index(name = "ix_user_consent_device_user_id", columnList = "device_user_id")
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class UserConsent {

    private static final String DEFAULT_TERMS_VERSION = "v1";

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @Enumerated(EnumType.STRING)
    @Column(name = "consent_type", nullable = false, length = 20)
    private ConsentType consentType;

    @Column(name = "terms_version", nullable = false, length = 20)
    private String termsVersion;

    @Column(name = "is_agreed", nullable = false)
    private boolean isAgreed;

    @Column(name = "agreed_at", nullable = false)
    private OffsetDateTime agreedAt;

    public static UserConsent create(DeviceUser deviceUser, ConsentType consentType,
                                     String termsVersion, boolean isAgreed) {
        UserConsent userConsent = new UserConsent();
        userConsent.deviceUser = deviceUser;
        userConsent.consentType = consentType;
        userConsent.termsVersion = termsVersion == null ? DEFAULT_TERMS_VERSION : termsVersion;
        userConsent.isAgreed = isAgreed;
        userConsent.agreedAt = OffsetDateTime.now();
        return userConsent;
    }

    public void changeAgreement(boolean isAgreed) {
        this.isAgreed = isAgreed;
        this.agreedAt = OffsetDateTime.now();
    }
}
