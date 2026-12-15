import Card from "@/components/common/Card";
import CheckNote from "@/components/meds/CheckNote";

/**
 * 약 서랍 경고 요약 (DRW-01 warningSummary ← SAF-02)
 * 약 사이의 관계만 본다: 같은 성분, 술과 함께 주의, 병용금기.
 * AI 서버가 실패하면(warningUnavailable) 요약 자리에 "잠시 후 다시 시도해 주세요", 목록은 그대로.
 */
export default function WarningSummaryCard({ warningSummary, warningUnavailable }) {
  if (!warningUnavailable && !warningSummary) {
    return null;
  }

  return (
    <Card className="gap-1.5">
      <h2 className="m-0 text-[15px] font-bold text-ink2">경고 요약</h2>
      {warningUnavailable ? (
        <CheckNote tone="gray" title="경고 요약을 불러오지 못했어요">
          잠시 후 다시 시도해 주세요.
        </CheckNote>
      ) : (
        <>
          {warningSummary.duplicateIngredientCount > 0 ? (
            <CheckNote
              tone="red"
              title={`같은 성분이 겹쳐요 ${warningSummary.duplicateIngredientCount}건`}
            >
              &apos;성분 중복&apos; 표시가 있는 약을 눌러 확인해 주세요. 약사에게 확인하세요.
            </CheckNote>
          ) : (
            <CheckNote tone="green" title="같은 성분">
              겹치는 약이 없어요
            </CheckNote>
          )}
          {warningSummary.alcoholCautionCount > 0 ? (
            <CheckNote
              tone="orange"
              title={`술과 함께 주의 ${warningSummary.alcoholCautionCount}개`}
            >
              {(warningSummary.alcoholMedicationNames ?? []).join(" · ")}
            </CheckNote>
          ) : (
            <CheckNote tone="green" title="술과 함께 주의">
              확인된 정보가 없어요
            </CheckNote>
          )}
          <CheckNote
            tone={warningSummary.contraindicationCount > 0 ? "red" : "green"}
            title="병용금기"
          >
            {warningSummary.contraindicationCount}건
          </CheckNote>
        </>
      )}
    </Card>
  );
}
