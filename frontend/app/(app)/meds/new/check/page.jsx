"use client";

import { Suspense } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import ScreenHeader from "@/components/common/ScreenHeader";
import { AccessDeniedState, EmptyState, LoadingState } from "@/components/common/ScreenState";
import TextButton from "@/components/common/TextButton";
import { useToast } from "@/components/common/Toast";
import CheckNote from "@/components/meds/CheckNote";
import DraftGate from "@/components/meds/DraftGate";
import ProxyBanner from "@/components/meds/ProxyBanner";
import RestartGate from "@/components/meds/RestartGate";
import SourceTags from "@/components/meds/SourceTags";
import { checkSafety } from "@/lib/api/registrationApi";
import { STEPS, getCandidateItemSeqs, normalizeEnvelope } from "@/lib/meds/draftJson";
import { SAFETY_WARNING_LABELS, SAFETY_WARNING_ORDER } from "@/lib/meds/medsFormat";
import { buildSafetyKey, saveSafetyCheck } from "@/lib/meds/regSession";
import { formatPatientLabel, usePatientName } from "@/lib/meds/usePatientName";
import { useRegContext } from "@/lib/meds/useRegContext";
import {
  useDeleteDraft,
  useRegistrationDraft,
  useSaveDraft,
} from "@/lib/meds/useRegistrationDraft";

// 주소: /meds/new/check (지난 약 다시 먹기: /meds/new/check?restartId=31)
export default function SafetyCheckPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <SafetyCheck />
    </Suspense>
  );
}

const TITLE = "등록 전 확인";

function SafetyCheck() {
  const context = useRegContext();
  const restartId = context.searchParams.get("restartId");
  const draftQuery = useRegistrationDraft(context.targetUserId, { enabled: !restartId });

  if (restartId) {
    return (
      <RestartGate title={TITLE} restartId={restartId}>
        {(source) => <SafetyCheckView source={source} context={context} restartId={restartId} />}
      </RestartGate>
    );
  }

  return (
    <DraftGate title={TITLE} draftQuery={draftQuery} buildUrl={context.buildUrl}>
      {(draft) => (
        <SafetyCheckView
          source={{
            draftSource: draft.draftSource,
            envelope:
              draft.draftSource === "ENVELOPE"
                ? normalizeEnvelope(draft.draftJson?.envelope)
                : null,
            search: draft.draftJson?.search ?? null,
            draft,
          }}
          context={context}
        />
      )}
    </DraftGate>
  );
}

const UNCHECKED_REASONS = {
  DRUG_NOT_FOUND: "의약품 정보에서 찾지 못했어요",
  NO_INGREDIENT_DATA: "성분 정보가 없어 일부만 확인했어요",
};

function sortWarnings(warnings) {
  return [...warnings].sort(
    (a, b) =>
      SAFETY_WARNING_ORDER.indexOf(a.warningType) - SAFETY_WARNING_ORDER.indexOf(b.warningType),
  );
}

/**
 * SCR-015 등록 전 확인 (REG-07 → SAF-01)
 * 빨강: 병용금기·같은 성분 / 주황: 알레르기·질환·연령·노인·임부·수유 / 초록: 해당 없음
 * 확인 API가 실패하거나 확인하지 못한 약이 있으면 토큰이 없어 다음으로 갈 수 없다 (12/9, 12/11 결정).
 * 경고가 있어도 [확인했어요]를 누르면 등록할 수 있다.
 */
