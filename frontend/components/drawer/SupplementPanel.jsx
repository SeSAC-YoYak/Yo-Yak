"use client";

import { useQuery } from "@tanstack/react-query";
import Card from "@/components/common/Card";
import Note from "@/components/common/Note";
import ProgressBar from "@/components/common/ProgressBar";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import CheckNote from "@/components/meds/CheckNote";
import SourceTags from "@/components/meds/SourceTags";
import { getSupplementSummary } from "@/lib/api/drawerApi";

const LIMIT_LABELS = { KDRI_UL: "상한", REFERENCE_MAX: "기준" };

function formatAmount(amount, unit) {
  return `${Number(amount).toLocaleString("ko-KR")}${unit ?? ""}`;
}

/**
 * 약 서랍 영양제 탭: 하루 성분 합계 vs 기준량, 약 주의, 원재료 알레르기 (DRW-03 ← SUP-01)
 * 근거가 없으면 "확인된 정보가 없어요". 요약이 실패해도 영양제 목록은 보여준다.
 * 영양제 등록은 화면만이라 실제로는 목록이 비어 있을 수 있다.
 */
export default function SupplementPanel({ supplements }) {
  const hasSupplements = supplements.length > 0;
  const summaryQuery = useQuery({
    queryKey: ["supplementSummary"],
    queryFn: getSupplementSummary,
    enabled: hasSupplements,
    retry: false,
  });

  if (!hasSupplements) {
    return (
      <Card className="items-center py-6 text-center">
        <b className="text-base">등록한 영양제가 없어요</b>
        <p className="m-0 text-sub">영양제 사진 등록은 화면만 있는 기능이에요.</p>
      </Card>
    );
  }

  const summary = summaryQuery.data;

  return (
    <>
      {summaryQuery.isPending && <LoadingState message="영양제 성분을 확인하고 있어요" />}
      {summaryQuery.isError && (
        <ErrorState message={summaryQuery.error.message} onRetry={() => summaryQuery.refetch()} />
      )}
      {summary && (
        <>
          <Card>
            <h2 className="m-0 text-[15px] font-bold text-ink2">하루 성분 합계</h2>
            {summary.nutrientTotals.length === 0 && (
              <p className="m-0 text-sub">여러 영양제에 겹치거나 기준을 넘는 성분이 없어요.</p>
            )}
            {summary.nutrientTotals.map((nutrient) => (
              <div key={nutrient.nutrientName} className="flex flex-col gap-1">
                <div className="flex justify-between gap-3 text-[15px]">
                  <span className="text-sub">{nutrient.nutrientName}</span>
                  <b className="text-right">
                    {formatAmount(nutrient.totalAmount, nutrient.unit)}
                    {nutrient.limitValue
                      ? ` / ${LIMIT_LABELS[nutrient.limitType] ?? "기준"} ${formatAmount(
                          nutrient.limitValue,
                          nutrient.unit,
                        )}`
                      : ""}
                  </b>
                </div>
                {nutrient.limitValue ? (
                  <ProgressBar
                    value={nutrient.totalAmount}
                    max={nutrient.limitValue}
                    tone={nutrient.isOver ? "red" : "green"}
                    label={`${nutrient.nutrientName} 합계`}
                  />
                ) : null}
                <span className={`text-sm ${nutrient.isOver ? "text-danger-d" : "text-sub"}`}>
                  {nutrient.statusText}
                  {nutrient.limitSource ? ` · ${nutrient.limitSource}` : ""}
                </span>
              </div>
            ))}
          </Card>

          {summary.drugCautions.length ? (
            summary.drugCautions.map((caution, index) => (
              <CheckNote
                key={`${caution.medicationId}-${index}`}
                tone="orange"
                title={`약 주의 · ${caution.productName}`}
                footer={<SourceTags sources={[caution.sourceName]} />}
              >
                주의사항 &apos;{caution.cautionText}&apos; ↔{" "}
                {caution.matchedDrugs.map((drug) => drug.itemName).join(", ")}
                {caution.drugClassName ? `(${caution.drugClassName})` : ""}. {caution.message}
              </CheckNote>
            ))
          ) : (
            <CheckNote tone="green" title="약 주의">
              확인된 정보가 없어요
            </CheckNote>
          )}

          {summary.rawMaterialAllergies.length ? (
            summary.rawMaterialAllergies.map((allergy, index) => (
              <CheckNote
                key={`${allergy.medicationId}-${index}`}
                tone="orange"
                title={`원재료 알레르기 · ${allergy.productName}`}
              >
                {allergy.message}
              </CheckNote>
            ))
          ) : (
            <CheckNote tone="green" title="원재료 알레르기">
              확인된 정보가 없어요
            </CheckNote>
          )}

          {summary.unparsedProducts.length > 0 && (
            <Note tone="gray" icon="info">
              함량을 읽지 못해 합계에서 뺀 제품:{" "}
              {summary.unparsedProducts.map((product) => product.productName).join(", ")}
            </Note>
          )}
          {summary.notice && <p className="m-0 text-sm text-sub">{summary.notice}</p>}
        </>
      )}

      <Card variant="list">
        {supplements.map((supplement) => (
          <div
            key={supplement.medicationId}
            className="flex flex-col gap-0.5 border-b border-[#eef0ec] py-3 last:border-b-0"
          >
            <span className="flex flex-wrap items-center gap-1.5">
              <b className="text-base">{supplement.displayName}</b>
              {supplement.isRegisteredByGuardian && <Tag tone="blue">보호자 등록</Tag>}
            </span>
            {supplement.doseText && <span className="text-sm text-sub">{supplement.doseText}</span>}
          </div>
        ))}
      </Card>
    </>
  );
}
