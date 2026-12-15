"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import Card from "@/components/common/Card";
import Note from "@/components/common/Note";
import ProgressBar from "@/components/common/ProgressBar";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { AccessDeniedState, ErrorState, LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import CheckNote from "@/components/meds/CheckNote";
import SourceTags from "@/components/meds/SourceTags";
import { getMedicationDetail } from "@/lib/api/drawerApi";
import {
  CHANNEL_LABELS,
  MEDICATION_TYPE_LABELS,
  formatYmdDot,
  formatYmdShort,
  getElapsedRatio,
} from "@/lib/meds/medsFormat";

// 주소: /drawer/detail?id=31 (정적 배포라 /drawer/{medId} 대신 쿼리를 쓴다)
export default function MedicationDetailPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <MedicationDetail />
    </Suspense>
  );
}

const TITLE = "약 정보";
const NO_INFO = "확인된 정보가 없어요";

// SAF-02 warningType → 함께 먹는 약 결과 표시
const WITH_OTHER_LABELS = {
  CONTRAINDICATION: { label: "병용금기", tone: "red" },
  DUPLICATE_INGREDIENT: { label: "같은 성분", tone: "red" },
  ALCOHOL: { label: "술과 함께 주의", tone: "orange" },
};

/**
 * SCR-041 약 상세 (DRW-02)
 * 구분·처방 이름 태그, 약 이름, 등록 경로·조제일·일수, 복용법, 남은 기간,
 * 효능·알아둘 점(출처), 음주 주의, 함께 먹는 약 확인 결과.
 * 약봉투 사진은 저장하지 않으므로 보여주지 않는다.
 */
function MedicationDetail() {
  const searchParams = useSearchParams();
  const medicationId = searchParams.get("id");
  const detailQuery = useQuery({
    queryKey: ["medicationDetail", medicationId],
    queryFn: () => getMedicationDetail(medicationId),
    enabled: Boolean(medicationId),
    retry: false,
  });

  if (!medicationId) {
    return (
      <>
        <ScreenHeader hasBack title={TITLE} />
        <ScreenBody>
          <ErrorState message="약 정보를 찾을 수 없습니다." />
        </ScreenBody>
      </>
    );
  }

  if (detailQuery.isPending) {
    return (
      <>
        <ScreenHeader hasBack title={TITLE} />
        <LoadingState />
      </>
    );
  }

  if (detailQuery.isError) {
    const { errorCode, message } = detailQuery.error;
    return (
      <>
        <ScreenHeader hasBack title={TITLE} />
        <ScreenBody>
          {errorCode === "FORBIDDEN" ? (
            <AccessDeniedState />
          ) : (
            <ErrorState
              message={message}
              onRetry={
                errorCode === "MEDICATION_NOT_FOUND" ? undefined : () => detailQuery.refetch()
              }
            />
          )}
        </ScreenBody>
      </>
    );
  }

  const detail = detailQuery.data;
  const ratio = getElapsedRatio(detail.remainingDays, detail.totalDays);
  const sourceLine = [
    detail.isRegisteredByGuardian ? "보호자가 대신 등록" : null,
    CHANNEL_LABELS[detail.registrationChannel],
    detail.dispensedDate ? `${formatYmdDot(detail.dispensedDate)} 조제` : null,
    detail.totalDays ? `${detail.totalDays}일분` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const remainingText =
    detail.remainingDays !== null && detail.remainingDays !== undefined
      ? `${detail.remainingDays > 0 ? `D-${detail.remainingDays}` : "오늘까지"}${
          detail.endDate ? ` · ${formatYmdShort(detail.endDate)}까지` : ""
        }`
      : detail.endDate
        ? `${formatYmdShort(detail.endDate)}까지`
        : "종료일 없음";

  return (
    <>
      <ScreenHeader hasBack title={TITLE} />
      <ScreenBody>
        <div className="flex flex-col gap-1.5">
          <div className="flex flex-wrap gap-1.5">
            <Tag tone="green">{MEDICATION_TYPE_LABELS[detail.medicationType] ?? "약"}</Tag>
            {detail.prescriptionName && <Tag>{detail.prescriptionName}</Tag>}
            {detail.isRegisteredByGuardian && <Tag tone="blue">보호자 등록</Tag>}
          </div>
          <h1 className="m-0 text-[23px] leading-[1.38] font-bold break-keep">
            {detail.displayName}
          </h1>
          {sourceLine && <p className="m-0 text-sm text-sub">{sourceLine}</p>}
        </div>

        <Card>
          <div className="flex justify-between gap-3">
            <span className="text-sub">복용</span>
            <b className="text-right">{detail.doseText || "-"}</b>
          </div>
          <div className="flex justify-between gap-3">
            <span className="text-sub">남은 기간</span>
            <b className="text-right">{remainingText}</b>
          </div>
          {ratio !== null && (
            <ProgressBar value={Math.round(ratio * 100)} max={100} label="지난 기간" />
          )}
        </Card>

        <InfoCard title="효능" text={detail.info?.efficacy} sourceName={detail.info?.sourceName} />
        <InfoCard
          title="알아둘 점"
          text={detail.info?.caution}
          sourceName={detail.info?.sourceName}
        />

        {detail.alcoholCaution?.hasCaution ? (
          <CheckNote
            tone="orange"
            title="음주 주의"
            footer={<SourceTags sources={[detail.alcoholCaution.sourceName]} />}
          >
            {detail.alcoholCaution.sentence}
          </CheckNote>
        ) : (
          <CheckNote tone="green" title="음주 주의">
            {NO_INFO}
          </CheckNote>
        )}

        <WithOtherMedications items={detail.withOtherMedications} />

        <Note tone="gray" icon="info">
          약봉투 사진은 저장하지 않아서 보여드리지 않아요. 정보는 참고용이에요. 궁금한 점은 약사에게
          확인해 주세요.
        </Note>
      </ScreenBody>
    </>
  );
}

function InfoCard({ title, text, sourceName }) {
  return (
    <Card>
      <h2 className="m-0 text-[15px] font-bold text-ink2">{title}</h2>
      <p className="m-0 leading-relaxed">{text || NO_INFO}</p>
      {text && <SourceTags sources={[sourceName]} />}
    </Card>
  );
}

// DRW-02: null이면 AI 서버 실패, 빈 배열이면 "확인된 정보가 없어요"
function WithOtherMedications({ items }) {
  if (items === null || items === undefined) {
    return (
      <CheckNote tone="gray" title="함께 먹는 약">
        지금은 확인하지 못했어요. 잠시 후 다시 시도해 주세요.
      </CheckNote>
    );
  }
  if (!items.length) {
    return (
      <CheckNote tone="green" title="함께 먹는 약">
        {NO_INFO}
      </CheckNote>
    );
  }
  return items.map((item, index) => {
    const meta = WITH_OTHER_LABELS[item.warningType] ?? { label: "함께 먹는 약", tone: "orange" };
    return (
      <CheckNote
        key={`${item.warningType}-${item.relatedMedicationId}-${index}`}
        tone={meta.tone}
        title={`${meta.label} · ${item.relatedName}`}
      >
        {item.detail ? `${item.detail} · 약사에게 확인하세요.` : "약사에게 확인하세요."}
      </CheckNote>
    );
  });
}
