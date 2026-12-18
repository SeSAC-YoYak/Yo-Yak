package com.yoyak.guardian.repository;

import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.domain.GuardianLinkStatus;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface GuardianLinkRepository extends JpaRepository<GuardianLink, Long> {

    Optional<GuardianLink> findByPatientIdAndLinkStatus(Long patientId, GuardianLinkStatus linkStatus);

    Optional<GuardianLink> findByGuardianIdAndLinkStatus(Long guardianId, GuardianLinkStatus linkStatus);

    boolean existsByPatientIdAndLinkStatus(Long patientId, GuardianLinkStatus linkStatus);

    boolean existsByGuardianIdAndLinkStatus(Long guardianId, GuardianLinkStatus linkStatus);
}
