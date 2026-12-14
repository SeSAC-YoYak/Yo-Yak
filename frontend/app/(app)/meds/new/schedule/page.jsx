"use client";

import { Suspense, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Chip, { ChipGroup } from "@/components/common/Chip";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import ScreenHeader from "@/components/common/ScreenHeader";
import { LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import { useToast } from "@/components/common/Toast";
import AlarmPreviewCard from "@/components/meds/AlarmPreviewCard";
import DraftGate from "@/components/meds/DraftGate";
import OptionButton from "@/components/meds/OptionButton";
import ProxyBanner from "@/components/meds/ProxyBanner";
import RestartGate from "@/components/meds/RestartGate";
import Stepper from "@/components/meds/Stepper";
import { useMe } from "@/hooks/useMe";
import { restartMedication } from "@/lib/api/drawerApi";
import { registerMedications } from "@/lib/api/registrationApi";
import { SLOT_LABELS } from "@/lib/format";
import {
  STEPS,
  buildDraftJson,
  buildRxMedSchedules,
  buildRxUnionSchedules,
  buildSingleSchedules,
  defaultSlotsForFrequency,
  getCandidateItemSeqs,
  isSameSchedules,
  normalizeEnvelope,
  uniqueSchedules,
} from "@/lib/meds/draftJson";
import {
  CUSTOM_DAYS_MAX,
  CUSTOM_DAYS_MIN,
  DURATION_OPTIONS,
  MEAL_SLOTS,
  OFFSET_OPTIONS,
  SLOT_ORDER,
  formatDose,
  formatDurationChoice,
  formatOffset,
  formatTimings,
  toDisplayName,
} from "@/lib/meds/medsFormat";
import {
  buildSafetyKey,
  clearSafetyCheck,
  readValidSafetyCheck,
  saveLastRegistration,
} from "@/lib/meds/regSession";
import { PAST_MEDICATIONS_QUERY_KEY } from "@/lib/meds/useRestartSource";
import { useRegContext } from "@/lib/meds/useRegContext";
import {
  draftQueryKey,
  useDraftAutosave,
  useRegistrationDraft,
  useSaveDraft,
} from "@/lib/meds/useRegistrationDraft";

// 주소: /meds/new/schedule (지난 약 다시 먹기: ?restartId=31)
export default function SchedulePage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <Schedule />
    </Suspense>
  );
}

const TITLE = "복용 시간·기간";

function Schedule() {
  const context = useRegContext();
  const restartId = context.searchParams.get("restartId");
  const draftQuery = useRegistrationDraft(context.targetUserId, { enabled: !restartId });

  if (restartId) {
    return (
      <RestartGate title={TITLE} restartId={restartId}>
        {(source) => <ScheduleEditor source={source} context={context} restartId={restartId} />}
      </RestartGate>
    );
  }

  return (
    <DraftGate
      title={TITLE}
      draftQuery={draftQuery}
      sources={["ENVELOPE", "SEARCH"]}
      buildUrl={context.buildUrl}
    >
      {(draft) => (
        <ScheduleEditor
          key={draft.draftId ?? "draft"}
          source={{
            draftSource: draft.draftSource,
            envelope:
              draft.draftSource === "ENVELOPE"
                ? normalizeEnvelope(draft.draftJson?.envelope)
                : null,
            search: draft.draftJson?.search ?? null,
            schedule: draft.draftJson?.schedule ?? null,
            draft,
          }}
          context={context}
        />
      )}
    </DraftGate>
  );
}

const TIMING_MODES = [
  { value: "AFTER_MEAL", label: "식후" },
  { value: "BEFORE_MEAL", label: "식전" },
  { value: "BEDTIME", label: "취침 전" },
];

const MEAL_TIME_KEYS = {
  BREAKFAST: "breakfastTime",
  LUNCH: "lunchTime",
  DINNER: "dinnerTime",
  BEDTIME: "bedTime",
};

// 앱 기본 간격 (lib/alarmSchedule.js AFTER_MEAL_MINUTES)
const DEFAULT_OFFSET = 30;

