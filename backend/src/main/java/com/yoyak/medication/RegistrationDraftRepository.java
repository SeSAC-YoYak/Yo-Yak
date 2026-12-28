package com.yoyak.medication;

import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface RegistrationDraftRepository extends JpaRepository<RegistrationDraft, Long> {

    Optional<RegistrationDraft> findByDeviceUserIdAndTargetUserId(Long deviceUserId, Long targetUserId);

}
