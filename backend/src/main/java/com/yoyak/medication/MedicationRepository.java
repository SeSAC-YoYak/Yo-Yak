package com.yoyak.medication;

import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface MedicationRepository extends JpaRepository<Medication, Long> {

    boolean existsByDeviceUserIdAndMedicationStatus(Long deviceUserId, MedicationStatus medicationStatus);

    @Query(value = "select etc_otc from drug where item_seq = :itemSeq", nativeQuery = true)
    Optional<String> findDrugEtcOtc(@Param("itemSeq") String itemSeq);
}
