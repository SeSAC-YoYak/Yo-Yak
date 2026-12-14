"use client";

import { Suspense, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { LoadingState } from "@/components/common/ScreenState";
import Note from "@/components/common/Note";
import DrugSearchForm from "@/components/meds/DrugSearchForm";
import DrugSearchResults from "@/components/meds/DrugSearchResults";
import ProxyBanner from "@/components/meds/ProxyBanner";
import { searchDrugs } from "@/lib/api/registrationApi";
import { useRegContext } from "@/lib/meds/useRegContext";

// 주소: /meds/new/otc?q=검색어 (뒤로 와도 검색 결과가 남도록 검색어를 주소에 둔다)
export default function OtcSearchPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <OtcSearch />
    </Suspense>
  );
}

/**
 * SCR-013 이름으로 검색 (REG-05 type=OTC)
 * 오타 보정 안내, 결과 카드(제품명·성분), 결과 없음('확인 필요', 이름을 고쳐 다시 검색)
 */
function OtcSearch() {
  const router = useRouter();
  const { isProxy, buildUrl, searchParams } = useRegContext();
  const term = (searchParams.get("q") ?? "").trim();
  const inputRef = useRef(null);
  const [value, setValue] = useState(term);

  const searchQuery = useQuery({
    queryKey: ["drugSearch", "OTC", term],
    queryFn: () => searchDrugs({ q: term, type: "OTC" }),
    enabled: Boolean(term),
    retry: false,
  });

  // type=OTC로 받지만, 이름 검색 등록은 일반의약품만 받으므로(MED-02 DRUG_TYPE_MISMATCH) 한 번 더 거른다
  const otcResults = searchQuery.data?.results.filter((item) => item.etcOtc !== "ETC");

  const handleSubmit = (nextTerm) => {
    router.replace(buildUrl("/meds/new/otc", { q: nextTerm }));
  };

  const handleSelect = (item) => {
    router.push(buildUrl("/meds/new/otc/confirm", { itemSeq: item.itemSeq }));
  };

  return (
    <>
      <ScreenHeader hasBack title="약 이름으로 찾기" />
      <div className="flex flex-none flex-col gap-2.5 px-5 pt-1">
        <ProxyBanner isProxy={isProxy} />
        <DrugSearchForm
          value={value}
          onChange={setValue}
          onSubmit={handleSubmit}
          inputRef={inputRef}
          autoFocus={!term}
        />
      </div>
      <ScreenBody className="pt-3">
        {!term && (
          <Note tone="gray" icon="info">
            약 상자에 적힌 제품 이름을 입력해 주세요. 띄어쓰기나 용량 표기가 달라도 비슷한 이름으로
            찾아요.
          </Note>
        )}
        {term && (
          <DrugSearchResults
            query={searchQuery}
            results={otcResults}
            onSelect={handleSelect}
            onRetype={() => {
              setValue("");
              inputRef.current?.focus();
            }}
          />
        )}
      </ScreenBody>
    </>
  );
}
