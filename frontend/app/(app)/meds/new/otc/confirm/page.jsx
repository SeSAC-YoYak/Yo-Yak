"use client";

import { Suspense, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card, { CardRow } from "@/components/common/Card";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import ScreenHeader from "@/components/common/ScreenHeader";
import {
  AccessDeniedState,
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import TextButton from "@/components/common/TextButton";
import { useToast } from "@/components/common/Toast";
import ProxyBanner from "@/components/meds/ProxyBanner";
import SourceTags from "@/components/meds/SourceTags";
import Stepper from "@/components/meds/Stepper";
import { getDrugForRegistration } from "@/lib/api/registrationApi";
import { STEPS, buildDraftJson } from "@/lib/meds/draftJson";
import { formatDose } from "@/lib/meds/medsFormat";
import { useRegContext } from "@/lib/meds/useRegContext";
import {
  useDraftAutosave,
  useRegistrationDraft,
  useSaveDraft,
} from "@/lib/meds/useRegistrationDraft";

// 주소: /meds/new/otc/confirm?itemSeq=200000004
export default function OtcConfirmPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <OtcConfirm />
    </Suspense>
  );
}

const TITLE = "일반의약품 확인";

function OtcConfirm() {
  const router = useRouter();
  const context = useRegContext();
  const { targetUserId, buildUrl, searchParams } = context;
  const itemSeq = searchParams.get("itemSeq");
  const draftQuery = useRegistrationDraft(targetUserId);
  const drugQuery = useQuery({
    queryKey: ["drugForRegistration", itemSeq, targetUserId],
    queryFn: () => getDrugForRegistration(itemSeq, targetUserId),
    enabled: Boolean(itemSeq),
    retry: false,
  });

  const goSearch = () => router.push(buildUrl("/meds/new/otc"));

  if (!itemSeq) {
    return (
      <>
        <ScreenHeader hasBack title={TITLE} />
        <ScreenBody>
          <EmptyState
            icon="search"
            title="고른 약이 없어요"
            description="이름으로 검색해서 약을 골라 주세요."
            action={
              <Button fullWidth onClick={goSearch}>
                이름으로 검색
              </Button>
            }
          />
        </ScreenBody>
      </>
    );
  }

  if (drugQuery.isPending || draftQuery.isPending) {
    return (
      <>
        <ScreenHeader hasBack title={TITLE} />
        <LoadingState />
      </>
    );
  }

  if (drugQuery.isError) {
    const { errorCode, message } = drugQuery.error;
    return (
      <>
        <ScreenHeader hasBack title={TITLE} />
        <ScreenBody>
          {errorCode === "GUARDIAN_NOT_CONNECTED" && (
            <AccessDeniedState description="연결된 가족의 약만 대신 등록할 수 있어요." />
          )}
          {errorCode === "DRUG_NOT_FOUND" && (
            <Card>
              <div className="flex items-center gap-2">
                <b className="flex-1 text-base">의약품 정보에서 찾지 못했어요</b>
                <Tag tone="orange">확인 필요</Tag>
              </div>
              <p className="m-0 text-sub">{message}</p>
              <Button variant="secondary" size="sm" fullWidth onClick={goSearch}>
                다른 약 찾기
              </Button>
            </Card>
          )}
          {!["GUARDIAN_NOT_CONNECTED", "DRUG_NOT_FOUND"].includes(errorCode) && (
            <ErrorState message={message} onRetry={() => drugQuery.refetch()} />
          )}
        </ScreenBody>
      </>
    );
  }

  return (
    <OtcConfirmEditor
      key={itemSeq}
      drug={drugQuery.data}
      draft={draftQuery.data ?? null}
      context={context}
      onSearchAgain={goSearch}
    />
  );
}

// 품목명 함량을 먼저 보여 준다. 염 기준 함량은 품목명 함량과 다를 수 있다 (REG-06, 12/23)
function formatIngredient({ ingredientName, itemNameAmount, activeAmount, saltAmount, unit }) {
  const amount = itemNameAmount ?? activeAmount ?? saltAmount;
  return amount ? `${ingredientName} ${amount}${unit ?? ""}` : ingredientName;
}

function getLimitState(limit, doseAmount, dailyFrequency) {
  if (!limit) {
    return "UNAVAILABLE";
  }
  const isDoseOver = doseAmount > limit.doseMax;
  const isFrequencyOver = dailyFrequency > limit.freqMax;
  // 하루 최대 용량은 단위가 1회 용량과 같을 때만 곱해서 비교한다
  const isDailyOver =
    limit.dailyMax &&
    (!limit.dailyMaxUnit || limit.dailyMaxUnit === limit.doseUnit) &&
    doseAmount * dailyFrequency > limit.dailyMax;
  return isDoseOver || isFrequencyOver || isDailyOver ? "OVER" : "OK";
}

/**
 * SCR-014 일반의약품 확인 (REG-06)
 * 허가 용법 범위 안에서 1회 용량·하루 횟수를 고른다. 앱은 용량을 정해주지 않으므로 허가 범위의 최솟값에서 시작한다.
 * 범위를 넘으면 막고, 허가 용법을 확인하지 못한 약(dosageLimit null)은 등록할 수 없다 (12/9 결정).
 */
