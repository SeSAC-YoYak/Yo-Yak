"use client";

import { Suspense, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import ConfirmModal from "@/components/common/ConfirmModal";
import Icon from "@/components/common/Icon";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import ScreenHeader from "@/components/common/ScreenHeader";
import { LoadingState } from "@/components/common/ScreenState";
import TextButton from "@/components/common/TextButton";
import TextField from "@/components/common/TextField";
import { useToast } from "@/components/common/Toast";
import AlarmPreviewCard from "@/components/meds/AlarmPreviewCard";
import DraftGate from "@/components/meds/DraftGate";
import DrugSearchPanel from "@/components/meds/DrugSearchPanel";
import EnvelopeMedCard from "@/components/meds/EnvelopeMedCard";
import ProxyBanner from "@/components/meds/ProxyBanner";
import {
  STEPS,
  buildDraftJson,
  createTempId,
  defaultTimings,
  getEnvelopeBlockReason,
  normalizeEnvelope,
  uniqueSchedules,
} from "@/lib/meds/draftJson";
import { formatYmdDot } from "@/lib/meds/medsFormat";
import { useRegContext } from "@/lib/meds/useRegContext";
import {
  useDeleteDraft,
  useDraftAutosave,
  useRegistrationDraft,
  useSaveDraft,
} from "@/lib/meds/useRegistrationDraft";

// 처방 이름 길이 (입력 칸 제한, 화면용)
const PRESCRIPTION_NAME_MAX = 30;

export default function RxConfirmPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <RxConfirm />
    </Suspense>
  );
}

function RxConfirm() {
  const context = useRegContext();
  const draftQuery = useRegistrationDraft(context.targetUserId);
  return (
    <DraftGate
      title="약봉투 확인"
      draftQuery={draftQuery}
      sources={["ENVELOPE"]}
      buildUrl={context.buildUrl}
    >
      {(draft) => (
        <RxConfirmEditor key={draft.draftId ?? "draft"} draft={draft} context={context} />
      )}
    </DraftGate>
  );
}

/**
 * SCR-012 약봉투 확인
 * 인식 결과를 확인·수정하고 처방 이름을 정한다. 바꿀 때마다 작성 중 등록으로 저장(REG-03 디바운스).
 * '이름 고침'을 확인하지 않았거나 '확인 필요' 약이 남아 있으면 다음으로 갈 수 없다.
 * 병원명은 저장하지 않는다 (인식 결과에 병원명 칸이 없다).
 */
