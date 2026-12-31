package com.yoyak.medication;

import com.yoyak.common.client.AiServerClient;
import com.yoyak.common.client.DosageLimitResult;
import com.yoyak.common.client.DrugInfoResult;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import java.time.Clock;
import java.time.LocalDate;
import java.time.Period;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

// REG-06 일반의약품 확인 (허가 용법)
@Service
@RequiredArgsConstructor
public class DrugConfirmService {

    private final AiServerClient aiServerClient;
    private final RegistrationDraftService registrationDraftService;
    private final DeviceUserRepository deviceUserRepository;
    private final Clock clock;

    // @Transactional X, ai 서버 기다릴 때 db 연결을 잡고 있지 않게
    public DrugConfirmResponse confirm(Long deviceUserId, Long targetUserId, String itemSeq) {
        Long resolvedTargetUserId = registrationDraftService.resolveTargetUserId(deviceUserId, targetUserId);
        LocalDate birthDate = findBirthDate(resolvedTargetUserId);

        DrugInfoResult drug = aiServerClient.getDrugInfo(itemSeq);
        return DrugConfirmResponse.of(drug, findDosageLimit(itemSeq, birthDate));
    }

    private LocalDate findBirthDate(Long targetUserId) {
        return deviceUserRepository.findById(targetUserId)
            .map(DeviceUser::getBirthDate)
            .orElse(null);
    }

    // 나이를 모르면 맞는 범위를 고를 수 없어 확인하지 못한 것으로 본다. AI 서버에는 생년월일 대신 만 나이만 보낸다
    private DosageLimitResult.Range findDosageLimit(String itemSeq, LocalDate birthDate) {
        if (birthDate == null) {
            return null;
        }
        int age = Period.between(birthDate, LocalDate.now(clock)).getYears();
        return aiServerClient.getDosageLimit(itemSeq, age).applied();
    }
}
