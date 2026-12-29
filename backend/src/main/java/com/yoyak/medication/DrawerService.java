package com.yoyak.medication;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceUser;
import java.time.Clock;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// DRW-01 약 서랍 조회, DRW-02 약 상세 조회
@Service
@RequiredArgsConstructor
public class DrawerService {

    private final MedicationRepository medicationRepository;
    private final MedicationScheduleRepository medicationScheduleRepository;
    private final Clock clock;

    @Transactional(readOnly = true)
    public DrawerResponse getDrawer(Long deviceUserId) {
        LocalDate today = LocalDate.now(clock);
        List<Medication> medications = medicationRepository.findDrawerMedications(deviceUserId, today);
        Map<Long, List<MedicationSchedule>> schedules = medicationScheduleRepository
            .findAllByMedicationIdIn(medications.stream().map(Medication::getId).toList())
            .stream()
            .collect(Collectors.groupingBy(schedule -> schedule.getMedication().getId()));

        // 처방 이름 묶음. 처음 나온 순서(등록 순서)대로 둔다
        Map<Long, List<Medication>> byPrescription = new LinkedHashMap<>();
        medications.stream()
            .filter(medication -> medication.getMedicationType() == MedicationType.PRESCRIPTION)
            .forEach(medication -> byPrescription
                .computeIfAbsent(prescriptionId(medication), id -> new ArrayList<>())
                .add(medication));

        List<DrawerResponse.PrescriptionGroup> prescriptions = byPrescription.values().stream()
            .map(group -> toGroup(group, schedules, deviceUserId, today))
            .toList();
        List<DrawerResponse.Card> otc = medications.stream()
            .filter(medication -> medication.getMedicationType() == MedicationType.OTC)
            .map(medication -> toCard(medication, schedules, deviceUserId, today))
            .toList();
        List<DrawerResponse.SupplementCard> supplements = medications.stream()
            .filter(medication -> medication.getMedicationType() == MedicationType.SUPPLEMENT)
            .map(medication -> new DrawerResponse.SupplementCard(
                medication.getId(),
                medication.getDisplayName(),
                DoseText.of(medication, schedules.getOrDefault(medication.getId(), List.of())),
                isRegisteredByGuardian(medication, deviceUserId)))
            .toList();

        int prescriptionCount = prescriptions.stream().mapToInt(group -> group.medications().size()).sum();
        // 경고 요약은 SAF-02(/ai/v1/drawer-warnings) 연결 때 채운다.
        // 확인하지 않은 상태에서 0건으로 보내면 화면이 "겹치는 약이 없어요"로 보여 주므로 null로 둔다
        return new DrawerResponse(
            new DrawerResponse.Counts(prescriptionCount, otc.size(), supplements.size()),
            null,
            false,
            prescriptions,
            otc,
            supplements);
    }

    private DrawerResponse.PrescriptionGroup toGroup(List<Medication> group,
                                                     Map<Long, List<MedicationSchedule>> schedules,
                                                     Long deviceUserId, LocalDate today) {
        Prescription prescription = group.getFirst().getPrescription();
        return new DrawerResponse.PrescriptionGroup(
            prescription == null ? null : prescription.getId(),
            prescription == null ? null : prescription.getPrescriptionName(),
            prescription == null ? null : prescription.getDispensedDate(),
            group.stream().map(medication -> toCard(medication, schedules, deviceUserId, today)).toList());
    }

    private DrawerResponse.Card toCard(Medication medication, Map<Long, List<MedicationSchedule>> schedules,
                                       Long deviceUserId, LocalDate today) {
        return new DrawerResponse.Card(
            medication.getId(),
            medication.getDisplayName(),
            DoseText.of(medication, schedules.getOrDefault(medication.getId(), List.of())),
            medication.getDurationType(),
            medication.getEndDate(),
            MedicationPeriod.remainingDays(medication, today),
            MedicationPeriod.totalDays(medication),
            medication.getDurationType() == DurationType.AS_NEEDED,
            isRegisteredByGuardian(medication, deviceUserId),
            List.of());
    }

    // DRW-02 약 상세 조회. 본인 약이면 기간이 끝났거나 중단한 약도 보여 준다 (지난 약에서 열 때)
    @Transactional(readOnly = true)
    public MedicationDetailResponse getDetail(Long deviceUserId, Long medicationId) {
        Medication medication = medicationRepository.findWithPrescriptionById(medicationId)
            .orElseThrow(() -> new BusinessException(ErrorCode.MEDICATION_NOT_FOUND));
        if (!medication.getDeviceUser().getId().equals(deviceUserId)) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
        Prescription prescription = medication.getPrescription();
        List<MedicationSchedule> schedules = medicationScheduleRepository.findAllByMedicationId(medicationId);
        // 효능·주의(DRG-01), 음주 주의·함께 먹는 약(SAF-02)은 AI 서버 연결 때 채운다.
        // 확인하지 않은 상태라서 모두 null로 둔다 (빈 목록·hasCaution false는 '확인한 결과 없음'으로 보인다)
        return new MedicationDetailResponse(
            medication.getId(),
            medication.getMedicationType(),
            medication.getDisplayName(),
            prescription == null ? null : prescription.getPrescriptionName(),
            medication.getRegistrationChannel(),
            isRegisteredByGuardian(medication, deviceUserId),
            prescription == null ? null : prescription.getDispensedDate(),
            MedicationPeriod.totalDays(medication),
            DoseText.of(medication, schedules),
            medication.getStartDate(),
            medication.getEndDate(),
            MedicationPeriod.remainingDays(medication, LocalDate.now(clock)),
            null,
            null,
            null);
    }

    private static Long prescriptionId(Medication medication) {
        return medication.getPrescription() == null ? null : medication.getPrescription().getId();
    }

    // 보호자가 대신 등록한 약. 본인이 등록했으면 registeredBy가 본인이다
    private static boolean isRegisteredByGuardian(Medication medication, Long deviceUserId) {
        DeviceUser registeredBy = medication.getRegisteredBy();
        return registeredBy != null && !registeredBy.getId().equals(deviceUserId);
    }
}