function OtcConfirmEditor({ drug, draft, context, onSearchAgain }) {
  const router = useRouter();
  const showToast = useToast();
  const { targetUserId, isProxy, buildUrl } = context;
  const saveMutation = useSaveDraft(targetUserId);
  const limit = drug.dosageLimit;

  const saved =
    draft?.draftSource === "SEARCH" && draft.draftJson?.search?.itemSeq === drug.itemSeq
      ? draft.draftJson
      : null;
  const doseStep = limit && limit.doseMin < 1 ? 0.5 : 1;
  const [doseAmount, setDoseAmount] = useState(
    saved?.search?.doseAmount ?? limit?.doseMin ?? doseStep,
  );
  const [dailyFrequency, setDailyFrequency] = useState(
    saved?.search?.dailyFrequency ?? limit?.freqMin ?? 1,
  );

  const limitState = getLimitState(limit, doseAmount, dailyFrequency);
  const doseUnit = limit?.doseUnit ?? "";
  const savedSchedule = saved?.schedule ?? null;
  const draftJson = useMemo(
    () =>
      buildDraftJson({
        search: {
          itemSeq: drug.itemSeq,
          itemName: drug.itemName,
          doseAmount,
          doseUnit,
          dailyFrequency,
        },
        schedule: savedSchedule,
      }),
    [drug.itemSeq, drug.itemName, doseAmount, doseUnit, dailyFrequency, savedSchedule],
  );
  const stopAutosave = useDraftAutosave(
    saveMutation.mutate,
    { draftSource: "SEARCH", currentStep: STEPS.OTC_CONFIRM, draftJson },
    { enabled: limitState !== "UNAVAILABLE" },
  );

  const handleNext = () => {
    stopAutosave();
    saveMutation.mutate(
      { draftSource: "SEARCH", currentStep: STEPS.CHECK, draftJson },
      {
        onSuccess: () => router.push(buildUrl("/meds/new/check")),
        onError: (error) => showToast(error.message),
      },
    );
  };

  const ingredientText = (drug.ingredients ?? []).map(formatIngredient).join(", ");

  return (
    <>
      <ScreenHeader hasBack title={TITLE} />
      <ScreenBody>
        <ProxyBanner isProxy={isProxy} />
        <h1 className="m-0 text-[23px] leading-[1.38] font-bold">이 약이 맞나요?</h1>
        <Card>
          <Tag>이름 검색으로 등록</Tag>
          <b className="text-lg break-keep">{drug.itemName}</b>
          {ingredientText && <p className="m-0 text-[15px] text-sub">성분 · {ingredientText}</p>}
          <div className="flex flex-col gap-1 rounded-xl bg-muted px-3 py-2.5 text-[15px] text-ink2">
            <b>허가 용법 (참고)</b>
            <span>{drug.usageText || "확인된 정보가 없어요."}</span>
            <SourceTags sources={[drug.usageSourceName]} />
          </div>
        </Card>

        {limit ? (
          <Card variant="list">
            <CardRow>
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="font-bold">1회 용량</span>
                <span className="text-sm text-sub">
                  허가 범위: 1회 {formatDose(limit.doseMin, doseUnit)}~
                  {formatDose(limit.doseMax, doseUnit)}
                </span>
              </div>
              <Stepper
                label="1회 용량"
                value={doseAmount}
                min={limit.doseMin}
                max={limit.doseMax + doseStep}
                step={doseStep}
                format={(value) => formatDose(value, doseUnit)}
                onChange={setDoseAmount}
              />
            </CardRow>
            <CardRow>
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="font-bold">하루 횟수</span>
                <span className="text-sm text-sub">
                  허가 범위: 하루 {limit.freqMin}~{limit.freqMax}번
                  {limit.dailyMax
                    ? ` · 하루 최대 ${formatDose(limit.dailyMax, limit.dailyMaxUnit ?? doseUnit)}`
                    : ""}
                </span>
              </div>
              <Stepper
                label="하루 횟수"
                value={dailyFrequency}
                min={1}
                max={limit.freqMax + 1}
                format={(value) => `${value}번`}
                onChange={setDailyFrequency}
              />
            </CardRow>
          </Card>
        ) : (
          <Note tone="red" icon="warn" title="등록할 수 없어요">
            허가 용법을 확인하지 못해 등록할 수 없어요. 약사에게 확인해 주세요.
          </Note>
        )}

        {limitState === "OVER" && (
          <Note tone="red" icon="warn">
            허가된 용법을 넘었어요. 약사에게 먼저 확인해 주세요.
          </Note>
        )}

        <p className="m-0 text-sm text-sub">
          앱은 용량을 정해주지 않고 허가 정보만 보여드려요. 언제, 얼마 동안 먹을지는 다음 단계에서
          정해요.
        </p>
      </ScreenBody>
      <ScreenFooter>
        <Button
          fullWidth
          disabled={limitState !== "OK" || saveMutation.isPending}
          onClick={handleNext}
        >
          {saveMutation.isPending ? "저장하는 중이에요" : "맞아요, 다음"}
        </Button>
        <TextButton onClick={onSearchAgain}>다른 약이에요</TextButton>
      </ScreenFooter>
    </>
  );
}
