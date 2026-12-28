package com.yoyak.guardian.service;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLinkStatus;
import com.yoyak.guardian.dto.GuardianDashboardResponse;
import com.yoyak.guardian.dto.GuardianDayRecordResponse;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.guardian.repository.GuardianRecordReader;
import com.yoyak.guardian.repository.GuardianRecordReader.MedicationRow;
import com.yoyak.guardian.repository.GuardianRecordReader.SlotRecordRow;
import com.yoyak.health.AllergyType;
import com.yoyak.health.Disease;
import com.yoyak.health.DiseaseRepository;
import com.yoyak.health.UserAllergy;
import com.yoyak.health.UserAllergyRepository;
import com.yoyak.health.UserDisease;
import com.yoyak.health.UserDiseaseRepository;
import com.yoyak.health.UserSurgeryRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.SlotType;
import com.yoyak.record.CheckedVia;
import com.yoyak.record.DoseStatus;
import java.time.Duration;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// GDN-06·08 보호자가 보는 복약자 복용 현황.
// 계산 기준 (정책정의서 6번, 12/9 결정): 영양제 제외, 시간이 지난 회차(예정 시각이 지난 회차)만 복용률에 넣는다.
@Service
@RequiredArgsConstructor
public class GuardianDashboardService {

    private static final ZoneId KST = ZoneId.of("Asia/Seoul");
    // 첫 알림 뒤 이 시간이 지나도 체크가 없으면 보호자에게 '30분 미확인' (정책정의서 3번)
    private static final Duration UNCHECKED_ALERT_AFTER = Duration.ofMinutes(30);

    private final GuardianLinkRepository guardianLinkRepository;
    private final GuardianRecordReader guardianRecordReader;
    private final DeviceUserRepository deviceUserRepository;
    private final UserAllergyRepository userAllergyRepository;
    private final UserDiseaseRepository userDiseaseRepository;
    private final UserSurgeryRepository userSurgeryRepository;
    private final DiseaseRepository diseaseRepository;

    // GDN-06
    @Transactional(readOnly = true)
    public GuardianDashboardResponse getDashboard(Long guardianId) {
        return getDashboard(guardianId, OffsetDateTime.now(KST));
    }

    GuardianDashboardResponse getDashboard(Long guardianId, OffsetDateTime now) {
        Long patientId = connectedPatientId(guardianId);
        DeviceUser patient = findPatient(patientId);
        LocalDate today = now.atZoneSameInstant(KST).toLocalDate();
        LocalDate weekStart = weekStartOf(today);

        Map<LocalDate, List<SlotView>> slotsByDate = toSlotViews(
            guardianRecordReader.findSlotRecords(patientId, weekStart, weekStart.plusDays(6)))
            .stream()
            .collect(Collectors.groupingBy(SlotView::date));

        return new GuardianDashboardResponse(
            new GuardianDashboardResponse.Patient(patientId, patient.getName(), patient.getPhone()),
            statusCard(slotsByDate.getOrDefault(today, List.of()), now),
            weeklyAdherence(slotsByDate, weekStart, today, now),
            health(patientId),
            medications(patientId));
    }

    // GDN-08
    @Transactional(readOnly = true)
    public GuardianDayRecordResponse getDayRecord(Long guardianId, String rawDate) {
        return getDayRecord(guardianId, rawDate, OffsetDateTime.now(KST));
    }

    GuardianDayRecordResponse getDayRecord(Long guardianId, String rawDate, OffsetDateTime now) {
        Long patientId = connectedPatientId(guardianId);
        LocalDate today = now.atZoneSameInstant(KST).toLocalDate();
        LocalDate weekStart = weekStartOf(today);
        LocalDate weekEnd = weekStart.plusDays(6);
        LocalDate date = parseDate(rawDate);
        if (date.isBefore(weekStart) || date.isAfter(weekEnd)) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }

        DeviceUser patient = findPatient(patientId);
        List<SlotView> slots = toSlotViews(guardianRecordReader.findSlotRecords(patientId, date, date));
        boolean isToday = date.equals(today);

