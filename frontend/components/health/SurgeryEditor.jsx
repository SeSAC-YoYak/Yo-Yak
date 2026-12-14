"use client";

import { useState } from "react";
import Button from "@/components/common/Button";
import { CardRow } from "@/components/common/Card";
import IconButton from "@/components/common/IconButton";
import TextButton from "@/components/common/TextButton";
import TextField from "@/components/common/TextField";
import { getKstToday } from "@/lib/care/careDate";
import { newSurgeryKey } from "@/lib/care/healthForm";

/**
 * 수술 이력 목록 + 추가 (SCR-073). Card variant="list" 안에 넣는다.
 * surgeries: [{ key, surgeryName, surgeryDate("" = 모름) }]
 */
export default function SurgeryEditor({ surgeries, onChange }) {
  const [isAdding, setIsAdding] = useState(false);
  const [draft, setDraft] = useState({ surgeryName: "", surgeryDate: "" });

  const handleAdd = () => {
    const surgeryName = draft.surgeryName.trim();
    if (!surgeryName) {
      return;
    }
    onChange([...surgeries, { key: newSurgeryKey(), surgeryName, surgeryDate: draft.surgeryDate }]);
    setDraft({ surgeryName: "", surgeryDate: "" });
    setIsAdding(false);
  };

  const handleRemove = (key) => {
    onChange(surgeries.filter((surgery) => surgery.key !== key));
  };

  return (
    <>
      {surgeries.length === 0 && !isAdding && (
        <CardRow>
          <span className="text-sub">등록된 수술 이력이 없어요</span>
        </CardRow>
      )}
      {surgeries.map(({ key, surgeryName, surgeryDate }) => (
        <CardRow key={key}>
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <span className="font-bold">{surgeryName}</span>
            <span className="text-sm text-sub">{surgeryDate || "날짜 모름"}</span>
          </div>
          <IconButton
            icon="close"
            label={`${surgeryName} 지우기`}
            onClick={() => handleRemove(key)}
          />
        </CardRow>
      ))}
      {isAdding ? (
        <div className="flex flex-col gap-2.5 py-3">
          <TextField
            id="surgeryName"
            label="수술 이름"
            value={draft.surgeryName}
            maxLength={100}
            onChange={(event) => setDraft((prev) => ({ ...prev, surgeryName: event.target.value }))}
          />
          <TextField
            id="surgeryDate"
            label="수술한 날 (모르면 비워 두세요)"
            type="date"
            max={getKstToday()}
            value={draft.surgeryDate}
            onChange={(event) => setDraft((prev) => ({ ...prev, surgeryDate: event.target.value }))}
          />
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              className="flex-1"
              onClick={() => setIsAdding(false)}
            >
              취소
            </Button>
            <Button
              size="sm"
              className="flex-1"
              disabled={!draft.surgeryName.trim()}
              onClick={handleAdd}
            >
              추가
            </Button>
          </div>
        </div>
      ) : (
        <CardRow>
          <TextButton className="px-0" onClick={() => setIsAdding(true)}>
            + 수술 이력 추가
          </TextButton>
        </CardRow>
      )}
    </>
  );
}
