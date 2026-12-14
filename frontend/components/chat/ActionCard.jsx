"use client";

import { useMemo, useState } from "react";
import Button from "@/components/common/Button";
import CheckBox from "@/components/common/CheckBox";
import Chip, { ChipGroup } from "@/components/common/Chip";
import Icon from "@/components/common/Icon";
import TextButton from "@/components/common/TextButton";
import {
  DURATION_OPTIONS,
  buildActionRows,
  buildEdits,
  formatFieldValue,
  toInputValue,
} from "@/lib/chat/actionFields";
import {
  ACTION_CONFIRM_LABELS,
  ACTION_FALLBACK_TITLES,
  ACTION_REJECT_LABEL,
  ACTION_STATUS,
  ACTION_TYPES,
} from "@/lib/chat/chatConstants";
import { isActionExpired } from "@/lib/chat/chatMessages";
import WarningList from "./WarningList";

const STATUS_NOTES = {
  CONFIRMED: "확인해서 저장했어요.",
  REJECTED: "저장하지 않았어요.",
  EXPIRED: "시간이 지나 저장하지 않았어요. 필요하면 다시 말씀해 주세요.",
  BLOCKED: "저장하지 않았어요. 필요하면 다시 말씀해 주세요.",
  UNAVAILABLE: "이 확인 카드는 다시 열 수 없어요. 필요하면 다시 말씀해 주세요.",
};

const inputClasses =
  "min-h-11 w-full rounded-xl border border-line2 bg-white px-3 text-base text-ink";

/**
 * 확인 카드 (CHT-02 reply.actionCard: actionId, actionType, medicationId, title, payload, warnings)
 * 12/14 결정: 종류별 문구·버튼, 카드의 경고 표시, 카드에서 값 고치기(edits), 한 답변에 1장,
 * 세션을 나가거나 10분이 지나면 만료, 카드를 만든 뒤 대상이 바뀌면 [확인]해도 반영하지 않음(ACTION_NOT_FOUND).
 */
