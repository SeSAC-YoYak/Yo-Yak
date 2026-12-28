package com.yoyak.chat.repository;

import com.yoyak.alarm.DoseSlot;
import com.yoyak.chat.dto.AiChatRequest;
import com.yoyak.chat.dto.AiChatRequest.DoseContext;
import com.yoyak.chat.dto.AiChatRequest.DrugAllergy;
import com.yoyak.chat.dto.AiChatRequest.MedicationContext;
import com.yoyak.chat.dto.AiChatRequest.Profile;
import com.yoyak.chat.dto.AiChatRequest.ScheduleContext;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceUser;
import com.yoyak.health.AllergyType;
import com.yoyak.health.UserAllergy;
import com.yoyak.health.UserAllergyRepository;
import com.yoyak.health.UserDisease;
import com.yoyak.health.UserDiseaseRepository;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationSchedule;
import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.Prescription;
import com.yoyak.record.DoseRecord;
import jakarta.persistence.EntityManager;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Repository;

// 상담에 붙일 맥락(먹는 약·건강 정보·어제와 오늘 복용 기록)을 읽기만 한다 (CHT-06 context)
// 약·기록은 다른 담당의 표라서 Repository를 고치지 않고 여기서 조회한다 (RecordReader와 같은 방식)
@Repository
@RequiredArgsConstructor
public class ChatContextReader {

    private final EntityManager entityManager;
    private final UserAllergyRepository userAllergyRepository;
    private final UserDiseaseRepository userDiseaseRepository;

    public long countActiveMedications(Long deviceUserId) {
        return entityManager.createQuery("""
                SELECT COUNT(m) FROM Medication m
                WHERE m.deviceUser.id = :deviceUserId
                  AND m.medicationStatus = :active
                """, Long.class)
            .setParameter("deviceUserId", deviceUserId)
            .setParameter("active", MedicationStatus.ACTIVE)
            .getSingleResult();
    }

    public AiChatRequest.Context read(DeviceUser deviceUser, OffsetDateTime now) {
        Long deviceUserId = deviceUser.getId();
        LocalDate today = now.atZoneSameInstant(ClockConfig.KST).toLocalDate();
        return new AiChatRequest.Context(
            now,
            readProfile(deviceUser),
            readMedications(deviceUserId),
            readDoses(deviceUserId, today),
            readDoses(deviceUserId, today.minusDays(1)));
    }

    private Profile readProfile(DeviceUser deviceUser) {
        List<UserAllergy> allergies = userAllergyRepository.findAllByDeviceUserId(deviceUser.getId());
        return new Profile(
            deviceUser.getBirthDate(),
            deviceUser.getIsPregnant(),
            deviceUser.getIsLactating(),
            userDiseaseRepository.findAllByDeviceUserId(deviceUser.getId()).stream()
                .map(UserDisease::getDiseaseCode)
                .toList(),
            allergies.stream()
                .filter(allergy -> allergy.getAllergyType() == AllergyType.DRUG)
                .map(allergy -> new DrugAllergy(
                    allergy.getInputName(), allergy.getIngredientCode(), allergy.getAtcCode()))
                .toList(),
            allergies.stream()
                .filter(allergy -> allergy.getAllergyType() == AllergyType.FOOD)
                .map(UserAllergy::getAllergenGroupCode)
                .toList());
    }

    // 지금 먹는 약(ACTIVE)만. 영양제도 넣는다
    private List<MedicationContext> readMedications(Long deviceUserId) {
        List<Medication> medications = entityManager.createQuery("""
                SELECT m FROM Medication m
                LEFT JOIN FETCH m.prescription
                WHERE m.deviceUser.id = :deviceUserId
                  AND m.medicationStatus = :active
                ORDER BY m.id
                """, Medication.class)
            .setParameter("deviceUserId", deviceUserId)
            .setParameter("active", MedicationStatus.ACTIVE)
            .getResultList();
        // 약마다 한 번씩 조회하지 않도록 복용 시간을 한 번에 읽어 약 ID로 묶는다
        Map<Long, List<ScheduleContext>> schedules = entityManager.createQuery("""
                SELECT s FROM MedicationSchedule s
                WHERE s.medication.deviceUser.id = :deviceUserId
                  AND s.medication.medicationStatus = :active
                ORDER BY s.id
                """, MedicationSchedule.class)
            .setParameter("deviceUserId", deviceUserId)
            .setParameter("active", MedicationStatus.ACTIVE)
            .getResultList()
            .stream()
            .collect(Collectors.groupingBy(
                schedule -> schedule.getMedication().getId(),
                Collectors.mapping(
                    schedule -> new ScheduleContext(
                        schedule.getTimingType(), schedule.getSlotType(), schedule.getOffsetMinutes()),
                    Collectors.toList())));
        return medications.stream()
            .map(medication -> toMedicationContext(
                medication, schedules.getOrDefault(medication.getId(), List.of())))
            .toList();
    }

    // 그날 회차의 기록 + 회차 없이 그날 먹은 기록('필요할 때만' 약·영양제)
    private List<DoseContext> readDoses(Long deviceUserId, LocalDate date) {
        return entityManager.createQuery("""
                SELECT dr FROM DoseRecord dr
                LEFT JOIN FETCH dr.doseSlot ds
                WHERE dr.deviceUser.id = :deviceUserId
                  AND (ds.slotDate = :date
                       OR (ds.id IS NULL AND dr.takenAt >= :from AND dr.takenAt < :to))
                ORDER BY dr.id
                """, DoseRecord.class)
            .setParameter("deviceUserId", deviceUserId)
            .setParameter("date", date)
            .setParameter("from", date.atStartOfDay(ClockConfig.KST).toOffsetDateTime())
            .setParameter("to", date.plusDays(1).atStartOfDay(ClockConfig.KST).toOffsetDateTime())
            .getResultList()
            .stream()
            .map(ChatContextReader::toDoseContext)
            .toList();
    }

    private static MedicationContext toMedicationContext(Medication medication, List<ScheduleContext> schedules) {
        Prescription prescription = medication.getPrescription();
        return new MedicationContext(
            medication.getId(),
            medication.getItemSeq(),
            medication.getSupplementReportNo(),
            medication.getDisplayName(),
            medication.getMedicationType(),
            prescription == null ? null : prescription.getPrescriptionName(),
            medication.getDoseAmount(),
            medication.getDoseUnit(),
            medication.getDailyFrequency(),
            medication.getDurationType(),
            schedules);
    }

    private static DoseContext toDoseContext(DoseRecord record) {
        DoseSlot slot = record.getDoseSlot();
        return new DoseContext(
            record.getId(),
            record.getMedication().getId(),
            slot == null ? null : slot.getId(),
            slot == null ? null : slot.getSlotType(),
            record.getDoseStatus(),
            toKst(record.getTakenAt()),
            record.getDoseAmount(),
            record.getDoseUnit(),
            slot == null ? null : toKst(slot.getScheduledAt()));
    }

    private static OffsetDateTime toKst(OffsetDateTime time) {
        return time == null ? null : time.atZoneSameInstant(ClockConfig.KST).toOffsetDateTime();
    }
}
