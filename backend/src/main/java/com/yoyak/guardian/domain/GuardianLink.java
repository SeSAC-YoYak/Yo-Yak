package com.yoyak.guardian.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.OffsetDateTime;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

@Getter
@Entity
@Table(name = "guardian_link")
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class GuardianLink {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "patient_id", nullable = false)
    private Long patientId;

    @Column(name = "guardian_id", nullable = false)
    private Long guardianId;

    @Column(name = "invite_code_id")
    private Long inviteCodeId;

    @Enumerated(EnumType.STRING)
    @Column(name = "link_status", nullable = false, length = 15)
    private GuardianLinkStatus linkStatus;

    @Column(name = "connected_at", nullable = false)
    private OffsetDateTime connectedAt;

    @Column(name = "disconnected_at")
    private OffsetDateTime disconnectedAt;

    @Column(name = "disconnected_by_id")
    private Long disconnectedById;

    public static GuardianLink connect(Long patientId, Long guardianId, Long inviteCodeId, OffsetDateTime now) {
        GuardianLink link = new GuardianLink();
        link.patientId = patientId;
        link.guardianId = guardianId;
        link.inviteCodeId = inviteCodeId;
        link.linkStatus = GuardianLinkStatus.CONNECTED;
        link.connectedAt = now;
        return link;
    }

    public boolean isParticipant(Long userId) {
        return patientId.equals(userId) || guardianId.equals(userId);
    }

    public boolean isConnected() {
        return linkStatus == GuardianLinkStatus.CONNECTED;
    }

    // 행은 지우지 않고 해제 시각·해제한 사용자를 남긴다 (GDN-05)
    public void disconnect(Long userId, OffsetDateTime now) {
        this.linkStatus = GuardianLinkStatus.DISCONNECTED;
        this.disconnectedAt = now;
        this.disconnectedById = userId;
    }
}
