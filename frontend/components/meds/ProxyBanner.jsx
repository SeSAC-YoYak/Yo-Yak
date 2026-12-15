"use client";

import Note from "@/components/common/Note";
import { formatPatientLabel, usePatientName } from "@/lib/meds/usePatientName";

// 대신 등록 안내 (화면 설계서 SCR-010 "○○ 님 약을 대신 등록하고 있어요")
export default function ProxyBanner({ isProxy, description }) {
  const patientName = usePatientName(isProxy);
  if (!isProxy) {
    return null;
  }
  return (
    <Note
      tone="blue"
      icon="user"
      title={`${formatPatientLabel(patientName)} 약을 대신 등록하고 있어요`}
    >
      {description}
    </Note>
  );
}
