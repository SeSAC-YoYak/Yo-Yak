"use client";

import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";
import Note from "@/components/common/Note";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";

/**
 * REG-05 검색 결과 (SCR-013, SCR-012 [다른 약이에요]·[+ 빠진 약 추가])
 * 검색 중 / 검색 실패 / 결과 없음('확인 필요', 고치기 전 등록 불가) / 오타 보정 안내 / 결과 카드
 */
export default function DrugSearchResults({ query, results, onSelect, onRetype }) {
  if (query.isPending) {
    return <LoadingState message="약을 찾고 있어요" />;
  }
  if (query.isError) {
    return <ErrorState message={query.error.message} onRetry={() => query.refetch()} />;
  }

  const data = query.data;
  const items = results ?? data.results ?? [];

  if (!items.length) {
    return (
      <Card>
        <div className="flex items-center gap-2">
          <b className="flex-1 text-base">의약품 정보에서 찾지 못했어요</b>
          <Tag tone="orange">확인 필요</Tag>
        </div>
        <p className="m-0 text-[15px] text-sub">
          &apos;확인 필요&apos;인 약은 안전 확인을 할 수 없어서, 이름을 고치기 전까지 등록할 수
          없어요. 약 상자나 약봉투에 적힌 이름을 다시 확인해 주세요.
        </p>
        {onRetype && (
          <Button variant="secondary" size="sm" fullWidth onClick={onRetype}>
            이름 다시 입력하기
          </Button>
        )}
        <p className="m-0 text-sm text-sub">찾기 어려우면 약사에게 약 이름을 확인해 주세요.</p>
      </Card>
    );
  }

  return (
    <>
      {data.isCorrected && data.correctedQuery && (
        <Note tone="orange" icon="info">
          &apos;{data.query}&apos;은(는) 없어서 비슷한 이름 &apos;{data.correctedQuery}&apos;(으)로
          찾았어요.
        </Note>
      )}
      <h2 className="m-0 text-[15px] font-bold text-ink2">검색 결과 {items.length}개</h2>
      <div className="flex flex-col gap-2">
        {items.map((item) => (
          <button
            key={item.itemSeq}
            type="button"
            onClick={() => onSelect(item)}
            className="flex min-h-14 items-center gap-3 rounded-2xl border border-line bg-white px-4 py-3 text-left"
          >
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <b className="text-base">{item.itemName}</b>
              <span className="text-sm text-sub">
                {[item.ingredientNames?.join(", "), item.entpName].filter(Boolean).join(" · ")}
              </span>
            </div>
            {item.etcOtc === "ETC" && <Tag>전문의약품</Tag>}
            <Icon name="chev" className="flex-none text-sub" />
          </button>
        ))}
      </div>
    </>
  );
}
