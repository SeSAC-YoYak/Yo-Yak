package com.yoyak.record;

import static org.assertj.core.api.Assertions.assertThatCode;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

// 쿼리가 엔티티·DB와 맞는지 실제 DB로 확인한다 (기록이 없어도 쿼리는 돌아야 한다)
@SpringBootTest
@Transactional
class RecordReaderTest {

    @Autowired
    private RecordReader recordReader;

    @Test
    @DisplayName("회차별 복용 기록 쿼리가 DB에서 오류 없이 돈다")
    void queryRuns() {
        assertThatCode(() -> recordReader.findSlotRecords(1L, LocalDate.now().minusDays(30), LocalDate.now()))
            .doesNotThrowAnyException();
    }

    @Test
    @DisplayName("영양제 목록·먹은 기록 쿼리가 DB에서 오류 없이 돈다")
    void supplementQueriesRun() {
        OffsetDateTime now = OffsetDateTime.now();
        assertThatCode(() -> {
            recordReader.findSupplements(1L);
            recordReader.findSupplementTakes(1L, now.minusDays(30), now);
        }).doesNotThrowAnyException();
    }
}
