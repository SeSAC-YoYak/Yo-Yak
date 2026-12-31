package com.yoyak.alarm;

import com.yoyak.record.CheckedVia;
import com.yoyak.record.DoseStatus;

public record DoseCorrectResponse (
    Long doseRecordId,
    DoseStatus doseStatus,
    CheckedVia checkedVia
) {
}
