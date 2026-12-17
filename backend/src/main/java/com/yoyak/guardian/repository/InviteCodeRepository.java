package com.yoyak.guardian.repository;

import com.yoyak.guardian.domain.InviteCode;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface InviteCodeRepository extends JpaRepository<InviteCode, Long> {

    Optional<InviteCode> findByCode(String code);

    boolean existsByCode(String code);

    List<InviteCode> findAllByOwnerIdAndRevokedAtIsNull(Long ownerId);

    Optional<InviteCode> findFirstByOwnerIdAndRevokedAtIsNullOrderByCreatedAtDesc(Long ownerId);
}
