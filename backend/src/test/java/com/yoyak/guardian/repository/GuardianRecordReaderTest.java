package com.yoyak.guardian.repository;

import static org.assertj.core.api.Assertions.assertThatCode;

import java.time.LocalDate;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

// SQL이 schema.sql의 표·칸 이름과 맞는지 실제 DB로 확인한다 (기록이 없어도 쿼리는 돌아야 한다)
@SpringBootTest
@Transactional
class GuardianRecordReaderTest {

    @Autowired
    private GuardianRecordReader guardianRecordReader;

    @Test
    @DisplayName("회차 기록·약 목록·알림 한 번 더 시각 쿼리가 DB에서 오류 없이 돈다")
    void queriesRun() {
        assertThatCode(() -> {
            guardianRecordReader.findSlotRecords(1L, LocalDate.now().minusDays(30), LocalDate.now());
            guardianRecordReader.findActiveMedications(1L);
            guardianRecordReader.findLastNudgedAt(1L);
        }).doesNotThrowAnyException();
    }
}