export default function ActionCard({ message, state, now, onConfirm, onReject }) {
  const card = message.actionCard;
  const rows = useMemo(
    () => (card.isSummaryOnly ? [] : buildActionRows(card.actionType, card.payload)),
    [card],
  );
  const editableRows = rows.filter((row) => row.isEditable);
  const isRegister = card.actionType === ACTION_TYPES.REGISTER_MEDICATION;

  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState({});
  const [durationType, setDurationType] = useState(card.payload?.durationType ?? "");
  const [customDays, setCustomDays] = useState("");
  const [isTakenNow, setIsTakenNow] = useState(false);

  const savedStatus = state?.status ?? ACTION_STATUS.PENDING;
  const status =
    savedStatus === ACTION_STATUS.PENDING && isActionExpired(message, now)
      ? ACTION_STATUS.EXPIRED
      : savedStatus;
  const isPending = status === ACTION_STATUS.PENDING && !card.isSummaryOnly;
  const isBusy = Boolean(state?.isBusy);
  const title = card.title || ACTION_FALLBACK_TITLES[card.actionType] || "내용을 확인해 주세요";
  const isCustomDaysInvalid =
    isRegister &&
    durationType === "CUSTOM" &&
    !(Number(customDays) >= 1 && Number(customDays) <= 90);

  const handleDraftChange = (key, value) => {
    setDraft((prev) => ({ ...prev, [key]: value }));
  };

  const handleCancelEdit = () => {
    setDraft({});
    setIsEditing(false);
  };

  const handleConfirm = () => {
    const extra = {};
    if (isRegister) {
      // CHT-04: 대화로 등록(Could)은 기간·"지금 드셨어요?"를 따로 보낸다
      if (durationType) extra.durationType = durationType;
      if (durationType === "CUSTOM") extra.customDays = Number(customDays);
      extra.takenNow = isTakenNow;
    }
    onConfirm(message, { edits: buildEdits(rows, draft), extra });
  };

  return (
    <div className="flex flex-col gap-2.5 rounded-xl border border-line bg-white px-3 py-2.5">
      <b className="text-base">{title}</b>

      {rows.length > 0 && (
        <dl className="m-0 flex flex-col gap-1.5">
          {rows.map((row) => (
            <div key={row.key} className="flex flex-col gap-1">
              <div className="flex items-start justify-between gap-3">
                <dt className="text-[15px] text-sub">{row.label}</dt>
                {!(isEditing && row.isEditable) && (
                  <dd className="m-0 text-right font-bold">
                    {row.hasBefore && (
                      <>
                        <span className="font-normal text-sub">
                          {formatFieldValue(row.key, row.beforeValue, row)}
                        </span>
                        <span className="px-1 font-normal text-sub" aria-label="에서">
                          →
                        </span>
                      </>
                    )}
                    {formatFieldValue(row.key, draft[row.key] ?? row.value, row)}
                  </dd>
                )}
              </div>
              {isEditing && row.isEditable && (
                <FieldInput
                  row={row}
                  value={draft[row.key] ?? toInputValue(row)}
                  onChange={(value) => handleDraftChange(row.key, value)}
                />
              )}
            </div>
          ))}
        </dl>
      )}

      {isRegister && isPending && (
        <div className="flex flex-col gap-2">
          <span className="text-[15px] text-sub">기간</span>
          <ChipGroup label="기간">
            {DURATION_OPTIONS.map((option) => (
              <Chip
                key={option.value}
                isSelected={durationType === option.value}
                onClick={() => setDurationType(option.value)}
              >
                {option.label}
              </Chip>
            ))}
          </ChipGroup>
          {durationType === "CUSTOM" && (
            <input
              type="number"
              inputMode="numeric"
              min={1}
              max={90}
              aria-label="며칠 동안 먹나요 (1~90일)"
              placeholder="며칠 동안 먹나요 (1~90일)"
              value={customDays}
              onChange={(event) => setCustomDays(event.target.value)}
              className={inputClasses}
            />
          )}
          <div className="flex items-center gap-1">
            <CheckBox isChecked={isTakenNow} onChange={setIsTakenNow} label="지금 드셨어요?" />
            <span>지금 드셨어요?</span>
          </div>
        </div>
      )}

      <WarningList warnings={card.warnings ?? []} />

      {isPending && (
        <>
          {isEditing && (
            <p className="m-0 text-sm text-sub">고친 값도 저장하기 전에 다시 확인해요.</p>
          )}
          {state?.errorMessage && (
            <p role="alert" className="m-0 text-[15px] font-bold text-danger-d">
              {state.errorMessage}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              onClick={handleConfirm}
              disabled={isBusy || isCustomDaysInvalid}
              className="flex-1"
            >
              {isBusy ? "저장하는 중" : (ACTION_CONFIRM_LABELS[card.actionType] ?? "확인")}
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => onReject(message)}
              disabled={isBusy}
              className="flex-1"
            >
              {ACTION_REJECT_LABEL}
            </Button>
          </div>
          {editableRows.length > 0 && (
            <TextButton
              className="self-start"
              onClick={isEditing ? handleCancelEdit : () => setIsEditing(true)}
              disabled={isBusy}
            >
              {isEditing ? "고친 내용 되돌리기" : "내용 고치기"}
            </TextButton>
          )}
          <p className="m-0 text-sm text-sub">10분 안에 확인하지 않으면 저장하지 않아요.</p>
        </>
      )}

      {!isPending && (
        <p
          className={`m-0 flex items-start gap-1.5 text-[15px] ${
            status === ACTION_STATUS.CONFIRMED
              ? "font-bold text-pri-d"
              : status === ACTION_STATUS.BLOCKED
                ? "font-bold text-warn"
                : "text-sub"
          }`}
        >
          {status === ACTION_STATUS.CONFIRMED && <Icon name="check" className="mt-0.5" />}
          {state?.note || STATUS_NOTES[status] || STATUS_NOTES.UNAVAILABLE}
        </p>
      )}
    </div>
  );
}

function FieldInput({ row, value, onChange }) {
  if (row.type === "select" && row.options) {
    return (
      <select
        aria-label={row.label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={inputClasses}
      >
        {row.options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }
  const inputType = ["time", "number", "date"].includes(row.type) ? row.type : "text";
  return (
    <div className="flex items-center gap-2">
      <input
        type={inputType}
        inputMode={row.type === "number" ? "decimal" : undefined}
        aria-label={row.label}
        value={value}
        min={row.type === "number" ? 0 : undefined}
        maxLength={inputType === "text" ? 50 : undefined}
        onChange={(event) => onChange(event.target.value)}
        className={inputClasses}
      />
      {row.key === "doseAmount" && row.doseUnit && (
        <span className="flex-none text-sub">{row.doseUnit}</span>
      )}
    </div>
  );
}
