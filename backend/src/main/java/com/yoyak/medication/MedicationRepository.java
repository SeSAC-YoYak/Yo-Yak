package com.yoyak.medication;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface MedicationRepository extends JpaRepository<Medication, Long> {

    boolean existsByDeviceUserIdAndMedicationStatus(Long deviceUserId, MedicationStatus medicationStatus);

    // TDY-01 복용 중인 약 (약이 있는지, 필요할 때만 약, 오늘 끝나는 약)
    List<Medication> findAllByDeviceUserIdAndMedicationStatusOrderById(Long deviceUserId, MedicationStatus medicationStatus);

    @Query(value = "select etc_otc from drug where item_seq = :itemSeq", nativeQuery = true)
    Optional<String> findDrugEtcOtc(@Param("itemSeq") String itemSeq);

    // 기간이 끝난(end_date < 오늘) 복용 중인 약
    List<Medication> findAllByMedicationStatusAndEndDateBefore(MedicationStatus medicationStatus, LocalDate date);

    // 그날 회차를 만들 사용자. 조건은 findSlotTargets와 같다
    @Query("""
        select distinct m.deviceUser.id from Medication m
        where m.medicationStatus = com.yoyak.medication.MedicationStatus.ACTIVE
          and m.durationType <> com.yoyak.medication.DurationType.AS_NEEDED
          and m.startDate < :date
          and (m.endDate is null or m.endDate >= :date)
        """)
    List<Long> findSlotTargetUserIds(@Param("date") LocalDate date);

    // ALM-03: 그날 회차를 만들 약. 복용 중, 필요할 때(AS_NEEDED) 아님, 기간 안.
    // 등록한 날(start_date = 오늘)의 회차는 약 등록 때 만들었으니 뺀다
    @Query("""
        select m from Medication m
        join fetch m.deviceUser
        where m.deviceUser.id = :deviceUserId
          and m.medicationStatus = com.yoyak.medication.MedicationStatus.ACTIVE
          and m.durationType <> com.yoyak.medication.DurationType.AS_NEEDED
          and m.startDate < :date
          and (m.endDate is null or m.endDate >= :date)
        """)
    List<Medication> findSlotTargets(@Param("deviceUserId") Long deviceUserId, @Param("date") LocalDate date);

    // ALM-03: 서버가 꺼져 빠진 날이 있는지 볼 사용자. 그 사이 기간이 끝난 약도 아직 ACTIVE라서 포함된다
    @Query("""
        select distinct m.deviceUser.id from Medication m
        where m.medicationStatus = com.yoyak.medication.MedicationStatus.ACTIVE
          and m.durationType <> com.yoyak.medication.DurationType.AS_NEEDED
          and m.startDate < :today
        """)
    List<Long> findSkippedCheckUserIds(@Param("today") LocalDate today);

    @Query("""
        select min(m.startDate) from Medication m
        where m.deviceUser.id = :deviceUserId
          and m.medicationStatus = com.yoyak.medication.MedicationStatus.ACTIVE
          and m.durationType <> com.yoyak.medication.DurationType.AS_NEEDED
        """)
    Optional<LocalDate> findFirstStartDate(@Param("deviceUserId") Long deviceUserId);

    // DRW-01 약 서랍: 복용 중인 약. 기간이 끝났는데 아직 COMPLETED로 바뀌지 않은 약(end_date < 오늘)도 뺀다
    @Query("""
        select m from Medication m
        left join fetch m.prescription
        where m.deviceUser.id = :deviceUserId
          and m.medicationStatus = com.yoyak.medication.MedicationStatus.ACTIVE
          and (m.endDate is null or m.endDate >= :today)
        order by m.id
        """)
    List<Medication> findDrawerMedications(@Param("deviceUserId") Long deviceUserId, @Param("today") LocalDate today);

    // DRW-02 약 상세: 처방 이름·조제일을 같이 읽는다
    @Query("select m from Medication m left join fetch m.prescription where m.id = :id")
    Optional<Medication> findWithPrescriptionById(@Param("id") Long id);


}