function RxConfirmEditor({ draft, context }) {
  const router = useRouter();
  const showToast = useToast();
  const { targetUserId, isProxy, buildUrl } = context;
  const saveMutation = useSaveDraft(targetUserId);
  const deleteMutation = useDeleteDraft(targetUserId);

  const [envelope, setEnvelope] = useState(() => normalizeEnvelope(draft.draftJson?.envelope));
  const [isAdding, setIsAdding] = useState(false);
  const [isCancelOpen, setIsCancelOpen] = useState(false);

  const savedSchedule = draft.draftJson?.schedule ?? null;
  const draftJson = useMemo(
    () => buildDraftJson({ envelope, schedule: savedSchedule }),
    [envelope, savedSchedule],
  );
  const stopAutosave = useDraftAutosave(saveMutation.mutate, {
    draftSource: "ENVELOPE",
    currentStep: STEPS.RX_CONFIRM,
    draftJson,
  });

  const blockReason = getEnvelopeBlockReason(envelope);
  const maxDays = Math.max(0, ...envelope.medications.map((med) => med.totalDays ?? 0)) || null;
  const previewSchedules = uniqueSchedules(envelope.medications.flatMap((med) => med.timings));

  const updateMedication = (tempId, nextMed) => {
    setEnvelope((prev) => ({
      ...prev,
      medications: prev.medications.map((med) => (med.tempId === tempId ? nextMed : med)),
    }));
  };

  const removeMedication = (tempId) => {
    setEnvelope((prev) => ({
      ...prev,
      medications: prev.medications.filter((med) => med.tempId !== tempId),
    }));
  };

  const handleAddMedication = (item) => {
    setEnvelope((prev) => {
      // 빠진 약은 같은 약봉투의 첫 약 값으로 채워 두고, 사용자가 칸을 눌러 고친다
      const base = prev.medications[0];
      const dailyFrequency = base?.dailyFrequency ?? 1;
      return {
        ...prev,
        medications: [
          ...prev.medications,
          {
            tempId: createTempId(),
            recognizedName: null,
            nameStatus: "MATCHED",
            nameConfirmed: true,
            itemSeq: item.itemSeq,
            itemName: item.itemName,
            candidates: [],
            doseAmount: 1,
            doseUnit: base?.doseUnit ?? "정",
            dailyFrequency,
            totalDays: maxDays,
            timings: defaultTimings(dailyFrequency, base?.timings?.[0]),
          },
        ],
      };
    });
    setIsAdding(false);
    showToast(`${item.itemName}을(를) 추가했어요. 1회·하루·일수를 확인해 주세요`);
  };

  const handleNext = () => {
    if (blockReason) {
      return;
    }
    stopAutosave();
    saveMutation.mutate(
      { draftSource: "ENVELOPE", currentStep: STEPS.CHECK, draftJson },
      {
        onSuccess: () => router.push(buildUrl("/meds/new/check")),
        onError: (error) => showToast(error.message),
      },
    );
  };

  const handleCancelDraft = () => {
    const finish = () => {
      setIsCancelOpen(false);
      showToast("임시 저장한 내용을 지웠어요");
      router.replace(buildUrl("/meds/new"));
    };
    if (!draft.draftId) {
      finish();
      return;
    }
    deleteMutation.mutate(draft.draftId, {
      onSuccess: finish,
      onError: (error) => {
        if (error.errorCode === "DRAFT_NOT_FOUND") {
          finish();
          return;
        }
        setIsCancelOpen(false);
        showToast(error.message);
      },
    });
  };

  return (
    <>
      <ScreenHeader
        hasBack
        title="약봉투 확인"
        right={<TextButton onClick={() => setIsCancelOpen(true)}>임시 저장 취소</TextButton>}
      />
      <ScreenBody>
        <ProxyBanner isProxy={isProxy} />

        <Card className="flex-row items-center">
          <span className="grid size-[52px] flex-none place-items-center rounded-xl bg-[#e3e6e1] text-sub">
            <Icon name="doc" />
          </span>
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <b>약봉투 사진 1장</b>
            <span className="text-sm text-sub">
              {envelope.dispensedDate
                ? `조제일 ${formatYmdDot(envelope.dispensedDate)}`
                : "조제일을 읽지 못했어요"}{" "}
              · 병원명·환자 이름은 저장하지 않아요
            </span>
          </div>
          <TextButton onClick={() => router.push(buildUrl("/meds/new/rx"))}>다시 올리기</TextButton>
        </Card>

        <h1 className="m-0 text-[23px] leading-[1.38] font-bold">읽은 내용을 확인해 주세요</h1>
        <p className="m-0 text-sub">
          틀린 곳은 칸을 눌러서 고칠 수 있어요. 확인한 뒤에만 일정에 넣어요.
        </p>

        {/* 잘못 읽은 이름이 다른 약 이름과 같으면 '이름 고침' 없이 지나갈 수 있어서 항상 보여준다 (12/28 결정, policy.md 이름 보정) */}
        <Note tone="orange" icon="warn">
          사진에서 읽은 약 이름이 실제와 다를 수 있어요. 약봉투와 이름·용량을 비교해 주세요.
        </Note>

        {envelope.medications.map((med) => (
          <EnvelopeMedCard
            key={med.tempId}
            med={med}
            onChange={(nextMed) => updateMedication(med.tempId, nextMed)}
            onRemove={() => removeMedication(med.tempId)}
          />
        ))}

        {isAdding ? (
          <DrugSearchPanel
            title="빠진 약 추가"
            onSelect={handleAddMedication}
            onCancel={() => setIsAdding(false)}
          />
        ) : (
          <TextButton className="self-start px-0" onClick={() => setIsAdding(true)}>
            + 빠진 약 추가
          </TextButton>
        )}

        <Card>
          <h2 className="m-0 text-[15px] font-bold text-ink2">처방 이름 정하기</h2>
          <TextField
            id="prescription-name"
            label="처방 이름"
            isRequired
            value={envelope.prescriptionName}
            maxLength={PRESCRIPTION_NAME_MAX}
            placeholder="예: 감기약"
            onChange={(event) =>
              setEnvelope((prev) => ({ ...prev, prescriptionName: event.target.value }))
            }
            hint="같은 처방의 약은 이 이름으로 묶여서 체크리스트와 약 서랍에 보여요."
          />
          <TextField
            id="dispensed-date"
            label="조제일"
            type="date"
            value={envelope.dispensedDate ?? ""}
            onChange={(event) =>
              setEnvelope((prev) => ({ ...prev, dispensedDate: event.target.value || null }))
            }
          />
        </Card>

        {previewSchedules.length > 0 && (
          <AlarmPreviewCard
            targetUserId={targetUserId}
            schedules={previewSchedules}
            durationType={maxDays ? "CUSTOM" : "CONTINUOUS"}
            customDays={maxDays}
          />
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
          disabled={Boolean(blockReason) || saveMutation.isPending}
          onClick={handleNext}
        >
          {saveMutation.isPending ? "저장하는 중이에요" : "맞아요, 다음"}
        </Button>
      </ScreenFooter>

      <ConfirmModal
        isOpen={isCancelOpen}
        title="임시 저장을 취소할까요?"
        description="작성 중인 내용을 지우고 약 추가하기로 돌아가요."
        confirmLabel="임시 저장 취소"
        cancelLabel="계속 확인하기"
        tone="danger"
        isPending={deleteMutation.isPending}
        onConfirm={handleCancelDraft}
        onCancel={() => setIsCancelOpen(false)}
      />
    </>
  );
}
