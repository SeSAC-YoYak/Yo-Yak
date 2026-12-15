"use client";

import { useQuery } from "@tanstack/react-query";
import Card from "@/components/common/Card";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import EmergencyField from "@/components/health/EmergencyField";
import EmergencyGuardianCall from "@/components/health/EmergencyGuardianCall";
import { getEmergencyCard } from "@/lib/api/healthApi";
import { EMERGENCY_CARD_QUERY_KEY } from "@/lib/care/careQueryKeys";
import { useRestartRedirect } from "@/lib/care/useRestartRedirect";
import { formatBirthDate } from "@/lib/format";

function joinOrNone(list) {
  return list.length > 0 ? list.join(" · ") : "없음";
}

/**
 * SCR-075 응급 정보 카드 (HLT-05)
 * 이름·생년월일, 알레르기, 복용 중인 약·영양제, 질환, 보호자 이름·연락처 [전화]. 큰 글씨, 어두운 배경.
 * 보호자가 없으면 보호자 칸을 숨긴다.
 */
export default function EmergencyCardPage() {
  const cardQuery = useQuery({ queryKey: EMERGENCY_CARD_QUERY_KEY, queryFn: getEmergencyCard });
  useRestartRedirect(cardQuery.error);
  const card = cardQuery.data;

  return (
    <>
      <ScreenHeader hasBack title="응급 정보 카드" />
      <ScreenBody>
        {cardQuery.isPending && <LoadingState />}
        {cardQuery.isError && (
          <ErrorState message={cardQuery.error.message} onRetry={() => cardQuery.refetch()} />
        )}
        {card && (
          <Card variant="dark" className="gap-4 text-lg leading-relaxed">
            <EmergencyField label="이름 · 생년월일">
              <b className="text-[22px]">
                {card.name}
                {card.birthDate ? ` · ${formatBirthDate(card.birthDate)}` : ""}
              </b>
            </EmergencyField>
            <EmergencyField label="알레르기">
              <b>{joinOrNone(card.allergies)}</b>
            </EmergencyField>
            <EmergencyField label="복용 중인 약">
              {card.medications.length === 0
                ? "없음"
                : card.medications.map((medication, index) => (
                    <span key={`${medication.displayName}-${index}`} className="block">
                      {medication.displayName}
                      {medication.doseText && (
                        <span className="text-base text-[#c5ccc7]"> · {medication.doseText}</span>
                      )}
                    </span>
                  ))}
            </EmergencyField>
            <EmergencyField label="영양제">
              {joinOrNone(card.supplements.map((supplement) => supplement.displayName))}
            </EmergencyField>
            <EmergencyField label="질환">{joinOrNone(card.diseases)}</EmergencyField>
            {card.guardian && <EmergencyGuardianCall guardian={card.guardian} />}
          </Card>
        )}
      </ScreenBody>
    </>
  );
}
