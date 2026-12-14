"use client";

import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import TextButton from "@/components/common/TextButton";
import DrugSearchForm from "@/components/meds/DrugSearchForm";
import DrugSearchResults from "@/components/meds/DrugSearchResults";
import { searchDrugs } from "@/lib/api/registrationApi";

/**
 * 약봉투 확인(SCR-012) 안에서 쓰는 이름 검색 (REG-05 type=ALL: 처방약 교체·빠진 약 추가)
 * 화면 설계서: [다른 약이에요] → 이름 검색으로 교체
 */
export default function DrugSearchPanel({ title, initialQuery = "", onSelect, onCancel }) {
  const inputRef = useRef(null);
  const [value, setValue] = useState(initialQuery);
  const [term, setTerm] = useState("");

  const searchQuery = useQuery({
    queryKey: ["drugSearch", "ALL", term],
    queryFn: () => searchDrugs({ q: term, type: "ALL" }),
    enabled: Boolean(term),
    retry: false,
  });

  return (
    <div className="flex flex-col gap-2.5 rounded-[14px] bg-muted p-3">
      <div className="flex items-center gap-2">
        <b className="flex-1 text-base">{title}</b>
        <TextButton onClick={onCancel}>닫기</TextButton>
      </div>
      <DrugSearchForm
        value={value}
        onChange={setValue}
        onSubmit={setTerm}
        inputRef={inputRef}
        autoFocus
      />
      {term ? (
        <DrugSearchResults
          query={searchQuery}
          onSelect={onSelect}
          onRetype={() => inputRef.current?.focus()}
        />
      ) : (
        <p className="m-0 text-sm text-sub">약봉투에 적힌 이름을 입력하고 [검색]을 눌러 주세요.</p>
      )}
    </div>
  );
}