function SafetyCheckView({ source, context, restartId }) {
  const router = useRouter();
  const showToast = useToast();
  const { targetUserId, isProxy, buildUrl } = context;
  const patientName = usePatientName(isProxy);
  const saveMutation = useSaveDraft(targetUserId);
  const deleteMutation = useDeleteDraft(targetUserId);
  const itemSeqs = getCandidateItemSeqs(source);

  const checkQuery = useQuery({
    queryKey: ["safetyCheck", targetUserId ?? "self", [...itemSeqs].sort().join(",")],
    queryFn: () => checkSafety({ targetUserId, candidateItemSeqs: itemSeqs }),
    enabled: itemSeqs.length > 0,
    retry: false,
    // 결과는 저장하지 않고 들어올 때마다 다시 확인한다 (바뀐 건강 정보 반영)
    gcTime: 0,
    refetchOnWindowFocus: false,
  });

  const data = checkQuery.data;
  const results = data?.results ?? [];
  const uncheckedItems = data?.uncheckedItems ?? [];
  const warningCount = results.reduce((sum, result) => sum + result.warnings.length, 0);
  const canProceed = Boolean(data?.safetyCheckToken) && uncheckedItems.length === 0;
  const isMultiple = results.length > 1;
  const nameOf = (itemSeq) =>
    results.find((result) => result.itemSeq === itemSeq)?.itemName ?? itemSeq;

  const handleNext = () => {
    saveSafetyCheck({
      key: buildSafetyKey(targetUserId, itemSeqs),
      safetyCheckToken: data.safetyCheckToken,
      tokenExpiresAt: data.tokenExpiresAt,
      warningCount,
    });
    if (restartId) {
      router.push(buildUrl("/meds/new/schedule", { restartId }));
      return;
    }
    const { draft } = source;
    saveMutation.mutate(
      { draftSource: draft.draftSource, currentStep: STEPS.SCHEDULE, draftJson: draft.draftJson },
      {
        onSuccess: () => router.push(buildUrl("/meds/new/schedule")),
        onError: (error) => showToast(error.message),
      },
    );
  };

  const handleSkip = () => {
    const finish = () => {
      showToast("등록하지 않았어요");
      router.replace(restartId ? "/drawer" : buildUrl("/meds/new"));
    };
    // 등록하지 않기로 했으니 작성 중 내용도 지운다 (SCR-010에서 다시 묻지 않게)
    if (!restartId && source.draft?.draftId) {
      deleteMutation.mutate(source.draft.draftId, { onSettled: finish });
      return;
    }
    finish();
  };

  if (!itemSeqs.length) {
    return (
      <>
        <ScreenHeader hasBack title={TITLE} />
        <ScreenBody>
          <EmptyState
            title="확인할 약이 없어요"
            description="약을 먼저 골라 주세요."
            action={
              <Button fullWidth onClick={() => router.replace(buildUrl("/meds/new"))}>
                약 추가하기
              </Button>
            }
          />
        </ScreenBody>
      </>
    );
  }

  if (checkQuery.error?.errorCode === "GUARDIAN_NOT_CONNECTED") {
    return (
      <>
        <ScreenHeader hasBack title={TITLE} />
        <ScreenBody>
          <AccessDeniedState description="연결된 가족의 약만 대신 등록할 수 있어요." />
        </ScreenBody>
      </>
    );
  }

  const title = !data
    ? TITLE
    : uncheckedItems.length
      ? "안전 확인을 하지 못한 약이 있어요"
      : warningCount
        ? `확인할 점이 ${warningCount}개 있어요`
        : "확인할 점이 없어요";

  return (
    <>
      <ScreenHeader hasBack title={TITLE} />
      <ScreenBody>
        <ProxyBanner isProxy={isProxy} />

        {checkQuery.isPending && (
          <LoadingState message="지금 드시는 약·건강 정보와 함께 확인하고 있어요" />
        )}

        {checkQuery.isError && (
          <>
            <h1 className="m-0 text-[23px] leading-[1.38] font-bold">지금은 확인하지 못했어요</h1>
            <Note tone="red" icon="warn" title="다시 시도해 주세요">
              등록 전 확인을 마쳐야 등록할 수 있어요.
              <Button
                variant="dangerOutline"
                size="sm"
                className="mt-2 w-full"
                disabled={checkQuery.isFetching}
                onClick={() => checkQuery.refetch()}
              >
                {checkQuery.isFetching ? "확인하는 중이에요" : "다시 시도"}
              </Button>
            </Note>
          </>
        )}

        {data && (
          <>
            <h1 className="m-0 text-[23px] leading-[1.38] font-bold">{title}</h1>
            <p className="m-0 text-sub">
              {isProxy
                ? `${formatPatientLabel(patientName)}이 드시는 약과 건강 정보 기준으로 확인했어요.`
                : "지금 드시는 약과 건강 정보 기준으로 확인했어요."}
            </p>

            <div className="flex flex-col gap-1.5">
              {uncheckedItems.map((item) => (
                <CheckNote
                  key={`unchecked-${item.itemSeq}`}
                  tone="red"
                  title="안전 확인을 하지 못했어요"
                >
                  {nameOf(item.itemSeq)} · {UNCHECKED_REASONS[item.reason] ?? "확인하지 못했어요"}
                </CheckNote>
              ))}

              {results.map((result) =>
                result.warnings.length ? (
                  sortWarnings(result.warnings).map((warning, index) => {
                    const meta = SAFETY_WARNING_LABELS[warning.warningType];
                    return (
                      <CheckNote
                        key={`${result.itemSeq}-${warning.warningType}-${index}`}
                        tone={meta?.tone ?? "orange"}
                        title={isMultiple ? `${result.itemName} · ${warning.title}` : warning.title}
                        footer={<SourceTags sources={[warning.evidence?.sourceName]} />}
                      >
                        {warning.message}
                      </CheckNote>
                    );
                  })
                ) : result.checked ? (
                  <CheckNote key={result.itemSeq} tone="green" title={result.itemName}>
                    확인할 점이 없어요
                  </CheckNote>
                ) : null,
              )}
            </div>

            {!canProceed && (
              <Note tone="red" icon="warn" title="등록할 수 없어요">
                안전 확인을 하지 못한 약이 있어 등록할 수 없어요. 약사에게 확인해 주세요.
              </Note>
            )}

            <p className="m-0 text-sm text-sub">
              {data.notice || "확인 결과는 참고 정보예요. 걱정되면 약사에게 확인해 주세요."}
            </p>
          </>
        )}
      </ScreenBody>
      <ScreenFooter>
        <Button fullWidth disabled={!canProceed || saveMutation.isPending} onClick={handleNext}>
          {saveMutation.isPending ? "저장하는 중이에요" : "확인했어요, 다음"}
        </Button>
        <TextButton disabled={deleteMutation.isPending} onClick={handleSkip}>
          등록하지 않을게요
        </TextButton>
      </ScreenFooter>
    </>
  );
}
