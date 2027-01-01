package com.yoyak.record;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.yoyak.alarm.DoseSlot;
import com.yoyak.device.DeviceUser;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.RegistrationChannel;
import com.yoyak.medication.SlotType;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

// DB 없이 엔티티 메서드만 확인하는 단위 테스트
class DoseRecordTest {

    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);
    private static final OffsetDateTime SCHEDULED_AT = OffsetDateTime.of(2026, 12, 21, 13, 0, 0, 0, ZoneOffset.ofHours(9));

    private DoseRecord doseRecord;

    @BeforeEach
    void setUp() {
        DeviceUser deviceUser = DeviceUser.create("hash");
        Medication medication = Medication.builder()
            .deviceUser(deviceUser)
            .medicationType(MedicationType.OTC)
            .itemSeq("202106092")
            .displayName("타이레놀정500밀리그람")
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(1)
            .durationType(DurationType.TODAY)
            .startDate(TODAY)
            .endDate(TODAY)
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(deviceUser)
            .build();
        DoseSlot doseSlot = DoseSlot.create(deviceUser, TODAY, SlotType.LUNCH, SCHEDULED_AT);
        doseRecord = DoseRecord.scheduled(doseSlot, medication);
    }

    @Test
    @DisplayName("필요할 때만 약의 기록은 회차 없이 TAKEN으로 만들고, 먹은 시각과 기록한 시각을 따로 남긴다")
    void asNeeded() {
        Medication medication = doseRecord.getMedication();
        OffsetDateTime checkedAt = SCHEDULED_AT.plusHours(2);

        DoseRecord asNeeded = DoseRecord.asNeeded(
            medication, new BigDecimal("0.5"), SCHEDULED_AT, CheckedVia.DRAWER, checkedAt);

        assertThat(asNeeded.isTaken()).isTrue();
        assertThat(asNeeded.getDoseSlot()).isNull();
        assertThat(asNeeded.getMedication()).isSameAs(medication);
        assertThat(asNeeded.getDeviceUser()).isSameAs(medication.getDeviceUser());
        assertThat(asNeeded.getDoseAmount()).isEqualByComparingTo("0.5");
        assertThat(asNeeded.getDoseUnit()).isEqualTo("정");
        assertThat(asNeeded.getTakenAt()).isEqualTo(SCHEDULED_AT);
        assertThat(asNeeded.getCheckedAt()).isEqualTo(checkedAt);
        assertThat(asNeeded.getCheckedVia()).isEqualTo(CheckedVia.DRAWER);
        assertThat(asNeeded.getMealTaken()).isNull();
    }

    @Test
    @DisplayName("SCHEDULED 기록은 REMINDING이 된다")
    void scheduledToReminding() {
        doseRecord.startReminding();

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.REMINDING);
    }

    @Test
    @DisplayName("이미 REMINDING이면 두 번 불러도 그대로다")
    void remindingStays() {
        doseRecord.startReminding();
        doseRecord.startReminding();

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.REMINDING);
    }

    @Test
    @DisplayName("이미 먹은 기록(TAKEN)은 바뀌지 않는다")
    void takenStays() {
        // 복용 체크 API(SLT-02)가 아직 없어서 상태를 직접 넣는다
        ReflectionTestUtils.setField(doseRecord, "doseStatus", DoseStatus.TAKEN);

        doseRecord.startReminding();

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
    }

    @Test
    @DisplayName("알림 중(REMINDING)인 기록은 MISSED가 된다")
    void remindingToMissed() {
        doseRecord.startReminding();

        doseRecord.markMissed();

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
    }

    @Test
    @DisplayName("이미 먹은 기록(TAKEN)은 미복용 처리에서 바뀌지 않는다")
    void takenStaysOnMissed() {
        ReflectionTestUtils.setField(doseRecord, "doseStatus", DoseStatus.TAKEN);

        doseRecord.markMissed();

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
    }

    @Test
    @DisplayName("SCHEDULED에서 MISSED로 바로 가지 않는다 (상태표에 없는 길)")
    void scheduledStaysOnMissed() {
        doseRecord.markMissed();

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.SCHEDULED);
    }

    @Test
    @DisplayName("체크하면 TAKEN이 되고 식사 여부·시각·경로가 남는다")
    void take() {
        OffsetDateTime takenAt = SCHEDULED_AT.plusMinutes(5);
        doseRecord.startReminding();

        doseRecord.take(false, CheckedVia.CHECKLIST, takenAt);

        assertThat(doseRecord.isTaken()).isTrue();
        assertThat(doseRecord.getMealTaken()).isFalse();
        assertThat(doseRecord.getTakenAt()).isEqualTo(takenAt);
        assertThat(doseRecord.getCheckedAt()).isEqualTo(takenAt);
        assertThat(doseRecord.getCheckedVia()).isEqualTo(CheckedVia.CHECKLIST);
    }

    @Test
    @DisplayName("미복용(MISSED) 처리된 뒤에도 먹었다고 기록할 수 있다")
    void takeAfterMissed() {
        doseRecord.startReminding();
        doseRecord.markMissed();

        doseRecord.take(true, CheckedVia.CHECKLIST, SCHEDULED_AT.plusMinutes(90));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
    }

    @Test
    @DisplayName("이미 먹은 기록은 다시 체크할 수 없고 처음 값이 남는다")
    void rejectSecondTake() {
        doseRecord.take(true, CheckedVia.CHECKLIST, SCHEDULED_AT);

        assertThatThrownBy(() -> doseRecord.take(false, CheckedVia.CHECKLIST, SCHEDULED_AT.plusMinutes(5)))
            .isInstanceOf(IllegalStateException.class);
        assertThat(doseRecord.getTakenAt()).isEqualTo(SCHEDULED_AT);
        assertThat(doseRecord.getMealTaken()).isTrue();
    }

    @Test
    @DisplayName("미복용을 먹었어요로 정정하면 먹은 시각과 정정한 시각이 따로 남고, 식사 여부는 비어 있다")
    void correctMissedToTaken() {
        doseRecord.startReminding();
        doseRecord.markMissed();

        doseRecord.correctToTaken(SCHEDULED_AT, CheckedVia.PAST_CARD, SCHEDULED_AT.plusDays(1));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
        assertThat(doseRecord.getTakenAt()).isEqualTo(SCHEDULED_AT);
        assertThat(doseRecord.getCheckedAt()).isEqualTo(SCHEDULED_AT.plusDays(1));
        assertThat(doseRecord.getCheckedVia()).isEqualTo(CheckedVia.PAST_CARD);
        assertThat(doseRecord.getMealTaken()).isNull();
    }

    @Test
    @DisplayName("먹었어요를 못 먹었어요로 정정하면 먹은 시각과 식사 여부가 지워진다")
    void correctTakenToNotTaken() {
        doseRecord.take(true, CheckedVia.CHECKLIST, SCHEDULED_AT);

        doseRecord.correctToNotTaken(CheckedVia.PAST_CARD, SCHEDULED_AT.plusMinutes(10));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.NOT_TAKEN);
        assertThat(doseRecord.getTakenAt()).isNull();
        assertThat(doseRecord.getMealTaken()).isNull();
    }

    @Test
    @DisplayName("예정·알림 중인 기록과 같은 값으로는 정정할 수 없다")
    void rejectCorrect() {
        assertThatThrownBy(() -> doseRecord.correctToNotTaken(CheckedVia.PAST_CARD, SCHEDULED_AT))
            .isInstanceOf(IllegalStateException.class);

        doseRecord.startReminding();
        assertThatThrownBy(() -> doseRecord.correctToTaken(SCHEDULED_AT, CheckedVia.PAST_CARD, SCHEDULED_AT))
            .isInstanceOf(IllegalStateException.class);

        doseRecord.markMissed();
        doseRecord.correctToNotTaken(CheckedVia.PAST_CARD, SCHEDULED_AT);
        assertThatThrownBy(() -> doseRecord.correctToNotTaken(CheckedVia.PAST_CARD, SCHEDULED_AT))
            .isInstanceOf(IllegalStateException.class);
    }
}
