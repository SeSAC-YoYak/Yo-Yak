"use client";

import { Suspense } from "react";
import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import Card, { CardRow } from "@/components/common/Card";
import CheckCircle from "@/components/common/CheckCircle";
import Icon from "@/components/common/Icon";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import { LoadingState } from "@/components/common/ScreenState";
import TextButton from "@/components/common/TextButton";
import CheckNote from "@/components/meds/CheckNote";
import { SLOT_LABELS, formatMonthDay, formatTime } from "@/lib/format";
import { useLastRegistration } from "@/lib/meds/regSession";
import { formatPatientLabel, usePatientName } from "@/lib/meds/usePatientName";
import { useRegContext } from "@/lib/meds/useRegContext";

export default function DonePage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <Done />
    </Suspense>
  );
}

/**
 * SCR-017 등록 완료
 * 등록한 약·알림·기간, 안전 확인 요약을 보여주고 들어온 곳(오늘·서랍·보호자)으로 보낸다.
 * 내용은 저장 직후 이 탭에만 남긴 요약이다. 새로 고침 등으로 요약이 없으면 버튼만 보여준다.
 */
function Done() {
  const router = useRouter();
  const { isProxy, from, buildUrl } = useRegContext();
  const summary = useLastRegistration();
  const isProxyDone = isProxy || Boolean(summary?.isProxyRegistration);
  const patientName = usePatientName(isProxyDone);
  const patientLabel = formatPatientLabel(patientName);

  const title = isProxyDone ? `${patientLabel} 약을 등록했어요` : "등록했어요";
  const subtitle = isProxyDone
    ? `${patientLabel} 계정에 저장돼 오늘 일정에 바로 들어갔어요.`
    : summary?.isAsNeeded
      ? "알림 없이 약 서랍에 넣었어요."
      : "오늘의 복약에 넣었어요.";

  const warningCount = summary?.warningCount ?? 0;

  return (
    <>
      <ScreenBody className="pt-11">
        <span className="grid size-14 place-items-center rounded-full bg-pri text-white">
          <Icon name="check" size={28} />
        </span>
        <h1 className="m-0 text-[23px] leading-[1.38] font-bold">{title}</h1>
        <p className="m-0 text-sub">{subtitle}</p>

        {summary?.items?.length > 0 && (
          <Card variant="list">
            {summary.prescriptionName && (
              <CardRow>
                <b className="text-base">{summary.prescriptionName}</b>
              </CardRow>
            )}
            {summary.items.map((item, index) => (
              <CardRow key={`${item.name}-${index}`} className="items-start">
                <CheckCircle state="done" />
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="font-bold break-keep">{item.name}</span>
                  <span className="text-sm text-sub">
                    {summary.isAsNeeded
                      ? "알림 없음 · 필요할 때만"
                      : item.timingText || "알림 없음"}
                  </span>
                  {!summary.isAsNeeded && summary.periodText && (
                    <span className="text-sm text-sub">
                      {summary.periodText}
                      {summary.firstDoseSlot
                        ? ` · 첫 알림 ${SLOT_LABELS[summary.firstDoseSlot]}`
                        : ""}
                    </span>
                  )}
                </div>
              </CardRow>
            ))}
          </Card>
        )}

        {summary && !summary.isAsNeeded && summary.firstAlarmAt && (
          <p className="m-0 text-[15px] text-ink2">
            첫 알림: {formatMonthDay(summary.firstAlarmAt)} {formatTime(summary.firstAlarmAt)}
          </p>
        )}

        {summary && (
          <CheckNote tone="gray" title="등록 전 확인">
            {warningCount
              ? `확인할 점 ${warningCount}개를 보고 등록했어요.`
              : "확인할 점이 없었어요."}
          </CheckNote>
        )}

        {!summary?.isAsNeeded && (
          <Note tone="green" icon="bell">
            답이 없으면 15분 뒤 다시 알려드려요. 같은 시간대 약은 알림 하나로 묶어요.
          </Note>
        )}
      </ScreenBody>
      <ScreenFooter>
        {isProxyDone ? (
          <>
            <Button fullWidth onClick={() => router.replace("/guardian")}>
              {patientLabel} 화면으로
            </Button>
            <p className="m-0 text-center text-sm text-sub">
              {patientLabel} 약 서랍에 &apos;보호자 등록&apos;이 표시돼요
            </p>
          </>
        ) : (
          <>
            {from === "drawer" ? (
              <Button fullWidth onClick={() => router.replace("/drawer")}>
                약 서랍 보기
              </Button>
            ) : (
              <Button fullWidth onClick={() => router.replace("/today")}>
                오늘의 복약 보기
              </Button>
            )}
            <TextButton onClick={() => router.replace(buildUrl("/meds/new"))}>
              약 하나 더 등록
            </TextButton>
          </>
        )}
      </ScreenFooter>
    </>
  );
}
