package com.yoyak.guardian.repository;

import com.yoyak.guardian.domain.InviteCode;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface InviteCodeRepository extends JpaRepository<InviteCode, Long> {

    Optional<InviteCode> findByCode(String code);

    Optional<InviteCode> findFirstByOwnerIdAndRevokedAtIsNullOrderByCreatedAtDesc(Long ownerId);
}