function buildInitialChoice(source) {
  const saved = source.schedule;
  if (source.draftSource === "ENVELOPE") {
    const medications = source.envelope.medications;
    const baseSchedules = uniqueSchedules(medications.flatMap((med) => med.timings ?? []));
    const first = saved?.schedules?.[0] ?? baseSchedules[0];
    const maxDays = Math.max(0, ...medications.map((med) => med.totalDays ?? 0)) || null;
    return {
      timingType: first?.timingType ?? "AFTER_MEAL",
      offsetMinutes: first?.offsetMinutes ?? DEFAULT_OFFSET,
      mealSlots: [],
      isCustomized: saved?.schedules?.length
        ? !isSameSchedules(saved.schedules, baseSchedules)
        : false,
      // 화면 설계서 SCR-016: 처방약은 약봉투 용법·기간이 기본값
      durationType: saved?.durationType ?? (maxDays ? "CUSTOM" : null),
      customDays: saved?.customDays ?? maxDays ?? 3,
      firstDoseSlot: saved?.firstDoseSlot ?? null,
    };
  }
  const dailyFrequency = source.search?.dailyFrequency ?? 1;
  const savedMeals = (saved?.schedules ?? [])
    .map((schedule) => schedule.slotType)
    .filter((slotType) => slotType !== "BEDTIME");
  return {
    timingType: saved?.schedules?.[0]?.timingType ?? "AFTER_MEAL",
    offsetMinutes: saved?.schedules?.[0]?.offsetMinutes ?? DEFAULT_OFFSET,
    mealSlots: savedMeals.length ? savedMeals : defaultSlotsForFrequency(dailyFrequency),
    isCustomized: true,
    durationType: saved?.durationType ?? null,
    customDays: saved?.customDays ?? 3,
    firstDoseSlot: null,
  };
}

/**
 * SCR-016 복용 시간·기간
 * 언제(식후·식전·취침 전, 간격), 얼마 동안(5종)을 고르고 알림 시각을 미리 본다(MED-01).
 * 처방약은 첫 복용 시점을 고른다. '필요할 때만'은 알림 없이 서랍에 넣는다.
 * [저장하기] → MED-02 (지난 약 다시 먹기는 DRW-05). 등록 전 확인 토큰(30분)이 없으면 다시 확인한다.
 */