        return new GuardianDayRecordResponse(
            new GuardianDayRecordResponse.Patient(patientId, patient.getName()),
            date,
            dayOfWeek(date),
            isToday,
            date.isAfter(today),
            new GuardianDayRecordResponse.Summary(
                count(slots, SlotStatus.TAKEN),
                (int) slots.stream().filter(slot -> slot.isElapsed(now)).count(),
                slots.size(),
                isToday ? (int) slots.stream().filter(SlotView::isPending).count() : 0),
            date.equals(weekStart) ? null : date.minusDays(1),
            date.equals(weekEnd) ? null : date.plusDays(1),
            slots.stream()
                .map(slot -> new GuardianDayRecordResponse.Slot(
                    slot.slotType().name(),
                    toKst(slot.scheduledAt()),
                    slot.medications(),
                    slot.status().name(),
                    toKst(slot.takenAt()),
                    slot.recordedVia(),
                    slot.takenAfterMissed()))
                .toList());
    }

    private Long connectedPatientId(Long guardianId) {
        return guardianLinkRepository.findByGuardianIdAndLinkStatus(guardianId, GuardianLinkStatus.CONNECTED)
            .orElseThrow(() -> new BusinessException(ErrorCode.GUARDIAN_NOT_CONNECTED))
            .getPatientId();
    }

    private DeviceUser findPatient(Long patientId) {
        return deviceUserRepository.findById(patientId)
            .orElseThrow(() -> new BusinessException(ErrorCode.GUARDIAN_NOT_CONNECTED));
    }

    // ---- 상태 카드 ----

    // 오늘 회차 중 보호자가 지금 알아야 할 것 하나: 알림 중 → 미복용 → 다음 알림 → 다 드심 순서
    private GuardianDashboardResponse.StatusCard statusCard(List<SlotView> todaySlots, OffsetDateTime now) {
        SlotView reminding = todaySlots.stream()
            .filter(slot -> slot.status() == SlotStatus.REMINDING)
            .findFirst()
            .orElse(null);
        if (reminding != null) {
            boolean unchecked = !Duration.between(reminding.scheduledAt(), now).minus(UNCHECKED_ALERT_AFTER).isNegative();
            return unchecked
                ? card(reminding, "UNCHECKED_30M", "알림을 보냈는데 아직 답이 없어요")
                : card(reminding, "CHECKING", "알림이 갔어요. 30분이 지나도 안 드시면 알려드릴게요.");
        }

        SlotView missed = todaySlots.stream()
            .filter(slot -> slot.status() == SlotStatus.MISSED)
            .reduce((first, second) -> second)
            .orElse(null);
        if (missed != null) {
            return card(missed, "MISSED", "마지막 알림 뒤에도 안 드셔서 미복용으로 기록했어요");
        }

        SlotView next = todaySlots.stream()
            .filter(slot -> slot.status() == SlotStatus.SCHEDULED)
            .findFirst()
            .orElse(null);
        if (next != null) {
            return card(next, "NEXT_ALARM", "지금까지 오늘 약을 잘 드셨어요.");
        }

        if (!todaySlots.isEmpty() && todaySlots.get(todaySlots.size() - 1).status() == SlotStatus.TAKEN) {
            return card(todaySlots.get(todaySlots.size() - 1), "TAKEN", "오늘 약을 모두 드셨어요.");
        }
        return new GuardianDashboardResponse.StatusCard("NONE", null, null, null, null, List.of(), null, false, null);
    }

    private GuardianDashboardResponse.StatusCard card(SlotView slot, String status, String message) {
        boolean isWarn = "UNCHECKED_30M".equals(status) || "MISSED".equals(status);
        return new GuardianDashboardResponse.StatusCard(
            status,
            slot.slotId(),
            slot.slotType().name(),
            toKst(slot.scheduledAt()),
            slot.alarmStep(),
            isWarn ? slot.uncheckedMedications() : List.of(),
            message,
            isWarn,
            isWarn ? guardianRecordReader.findLastNudgedAt(slot.slotId()).map(GuardianDashboardService::toKst).orElse(null) : null);
    }

    // ---- 주간 복용률 ----

    private GuardianDashboardResponse.WeeklyAdherence weeklyAdherence(
        Map<LocalDate, List<SlotView>> slotsByDate, LocalDate weekStart, LocalDate today, OffsetDateTime now
    ) {
        List<GuardianDashboardResponse.Day> days = new ArrayList<>();
        int totalTaken = 0;
        int totalElapsed = 0;
        for (int i = 0; i < 7; i++) {
            LocalDate date = weekStart.plusDays(i);
            List<SlotView> slots = slotsByDate.getOrDefault(date, List.of());
            int taken = count(slots, SlotStatus.TAKEN);
            int elapsed = (int) slots.stream().filter(slot -> slot.isElapsed(now)).count();
            totalTaken += taken;
            totalElapsed += elapsed;
            days.add(new GuardianDashboardResponse.Day(
                date,
                dayOfWeek(date),
                taken,
                elapsed,
                slots.size(),
                slots.stream().anyMatch(slot -> slot.status() == SlotStatus.MISSED || slot.status() == SlotStatus.NOT_TAKEN),
                date.equals(today),
                date.isAfter(today)));
        }
        // 복용률 = TAKEN ÷ 시간이 지난 회차. 지난 회차가 없으면 null (화면은 "-")
        Double rate = totalElapsed == 0 ? null : (double) totalTaken / totalElapsed;
        return new GuardianDashboardResponse.WeeklyAdherence(
            weekStart, weekStart.plusDays(6), rate, totalTaken, totalElapsed, days);
    }

    // ---- 건강 정보·약 목록 ----

    // 알레르기·질환·수술 이력만. 임신·수유 여부는 보호자에게 보이지 않는다 (정책정의서 7번)
    private GuardianDashboardResponse.Health health(Long patientId) {
        List<UserAllergy> allergies = userAllergyRepository.findAllByDeviceUserId(patientId);
        List<String> diseaseCodes = userDiseaseRepository.findAllByDeviceUserId(patientId).stream()
            .map(UserDisease::getDiseaseCode)
            .toList();
        Map<String, String> diseaseNames = diseaseRepository.findAllById(diseaseCodes).stream()
            .collect(Collectors.toMap(Disease::getCode, Disease::getName));

        return new GuardianDashboardResponse.Health(
            allergyNames(allergies, AllergyType.DRUG),
            allergyNames(allergies, AllergyType.FOOD),
            diseaseCodes.stream().map(code -> diseaseNames.getOrDefault(code, code)).toList(),
            userSurgeryRepository.findAllByDeviceUserId(patientId).stream()
                .map(surgery -> new GuardianDashboardResponse.Surgery(surgery.getSurgeryName(), surgery.getSurgeryDate()))
                .toList());
    }

    private static List<String> allergyNames(List<UserAllergy> allergies, AllergyType type) {
        return allergies.stream()
            .filter(allergy -> allergy.getAllergyType() == type)
            .map(UserAllergy::getInputName)
            .toList();
    }

    private List<GuardianDashboardResponse.Medication> medications(Long patientId) {
        return guardianRecordReader.findActiveMedications(patientId).stream()
            .map(medication -> new GuardianDashboardResponse.Medication(
                medication.medicationId(),
                medication.displayName(),
                medication.medicationType().name(),
                medication.prescriptionName(),
                doseText(medication),
                medication.registeredById() != null && !medication.registeredById().equals(patientId)))
            .toList();
    }

    // 예: "1회 1정 · 하루 3번", 필요할 때만 먹는 약은 "1회 1정 · 필요할 때"
    public static String doseText(MedicationRow medication) {
        String perDose = "1회 " + medication.doseAmount().stripTrailingZeros().toPlainString() + medication.doseUnit();
        if (medication.durationType() == DurationType.AS_NEEDED) {
            return perDose + " · 필요할 때";
        }
        return medication.dailyFrequency() == null ? perDose : perDose + " · 하루 " + medication.dailyFrequency() + "번";
    }

    // ---- 회차 묶기 ----

    // 약 하나하나의 기록을 회차 단위로 묶는다 (회차 = 같은 시각에 먹는 약 묶음)
    static List<SlotView> toSlotViews(List<SlotRecordRow> rows) {
        Map<Long, List<SlotRecordRow>> bySlot = rows.stream()
            .collect(Collectors.groupingBy(SlotRecordRow::slotId, LinkedHashMap::new, Collectors.toList()));
        return bySlot.values().stream()
            .map(GuardianDashboardService::toSlotView)
            .sorted(Comparator.comparing(SlotView::scheduledAt))
            .toList();
    }

    private static SlotView toSlotView(List<SlotRecordRow> records) {
        SlotRecordRow first = records.get(0);
        SlotStatus status = SlotStatus.of(records);
        SlotRecordRow lastTaken = records.stream()
            .filter(record -> record.takenAt() != null && record.doseStatus() == DoseStatus.TAKEN)
            .max(Comparator.comparing(SlotRecordRow::takenAt))
            .orElse(null);
        boolean taken = status == SlotStatus.TAKEN;

        return new SlotView(
            first.slotId(),
            first.slotDate(),
            first.slotType(),
            first.scheduledAt(),
            first.alarmStep(),
            status,
            medicationNames(records),
            medicationNames(records.stream().filter(record -> record.doseStatus() != DoseStatus.TAKEN).toList()),
            taken && lastTaken != null ? lastTaken.takenAt() : null,
            taken && lastTaken != null ? recordedVia(lastTaken.checkedVia()) : null,
            taken && first.missedProcessedAt() != null);
    }

    // 처방약은 처방 이름으로 묶는다. 예: "혈압·당뇨약 (노바스크정5밀리그람 · 리피토정10밀리그램)"
    static List<String> medicationNames(List<SlotRecordRow> records) {
        Map<String, List<String>> groups = new LinkedHashMap<>();
        for (SlotRecordRow record : records) {
            String key = record.prescriptionName() != null ? "RX:" + record.prescriptionName() : "MED:" + record.medicationId();
            groups.computeIfAbsent(key, ignored -> new ArrayList<>()).add(shortName(record.displayName()));
        }
        return groups.entrySet().stream()
            .map(entry -> entry.getKey().startsWith("RX:")
                ? entry.getKey().substring(3) + " (" + String.join(" · ", entry.getValue()) + ")"
                : entry.getValue().get(0))
            .toList();
    }

    // 허가 이름 뒤의 괄호(성분명)를 뺀다. 예: "노바스크정5밀리그람(암로디핀베실산염)" → "노바스크정5밀리그람"
    private static String shortName(String displayName) {
        int bracket = displayName.indexOf('(');
        return bracket > 0 ? displayName.substring(0, bracket).trim() : displayName;
    }

    // dose_record.checked_via → 화면의 기록 방법 (GDN-08 recordedVia)
    private static String recordedVia(CheckedVia checkedVia) {
        if (checkedVia == null) {
            return null;
        }
        return switch (checkedVia) {
            case CHECKLIST -> "ALARM";
            case TODAY -> "TODAY";
            case CHAT -> "CHAT";
            case PAST_CARD -> "CORRECTION";
            // DRAWER(필요할 때 약)는 회차가 없어 여기 오지 않고, SEED는 시드 데이터라 방법을 보이지 않는다
            case DRAWER, SEED -> null;
        };
    }

    // ---- 날짜 도우미 ----

    // 이번 주 일요일 (일~토, Asia/Seoul)
    static LocalDate weekStartOf(LocalDate date) {
        return date.minusDays(date.getDayOfWeek().getValue() % 7);
    }

    private static String dayOfWeek(LocalDate date) {
        return date.getDayOfWeek().name().substring(0, 3);
    }

    private static LocalDate parseDate(String rawDate) {
        try {
            return LocalDate.parse(rawDate);
        } catch (DateTimeParseException e) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
    }

    private static int count(List<SlotView> slots, SlotStatus status) {
        return (int) slots.stream().filter(slot -> slot.status() == status).count();
    }

    private static OffsetDateTime toKst(OffsetDateTime time) {
        return time == null ? null : time.atZoneSameInstant(KST).toOffsetDateTime();
    }

    // 회차 상태: 약 하나하나의 상태를 모아 하나로 본다
    enum SlotStatus {
        SCHEDULED, REMINDING, TAKEN, MISSED, NOT_TAKEN;

        static SlotStatus of(List<SlotRecordRow> records) {
            List<DoseStatus> statuses = records.stream().map(SlotRecordRow::doseStatus).filter(Objects::nonNull).toList();
            if (!statuses.isEmpty() && statuses.stream().allMatch(DoseStatus.TAKEN::equals)) {
                return TAKEN;
            }
            if (statuses.contains(DoseStatus.REMINDING)) {
                return REMINDING;
            }
            if (statuses.contains(DoseStatus.SCHEDULED)) {
                return SCHEDULED;
            }
            // 일부만 먹고 남은 약이 미복용이면 회차는 미복용 (남은 약으로 알린다, 정책정의서 3번)
            if (statuses.contains(DoseStatus.MISSED)) {
                return MISSED;
            }
            return NOT_TAKEN;
        }
    }

    record SlotView(
        Long slotId,
        LocalDate date,
        SlotType slotType,
        OffsetDateTime scheduledAt,
        int alarmStep,
        SlotStatus status,
        List<String> medications,
        List<String> uncheckedMedications,
        OffsetDateTime takenAt,
        String recordedVia,
        boolean takenAfterMissed
    ) {

        // 예정 시각(첫 알림 시각)이 지났으면 복용률 분모에 넣는다
        boolean isElapsed(OffsetDateTime now) {
            return !scheduledAt.isAfter(now);
        }

        // 오늘 남은 알림 회차
        boolean isPending() {
            return status == SlotStatus.SCHEDULED || status == SlotStatus.REMINDING;
        }
    }
}
