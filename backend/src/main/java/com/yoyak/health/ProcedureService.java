package com.yoyak.health;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationStatus;
import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// HLT-03·04: 시술·수술 일정과 약별 멈춤 기간. 들은 대로만 기록하고, 알림은 자동으로 멈추지 않는다
@Slf4j
@Service
@RequiredArgsConstructor
public class ProcedureService {

    private final DeviceUserRepository deviceUserRepository;
    private final MedicationRepository medicationRepository;
    private final ProcedureScheduleRepository procedureScheduleRepository;
    private final ProcedureHeldMedicationRepository procedureHeldMedicationRepository;

    @Transactional(readOnly = true)
    public ProcedureListResponse getProcedures(Long deviceUserId) {
        List<ProcedureSchedule> schedules =
            procedureScheduleRepository.findAllByDeviceUserIdOrderByScheduledDateAscIdAsc(deviceUserId);
        if (schedules.isEmpty()) {
            return new ProcedureListResponse(List.of());
        }

        Map<Long, List<ProcedureListResponse.HeldMedication>> heldBySchedule = procedureHeldMedicationRepository
            .findAllWithMedication(schedules.stream().map(ProcedureSchedule::getId).toList()).stream()
            .collect(Collectors.groupingBy(
                held -> held.getProcedureSchedule().getId(),
                Collectors.mapping(held -> new ProcedureListResponse.HeldMedication(
                    held.getMedication().getId(),
                    held.getMedication().getDisplayName(),
                    held.getHoldStartDate(),
                    held.getHoldEndDate()), Collectors.toList())));

        return new ProcedureListResponse(schedules.stream()
            .map(schedule -> new ProcedureListResponse.Procedure(
                schedule.getId(),
                schedule.getProcedureType(),
                schedule.getScheduledDate(),
                heldBySchedule.getOrDefault(schedule.getId(), List.of())))
            .toList());
    }

    @Transactional
    public ProcedureCreateResponse createProcedure(Long deviceUserId, ProcedureCreateRequest request) {
        DeviceUser deviceUser = deviceUserRepository.findById(deviceUserId)
            .orElseThrow(() -> new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID));
        List<ProcedureCreateRequest.HeldMedication> heldMedications =
            request.heldMedications() == null ? List.of() : request.heldMedications();
        Map<Long, Medication> medications = findHoldableMedications(deviceUserId, heldMedications);

        ProcedureSchedule schedule = procedureScheduleRepository.save(
            ProcedureSchedule.create(deviceUser, request.procedureType().strip(), request.scheduledDate()));
        heldMedications.forEach(held -> procedureHeldMedicationRepository.save(ProcedureHeldMedication.create(
            schedule, medications.get(held.medicationId()), held.holdStartDate(), held.holdEndDate())));

        log.info("시술 일정 등록: procedureId={}, heldCount={}", schedule.getId(), heldMedications.size());
        return new ProcedureCreateResponse(schedule.getId());
    }

    // 멈춤 약은 본인의 ACTIVE 약만 (HLT-04). 남의 약·없는 약은 403, 같은 약 두 번·복용 중이 아닌 약은 400
    private Map<Long, Medication> findHoldableMedications(Long deviceUserId,
                                                          List<ProcedureCreateRequest.HeldMedication> heldMedications) {
        List<Long> ids = heldMedications.stream().map(ProcedureCreateRequest.HeldMedication::medicationId).toList();
        if (ids.stream().distinct().count() != ids.size()) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }

        Map<Long, Medication> medications = medicationRepository.findAllById(ids).stream()
            .collect(Collectors.toMap(Medication::getId, Function.identity()));
        for (Long id : ids) {
            Medication medication = medications.get(id);
            if (medication == null || !medication.getDeviceUser().getId().equals(deviceUserId)) {
                throw new BusinessException(ErrorCode.FORBIDDEN);
            }
            if (medication.getMedicationStatus() != MedicationStatus.ACTIVE) {
                throw new BusinessException(ErrorCode.INVALID_INPUT);
            }
        }
        return medications;
    }
}
