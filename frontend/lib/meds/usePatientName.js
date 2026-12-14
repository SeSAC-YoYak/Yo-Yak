"use client";

import { useQuery } from "@tanstack/react-query";
import { getMyGuardianLinks } from "@/lib/api/guardianLinkApi";

/**
 * 대신 등록할 때 보여줄 복약자 이름 (GDN-04 asGuardian.patientName)
 * 복약자 1명당 보호자 1명(정책정의서)이라 연결된 복약자는 한 명이다.
 * 이름을 주소에 넣지 않으려고 연결 상태에서 읽는다. 설정 화면과 같은 캐시를 쓴다.
 */
export function usePatientName(isProxy) {
  const linksQuery = useQuery({
    queryKey: ["guardianLinks"],
    queryFn: getMyGuardianLinks,
    enabled: isProxy,
    staleTime: 60000,
  });
  return isProxy ? (linksQuery.data?.asGuardian?.patientName ?? null) : null;
}

// "김○○ 님" 또는 이름을 모를 때 "가족"
export function formatPatientLabel(patientName) {
  return patientName ? `${patientName} 님` : "가족";
}