function ScheduleEditor({ source, context, restartId }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();
  const { targetUserId, isProxy, buildUrl } = context;
  const meQuery = useMe({ enabled: !isProxy });
  const saveMutation = useSaveDraft(targetUserId);

  const isRx = source.draftSource === "ENVELOPE";
  const medications = isRx ? source.envelope.medications : [];
  const search = source.search;
  const [choice, setChoice] = useState(() => buildInitialChoice(source));

  const isAsNeeded = choice.durationType === "AS_NEEDED";
  const schedules = isRx
    ? buildRxUnionSchedules(medications, choice)
    : buildSingleSchedules(choice);
  // 첫 복용 시점은 실제로 드시는 때 중에서 고른다
  const firstDoseOptions = SLOT_ORDER.filter((slotType) =>
    schedules.some((schedule) => schedule.slotType === slotType),
  );
  const frequencyLimit = isRx ? null : search?.dailyFrequency;

  // 자동 저장은 내용(문자열)이 바뀔 때만 하므로 매번 새로 만들어도 된다
  const draftJson = source.draft
    ? buildDraftJson({
        envelope: source.draft.draftJson?.envelope ?? null,
        search: source.draft.draftJson?.search ?? null,
        schedule: {
          schedules,
          durationType: choice.durationType,
          customDays: choice.durationType === "CUSTOM" ? choice.customDays : null,
          firstDoseSlot: isRx ? choice.firstDoseSlot : null,
        },
      })
    : null;
  const stopAutosave = useDraftAutosave(
    saveMutation.mutate,
    { draftSource: source.draftSource, currentStep: STEPS.SCHEDULE, draftJson },
    { enabled: Boolean(draftJson) && Boolean(choice.durationType) },
  );

  const blockReason = (() => {
    if (!choice.durationType) return "얼마 동안 드실지 골라 주세요";
    if (isAsNeeded) return null;
    if (!schedules.length) return "알림 받을 때를 골라 주세요";
    if (
      frequencyLimit &&
      choice.timingType !== "BEDTIME" &&
      choice.mealSlots.length > frequencyLimit
    ) {
      return `하루 ${frequencyLimit}번으로 정했어요. 끼니를 ${frequencyLimit}개까지 골라 주세요`;
    }
    if (isRx && !firstDoseOptions.includes(choice.firstDoseSlot)) {
      return "첫 복용 시점을 골라 주세요";
    }
    return null;
  })();

  const updateChoice = (patch) => {
    setChoice((prev) => {
      const next = { ...prev, ...patch };
      if (isRx && next.firstDoseSlot) {
        const nextSlots = buildRxUnionSchedules(medications, next).map((item) => item.slotType);
        if (!nextSlots.includes(next.firstDoseSlot)) {
          next.firstDoseSlot = null;
        }
      }
      return next;
    });
  };

  const handleTimingMode = (timingType) => {
    if (timingType === choice.timingType) return;
    updateChoice({
      timingType,
      isCustomized: true,
      mealSlots:
        timingType !== "BEDTIME" && !choice.mealSlots.length ? ["BREAKFAST"] : choice.mealSlots,
    });
  };

  const handleToggleMeal = (slotType) => {
    const mealSlots = choice.mealSlots.includes(slotType)
      ? choice.mealSlots.filter((slot) => slot !== slotType)
      : [...choice.mealSlots, slotType];
    updateChoice({ mealSlots });
  };

  const handleScreenOnlyMode = () => {
    // 화면 설계서 SCR-016: 시간 간격·시각 지정은 화면만
    showToast("화면만 있는 선택지예요. 식후·식전·취침 전으로 저장돼요");
  };

  const registerMutation = useMutation({
    mutationFn: ({ body }) =>
      restartId ? restartMedication(restartId, body) : registerMedications(body),
    onSuccess: (data, { summary }) => {
      clearSafetyCheck();
      saveLastRegistration({
        ...summary,
        firstAlarmAt: data?.firstAlarmAt ?? null,
        isProxyRegistration: Boolean(data?.isProxyRegistration) || isProxy,
      });
      queryClient.invalidateQueries({ queryKey: ["today"] });
      queryClient.invalidateQueries({ queryKey: ["drawer"] });
      queryClient.invalidateQueries({ queryKey: PAST_MEDICATIONS_QUERY_KEY });
      // MED-02 성공 시 서버가 작성 중 등록을 지운다
      queryClient.setQueryData(draftQueryKey(targetUserId), { draft: null });
      router.replace(buildUrl("/meds/new/done"));
    },
    onError: (error) => {
      if (error.errorCode === "SAFETY_CHECK_REQUIRED") {
        clearSafetyCheck();
        showToast(error.message);
        router.replace(buildUrl("/meds/new/check", restartId ? { restartId } : {}));
      }
    },
  });

  const handleSave = () => {
    if (blockReason) return;
    const itemSeqs = getCandidateItemSeqs(source);
    const safety = readValidSafetyCheck(buildSafetyKey(targetUserId, itemSeqs));
    if (!safety) {
      // REG-02: 등록 전 확인 이후 이어서 하면 토큰(30분)이 만료됐을 수 있어 다시 확인한다
      showToast("등록 전 확인을 다시 해 주세요");
      router.replace(buildUrl("/meds/new/check", restartId ? { restartId } : {}));
      return;
    }
    // MED-02가 작성 중 등록을 지우므로 그 뒤에 자동 저장이 다시 만들지 않게 멈춘다
    stopAutosave();
    const base = {
      durationType: choice.durationType,
      customDays: choice.durationType === "CUSTOM" ? choice.customDays : null,
    };
    const periodText = formatDurationChoice(choice.durationType, choice.customDays);
    const summaryBase = {
      periodText,
      warningCount: safety.warningCount ?? 0,
      isAsNeeded,
      from: context.from,
    };

    if (restartId) {
      const body = {
        safetyCheckToken: safety.safetyCheckToken,
        doseAmount: search.doseAmount,
        doseUnit: search.doseUnit,
        dailyFrequency: isAsNeeded ? null : schedules.length,
        ...base,
        schedules: isAsNeeded ? [] : schedules,
      };
      registerMutation.mutate({
        body,
        summary: {
          ...summaryBase,
          items: [{ name: search.itemName, timingText: formatTimings(body.schedules) }],
        },
      });
      return;
    }

    if (isRx) {
      const envelope = source.envelope;
      const medicationBodies = medications.map((med) => {
        const medSchedules = buildRxMedSchedules(med, choice);
        return {
          medicationType: "PRESCRIPTION",
          itemSeq: med.itemSeq,
          displayName: toDisplayName(med.itemName),
          recognizedName: med.recognizedName ?? null,
          isNameCorrected: med.nameStatus === "CORRECTED",
          doseAmount: med.doseAmount,
          doseUnit: med.doseUnit,
          dailyFrequency: isAsNeeded ? null : med.dailyFrequency,
          totalDays: med.totalDays ?? null,
          ...base,
          firstDoseSlot: isAsNeeded ? null : choice.firstDoseSlot,
          schedules: medSchedules,
        };
      });
      registerMutation.mutate({
        body: {
          targetUserId,
          registrationChannel: "ENVELOPE",
          draftId: source.draft?.draftId ?? null,
          safetyCheckToken: safety.safetyCheckToken,
          prescription: {
            prescriptionName: envelope.prescriptionName.trim(),
            dispensedDate: envelope.dispensedDate ?? null,
          },
          medications: medicationBodies,
        },
        summary: {
          ...summaryBase,
          prescriptionName: envelope.prescriptionName.trim(),
          firstDoseSlot: isAsNeeded ? null : choice.firstDoseSlot,
          items: medicationBodies.map((med) => ({
            name: med.displayName,
            timingText: formatTimings(med.schedules),
          })),
        },
      });
      return;
    }

    const medicationBody = {
      medicationType: "OTC",
      itemSeq: search.itemSeq,
      displayName: toDisplayName(search.itemName),
      isNameCorrected: false,
      doseAmount: search.doseAmount,
      doseUnit: search.doseUnit,
      // 고른 끼니 수 = 하루 횟수 (SCR-014에서 고른 하루 횟수 이하)
      dailyFrequency: isAsNeeded ? null : schedules.length,
      ...base,
      firstDoseSlot: null,
      schedules: isAsNeeded ? [] : schedules,
    };
    registerMutation.mutate({
      body: {
        targetUserId,
        registrationChannel: "SEARCH",
        draftId: source.draft?.draftId ?? null,
        safetyCheckToken: safety.safetyCheckToken,
        medications: [medicationBody],
      },
      summary: {
        ...summaryBase,
        items: [
          { name: medicationBody.displayName, timingText: formatTimings(medicationBody.schedules) },
        ],
      },
    });
  };

  const mealTimes = isProxy ? null : meQuery.data?.mealTimes;
  const sourceTag = restartId ? "다시 먹기" : isRx ? "약봉투로 등록" : "이름 검색으로 등록";
  const headerTitle = isRx
    ? `${source.envelope.prescriptionName || "처방약"} · 처방약 ${medications.length}개`
    : search?.itemName;
  const usageText = isRx
    ? "약봉투 용법 · 약마다 아래 끼니대로 알려드려요"
    : restartId
      ? `지난 복용법 · ${source.doseText ?? ""}`
      : `1회 ${formatDose(search?.doseAmount, search?.doseUnit)} · 하루 ${search?.dailyFrequency ?? "-"}번`;
  const offsetTitle =
    choice.timingType === "BEDTIME"
      ? "취침 얼마 전에?"
      : choice.timingType === "BEFORE_MEAL"
        ? "식사 얼마 전에?"
        : "식사 후 언제?";
  const formatOffsetOption = (offset) => {
    if (choice.timingType === "AFTER_MEAL") return offset ? `${formatOffset(offset)} 후` : "바로";
    return offset ? `${formatOffset(offset)} 전` : "직전";
  };
  const saveError =
    registerMutation.isError && registerMutation.error.errorCode !== "SAFETY_CHECK_REQUIRED"
      ? registerMutation.error.message
      : null;

  return (
    <>
      <ScreenHeader hasBack title={TITLE} />
      <ScreenBody>
        <ProxyBanner
          isProxy={isProxy}
          description="알림 시각은 그분의 식사·취침 시간 기준이에요."
        />

        <Card className="gap-1.5">
          <Tag>{sourceTag}</Tag>
          <b className="text-[17px] break-keep">{headerTitle}</b>
          <span className="text-[15px] text-sub">{usageText}</span>
        </Card>

        {isRx && !choice.isCustomized && (
          <Note tone="green" icon="info">
            약봉투 용법으로 미리 채웠어요. 약마다 먹는 끼니는 약봉투대로 알려드려요.
          </Note>
        )}

        {!isAsNeeded && (
          <section className="flex flex-col gap-3" aria-label="복용 시점">
            <h2 className="m-0 text-base font-bold">언제 드시나요?</h2>
            <div className="grid grid-cols-3 gap-2">
              {TIMING_MODES.map((mode) => (
                <OptionButton
                  key={mode.value}
                  isSolid
                  isSelected={choice.timingType === mode.value}
                  label={mode.label}
                  onClick={() => handleTimingMode(mode.value)}
                />
              ))}
            </div>
            <div className="grid grid-cols-2 gap-2">
              <OptionButton label="시간 간격" description="화면만" onClick={handleScreenOnlyMode} />
              <OptionButton label="시각 지정" description="화면만" onClick={handleScreenOnlyMode} />
            </div>

            {choice.timingType !== "BEDTIME" && !isRx && (
              <>
                <h3 className="m-0 text-[15px] font-bold text-ink2">
                  어느 식사에 드시나요? <span className="font-normal text-sub">(여러 개 선택)</span>
                </h3>
                <div className="grid grid-cols-3 gap-2">
                  {MEAL_SLOTS.map((slotType) => (
                    <OptionButton
                      key={slotType}
                      isSelected={choice.mealSlots.includes(slotType)}
                      label={SLOT_LABELS[slotType]}
                      description={mealTimes?.[MEAL_TIME_KEYS[slotType]]}
                      onClick={() => handleToggleMeal(slotType)}
                    />
                  ))}
                </div>
              </>
            )}

            {isRx && (
              <Card variant="list" className="py-1.5">
                {medications.map((med) => (
                  <div
                    key={med.tempId}
                    className="flex justify-between gap-3 border-b border-[#eef0ec] py-2 text-[15px] last:border-b-0"
                  >
                    <span className="min-w-0 break-keep">{toDisplayName(med.itemName)}</span>
                    <b className="flex-none text-right">
                      {formatTimings(buildRxMedSchedules(med, choice))}
                    </b>
                  </div>
                ))}
              </Card>
            )}

            <h3 className="m-0 text-[15px] font-bold text-ink2">
              {offsetTitle}
              {choice.timingType === "BEDTIME" && mealTimes?.bedTime && (
                <span className="font-normal text-sub"> (취침 {mealTimes.bedTime})</span>
              )}
            </h3>
            <div className="grid grid-cols-3 gap-2">
              {OFFSET_OPTIONS.map((offset) => (
                <OptionButton
                  key={offset}
                  isSelected={choice.offsetMinutes === offset}
                  label={formatOffsetOption(offset)}
                  onClick={() => updateChoice({ offsetMinutes: offset, isCustomized: true })}
                />
              ))}
            </div>

            {isRx && (
              <>
                <h3 className="m-0 text-[15px] font-bold text-ink2">첫 복용 시점은 언제인가요?</h3>
                <div className="grid grid-cols-4 gap-2">
                  {firstDoseOptions.map((slotType) => (
                    <OptionButton
                      key={slotType}
                      isSelected={choice.firstDoseSlot === slotType}
                      label={SLOT_LABELS[slotType]}
                      onClick={() => updateChoice({ firstDoseSlot: slotType })}
                    />
                  ))}
                </div>
                <p className="m-0 text-sm text-sub">
                  약을 받은 뒤 처음 드실 때를 골라 주세요. 그 시점부터 알림이 시작돼요.
                </p>
              </>
            )}
          </section>
        )}

        <h2 className="m-0 text-base font-bold">얼마 동안 드시나요?</h2>
        <ChipGroup label="복용 기간">
          {DURATION_OPTIONS.map((option) => (
            <Chip
              key={option.value}
              isSelected={choice.durationType === option.value}
              onClick={() => updateChoice({ durationType: option.value })}
            >
              {option.label}
            </Chip>
          ))}
        </ChipGroup>
        {choice.durationType === "CUSTOM" && (
          <div className="flex items-center gap-3">
            <Stepper
              label="복용 일수"
              value={choice.customDays}
              min={CUSTOM_DAYS_MIN}
              max={CUSTOM_DAYS_MAX}
              format={(value) => `${value}일`}
              onChange={(value) => updateChoice({ customDays: value })}
            />
            <span className="text-sm text-sub">오늘부터 세요 (최대 {CUSTOM_DAYS_MAX}일)</span>
          </div>
        )}

        <AlarmPreviewCard
          targetUserId={targetUserId}
          schedules={schedules}
          durationType={choice.durationType}
          customDays={choice.customDays}
          firstDoseSlot={isRx ? choice.firstDoseSlot : null}
        />

        {mealTimes && (
          <p className="m-0 text-sm text-sub">
            내 시간: 아침 {mealTimes.breakfastTime} · 점심 {mealTimes.lunchTime} · 저녁{" "}
            {mealTimes.dinnerTime} · 취침 {mealTimes.bedTime} (설정에서 바꿀 수 있어요)
          </p>
        )}

        {saveError && (
          <Note tone="red" icon="warn" title="저장하지 못했어요">
            {saveError} 고른 내용은 그대로 있어요. 다시 시도해 주세요.
          </Note>
        )}
      </ScreenBody>
      <ScreenFooter>
        {blockReason && (
          <span role="status" className="text-center text-[15px] text-danger-d">
            {blockReason}
          </span>
        )}
        <Button
          fullWidth
          disabled={Boolean(blockReason) || registerMutation.isPending}
          onClick={handleSave}
        >
          {registerMutation.isPending ? "저장하는 중이에요" : "저장하기"}
        </Button>
      </ScreenFooter>
    </>
  );
}
