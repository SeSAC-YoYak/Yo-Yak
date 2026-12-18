package com.yoyak.health;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceUser;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;

@Service
@RequiredArgsConstructor
public class HealthInfoService {

    private final DiseaseRepository diseaseRepository;
    private final AllergenGroupRepository allergenGroupRepository;
    private final UserDiseaseRepository userDiseaseRepository;
    private final UserAllergyRepository userAllergyRepository;
    private final UserSurgeryRepository userSurgeryRepository;

    // ONB-03·HLT-02 공통: 보낸 목록이 저장된 목록이 된다 (기존 행을 지우고 새로 저장)
    // 코드 확인을 모두 끝낸 뒤에 지워서, 잘못된 요청이면 기존 정보가 그대로 남는다
    @Transactional
    public void replaceHealthInfo(DeviceUser deviceUser, HealthInfoRequest request) {
        List<String> diseaseCodes = distinct(request.diseaseCodes());
        List<String> foodAllergenCodes = distinct(request.foodAllergenCodes());
        List<HealthInfoRequest.DrugAllergy> drugAllergies = orEmpty(request.drugAllergies());
        List<HealthInfoRequest.Surgery> surgeries = orEmpty(request.surgeries());

        validateDiseaseCodes(diseaseCodes);
        List<AllergenGroup> allergenGroups = findAllergenGroups(foodAllergenCodes);
        validateDrugAllergies(drugAllergies);

        Long deviceUserId = deviceUser.getId();
        userDiseaseRepository.deleteAllByDeviceUserId(deviceUserId);
        userAllergyRepository.deleteAllByDeviceUserId(deviceUserId);
        userSurgeryRepository.deleteAllByDeviceUserId(deviceUserId);

        diseaseCodes.forEach(code -> userDiseaseRepository.save(UserDisease.create(deviceUser, code)));
        allergenGroups.forEach(group -> userAllergyRepository.save(UserAllergy.food(deviceUser, group)));
        drugAllergies.forEach(allergy -> userAllergyRepository.save(UserAllergy.drug(deviceUser,
            allergy.inputName(), emptyToNull(allergy.ingredientCode()), emptyToNull(allergy.atcCode()))));
        surgeries.forEach(surgery -> userSurgeryRepository.save(
            UserSurgery.create(deviceUser, surgery.surgeryName(), surgery.surgeryDate())));

        deviceUser.saveHealthStatus(request.isPregnant(), request.isLactating());
    }

    private void validateDiseaseCodes(List<String> diseaseCodes) {
        if (diseaseRepository.findAllById(diseaseCodes).size() != diseaseCodes.size()) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
    }

    private List<AllergenGroup> findAllergenGroups(List<String> foodAllergenCodes) {
        List<AllergenGroup> allergenGroups = allergenGroupRepository.findAllById(foodAllergenCodes);
        if (allergenGroups.size() != foodAllergenCodes.size()) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        return allergenGroups;
    }

    private void validateDrugAllergies(List<HealthInfoRequest.DrugAllergy> drugAllergies) {
        for (HealthInfoRequest.DrugAllergy drugAllergy : drugAllergies) {
            boolean hasIngredientCode = StringUtils.hasText(drugAllergy.ingredientCode());
            boolean hasAtcCode = StringUtils.hasText(drugAllergy.atcCode());
            boolean isUnknownIngredient = hasIngredientCode
                && !userAllergyRepository.existsDurIngredient(drugAllergy.ingredientCode());

            if ((!hasIngredientCode && !hasAtcCode) || isUnknownIngredient) {
                throw new BusinessException(ErrorCode.INVALID_INPUT);
            }
        }
    }

    private static List<String> distinct(List<String> codes) {
        return codes == null ? List.of() : codes.stream().distinct().toList();
    }

    private static <T> List<T> orEmpty(List<T> items) {
        return items == null ? List.of() : items;
    }

    private static String emptyToNull(String value) {
        return StringUtils.hasText(value) ? value : null;
    }
}
