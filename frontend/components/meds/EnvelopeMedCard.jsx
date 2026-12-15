"use client";

import { useState } from "react";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Tag from "@/components/common/Tag";
import DrugSearchPanel from "@/components/meds/DrugSearchPanel";
import Stepper from "@/components/meds/Stepper";
import { defaultTimings } from "@/lib/meds/draftJson";
import { CUSTOM_DAYS_MAX, formatDose, formatTimings } from "@/lib/meds/medsFormat";

const FIELDS = {
  doseAmount: { label: "1회", min: 0.5, max: 20, step: 0.5 },
  dailyFrequency: { label: "하루", min: 1, max: 6, step: 1 },
  totalDays: { label: "투약 일수", min: 1, max: CUSTOM_DAYS_MAX, step: 1 },
};

function formatField(field, med, value = med[field]) {
  if (field === "doseAmount") return formatDose(value, med.doseUnit);
  if (field === "dailyFrequency") return `${value}번`;
  return value ? `${value}일` : "-";
}

/**
 * SCR-012 약 카드 하나: 약 이름, 1회·하루·기간(눌러서 고침), 복용법
 * '이름 고침'(CORRECTED)은 [맞아요]/[다른 약이에요]로 확인해야 하고,
 * '확인 필요'(NOT_FOUND)는 이름을 고치기 전까지 다음으로 갈 수 없다.
 */
export default function EnvelopeMedCard({ med, onChange, onRemove }) {
  const [editingField, setEditingField] = useState(null);
  const [isSearching, setIsSearching] = useState(false);

  const isNotFound = med.nameStatus === "NOT_FOUND" || !med.itemSeq;
  const needsNameCheck = med.nameStatus === "CORRECTED" && !med.nameConfirmed;
  const name = med.itemName ?? med.recognizedName;

  const handleReplace = (item) => {
    onChange({
      ...med,
      itemSeq: item.itemSeq,
      itemName: item.itemName,
      // 사용자가 직접 고른 이름이라 확인한 것으로 본다
      nameStatus: med.recognizedName ? "CORRECTED" : "MATCHED",
      nameConfirmed: true,
    });
    setIsSearching(false);
  };

  const handleFieldChange = (field, value) => {
    if (field === "dailyFrequency") {
      // 하루 횟수를 바꾸면 끼니도 그 횟수에 맞춰 다시 채운다 (식후·식전과 간격은 그대로)
      onChange({ ...med, dailyFrequency: value, timings: defaultTimings(value, med.timings?.[0]) });
      return;
    }
    onChange({ ...med, [field]: value });
  };

  return (
    <Card>
      <div className="flex items-start gap-2">
        <b className="min-w-0 flex-1 text-base break-keep">{name}</b>
        {isNotFound && <Tag tone="orange">확인 필요</Tag>}
        {needsNameCheck && <Tag tone="orange">이름 고침</Tag>}
        {!isNotFound && med.nameStatus === "CORRECTED" && med.nameConfirmed && (
          <Tag tone="green">확인했어요</Tag>
        )}
      </div>

      {needsNameCheck && !isSearching && (
        <div className="flex flex-col gap-2 rounded-xl bg-warn-s px-3 py-2.5 text-[15px] text-warn">
          <span>
            사진에서는 &apos;{med.recognizedName}&apos;(으)로 읽혔어요. 의약품 정보와 대조해{" "}
            <b>{med.itemName}</b>(으)로 고쳤어요.
          </span>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              className="flex-1"
              onClick={() => onChange({ ...med, nameConfirmed: true })}
            >
              맞아요
            </Button>
            <Button
              variant="secondary"
              size="sm"
              className="flex-1"
              onClick={() => setIsSearching(true)}
            >
              다른 약이에요
            </Button>
          </div>
        </div>
      )}

      {isNotFound && !isSearching && (
        <div className="flex flex-col gap-2 rounded-xl bg-warn-s px-3 py-2.5 text-[15px] text-warn">
          <span>
            의약품 정보에서 찾지 못했어요. &apos;확인 필요&apos;인 약은 이름을 고치기 전까지 등록할
            수 없어요.
          </span>
          {med.candidates?.length > 0 && (
            <div className="flex flex-col gap-1.5">
              <span className="text-sm">비슷한 이름이 있어요. 맞는 약을 눌러 주세요.</span>
              {med.candidates.map((candidate) => (
                <Button
                  key={candidate.itemSeq}
                  variant="secondary"
                  size="sm"
                  onClick={() => handleReplace(candidate)}
                >
                  {candidate.itemName}
                </Button>
              ))}
            </div>
          )}
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              className="flex-1"
              onClick={() => setIsSearching(true)}
            >
              이름으로 찾기
            </Button>
            {/* 화면 설계서에 없는 동작: 잘못 읽힌 줄이면 등록이 막히지 않게 뺄 수 있게 한다 */}
            <Button variant="secondary" size="sm" className="flex-1" onClick={onRemove}>
              이 약 빼기
            </Button>
          </div>
        </div>
      )}

      {isSearching && (
        <DrugSearchPanel
          title="맞는 약 이름 찾기"
          initialQuery={med.recognizedName ?? ""}
          onSelect={handleReplace}
          onCancel={() => setIsSearching(false)}
        />
      )}

      <div className="grid grid-cols-3 gap-2">
        {Object.entries(FIELDS).map(([field, config]) => (
          <button
            key={field}
            type="button"
            aria-expanded={editingField === field}
            onClick={() => setEditingField((prev) => (prev === field ? null : field))}
            className={`flex min-h-14 flex-col gap-0.5 rounded-[10px] border px-2.5 py-2 text-left ${
              editingField === field ? "border-pri bg-pri-s" : "border-line bg-[#fafaf8]"
            }`}
          >
            <span className="text-[13px] text-sub">{config.label}</span>
            <b className="text-base">{formatField(field, med)}</b>
          </button>
        ))}
      </div>

      {editingField && (
        <div className="flex items-center justify-between gap-3 rounded-xl bg-muted px-3 py-2">
          <span className="text-[15px] font-bold">{FIELDS[editingField].label} 고치기</span>
          <Stepper
            label={FIELDS[editingField].label}
            value={med[editingField] ?? FIELDS[editingField].min}
            min={FIELDS[editingField].min}
            max={FIELDS[editingField].max}
            step={FIELDS[editingField].step}
            format={(value) => formatField(editingField, med, value)}
            onChange={(value) => handleFieldChange(editingField, value)}
          />
        </div>
      )}

      <div className="flex justify-between gap-3 text-[15px]">
        <span className="text-sub">복용 시점</span>
        <b className="text-right">{formatTimings(med.timings) || "-"}</b>
      </div>
    </Card>
  );
}
