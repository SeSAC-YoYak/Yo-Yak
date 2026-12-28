package com.yoyak.health;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLinkStatus;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.guardian.repository.GuardianRecordReader;
import com.yoyak.guardian.service.GuardianDashboardService;
import com.yoyak.medication.MedicationType;
import java.time.OffsetDateTime;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// HLT-01·02·05: 내 건강 정보 조회·수정, 응급 정보 카드
// 저장은 온보딩(ONB-03)과 같은 HealthInfoService를 쓴다
@Service
@RequiredArgsConstructor
public class MyHealthService {

    private final DeviceUserRepository deviceUserRepository;
    private final HealthInfoService healthInfoService;
    private final UserAllergyRepository userAllergyRepository;
    private final UserDiseaseRepository userDiseaseRepository;
    private final UserSurgeryRepository userSurgeryRepository;
    private final DiseaseRepository diseaseRepository;
    private final AllergenGroupRepository allergenGroupRepository;
    private final GuardianLinkRepository guardianLinkRepository;
    private final GuardianRecordReader guardianRecordReader;

    @Transactional(readOnly = true)
    public MyHealthResponse getHealth(Long deviceUserId) {
        return toResponse(findUser(deviceUserId));
    }

    @Transactional
    public MyHealthResponse updateHealth(Long deviceUserId, HealthInfoRequest request) {
        DeviceUser deviceUser = findUser(deviceUserId);
        healthInfoService.replaceHealthInfo(deviceUser, request);
        return toResponse(deviceUser);
    }

    @Transactional(readOnly = true)
    public EmergencyCardResponse getEmergencyCard(Long deviceUserId) {
        DeviceUser deviceUser = findUser(deviceUserId);
        MyHealthResponse health = toResponse(deviceUser);
        List<GuardianRecordReader.MedicationRow> activeMedications =
            guardianRecordReader.findActiveMedications(deviceUserId);

        List<String> allergies = Stream.concat(
                health.drugAllergies().stream().map(MyHealthResponse.DrugAllergy::inputName),
                health.foodAllergies().stream().map(MyHealthResponse.FoodAllergy::name))
            .toList();
        List<EmergencyCardResponse.Medication> medications = activeMedications.stream()
            .filter(medication -> medication.medicationType() != MedicationType.SUPPLEMENT)
            .map(medication -> new EmergencyCardResponse.Medication(
                medication.displayName(), GuardianDashboardService.doseText(medication)))
            .toList();
        List<EmergencyCardResponse.Supplement> supplements = activeMedications.stream()
            .filter(medication -> medication.medicationType() == MedicationType.SUPPLEMENT)
            .map(medication -> new EmergencyCardResponse.Supplement(medication.displayName()))
            .toList();
        EmergencyCardResponse.Guardian guardian = findGuardian(deviceUserId)
            .map(user -> new EmergencyCardResponse.Guardian(user.getName(), user.getPhone()))
            .orElse(null);

        return new EmergencyCardResponse(
            deviceUser.getName(),
            deviceUser.getBirthDate(),
            allergies,
            medications,
            supplements,
            health.diseases().stream().map(MyHealthResponse.Disease::name).toList(),
            guardian);
    }

    private MyHealthResponse toResponse(DeviceUser deviceUser) {
        Long deviceUserId = deviceUser.getId();
        List<UserAllergy> allergies = userAllergyRepository.findAllByDeviceUserId(deviceUserId).stream()
            .sorted(Comparator.comparing(UserAllergy::getId))
            .toList();

        return new MyHealthResponse(
            drugAllergies(allergies),
            foodAllergies(allergies),
            diseases(deviceUserId),
            surgeries(deviceUserId),
            deviceUser.getIsPregnant(),
            deviceUser.getIsLactating(),
            toKst(deviceUser.getHealthCheckedAt()),
            findGuardian(deviceUserId).map(DeviceUser::getName).orElse(null));
    }

    private static List<MyHealthResponse.DrugAllergy> drugAllergies(List<UserAllergy> allergies) {
        return allergies.stream()
            .filter(allergy -> allergy.getAllergyType() == AllergyType.DRUG)
            .map(allergy -> new MyHealthResponse.DrugAllergy(
                allergy.getId(), allergy.getInputName(), allergy.getIngredientCode(), allergy.getAtcCode()))
            .toList();
    }

    // 식품 알레르기 이름은 분류표(allergen_group) 이름을 쓴다
    private List<MyHealthResponse.FoodAllergy> foodAllergies(List<UserAllergy> allergies) {
        List<UserAllergy> foodAllergies = allergies.stream()
            .filter(allergy -> allergy.getAllergyType() == AllergyType.FOOD)
            .toList();
        Map<String, String> groupNames = allergenGroupRepository.findAllById(
                foodAllergies.stream().map(UserAllergy::getAllergenGroupCode).toList()).stream()
            .collect(Collectors.toMap(AllergenGroup::getCode, AllergenGroup::getName));

        return foodAllergies.stream()
            .map(allergy -> new MyHealthResponse.FoodAllergy(
                allergy.getId(),
                allergy.getAllergenGroupCode(),
                groupNames.getOrDefault(allergy.getAllergenGroupCode(), allergy.getInputName())))
            .toList();
    }

    // 온보딩 칩 순서(display_order)대로 보여준다
    private List<MyHealthResponse.Disease> diseases(Long deviceUserId) {
        List<String> codes = userDiseaseRepository.findAllByDeviceUserId(deviceUserId).stream()
            .map(UserDisease::getDiseaseCode)
            .toList();
        return diseaseRepository.findAllById(codes).stream()
            .sorted(Comparator.comparing(Disease::getDisplayOrder, Comparator.nullsLast(Comparator.naturalOrder())))
            .map(disease -> new MyHealthResponse.Disease(disease.getCode(), disease.getName()))
            .toList();
    }

    private List<MyHealthResponse.Surgery> surgeries(Long deviceUserId) {
        return userSurgeryRepository.findAllByDeviceUserId(deviceUserId).stream()
            .sorted(Comparator.comparing(UserSurgery::getId))
            .map(surgery -> new MyHealthResponse.Surgery(
                surgery.getId(), surgery.getSurgeryName(), surgery.getSurgeryDate()))
            .toList();
    }

    // 지금 연결(CONNECTED)된 보호자. 연결이 끊겼으면 없음
    private Optional<DeviceUser> findGuardian(Long patientId) {
        return guardianLinkRepository.findByPatientIdAndLinkStatus(patientId, GuardianLinkStatus.CONNECTED)
            .flatMap(link -> deviceUserRepository.findById(link.getGuardianId()));
    }

    private DeviceUser findUser(Long deviceUserId) {
        return deviceUserRepository.findById(deviceUserId)
            .orElseThrow(() -> new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID));
    }

    // DB에서 읽은 시각은 UTC로 올 수 있다. 화면이 앞 10글자를 날짜로 쓰므로 KST(+09:00)로 맞춘다 (#116 리뷰)
    private static OffsetDateTime toKst(OffsetDateTime time) {
        return time == null ? null : time.atZoneSameInstant(ClockConfig.KST).toOffsetDateTime();
    }
}
