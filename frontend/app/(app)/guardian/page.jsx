"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Icon from "@/components/common/Icon";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import { useToast } from "@/components/common/Toast";
import GuardianAccessDenied, {
  isGuardianNotConnected,
} from "@/components/guardian/GuardianAccessDenied";
import GuardianStatusCard from "@/components/guardian/GuardianStatusCard";
import PatientHealthCard from "@/components/guardian/PatientHealthCard";
import PatientMedicationList from "@/components/guardian/PatientMedicationList";
import WeeklyAdherenceCard from "@/components/guardian/WeeklyAdherenceCard";
import { getGuardianDashboard, nudgePatient } from "@/lib/api/guardianLinkApi";
import {
  GUARDIAN_DASHBOARD_QUERY_KEY,
  GUARDIAN_LINKS_QUERY_KEY,
  retryUnlessForbidden,
} from "@/lib/care/careQueryKeys";
import { useRestartRedirect } from "@/lib/care/useRestartRedirect";

// 알림 한 번 더 뒤 서버 상태를 다시 읽어야 하는 오류 (GDN-07)
const NUDGE_REFRESH_ERROR_CODES = ["GUARDIAN_NOT_CONNECTED", "SLOT_NOT_FOUND", "ALREADY_TAKEN"];

/**
 * SCR-060 ○○ 님 복약 현황 (보호자 화면)
 * 상태 카드 + [전화하기][알림 한 번 더](GDN-07), 이번 주 약 복용률(요일 → SCR-061),
 * 복약자 건강 정보·약 목록, [○○ 님 약 대신 등록하기]. 데이터는 GDN-06.
 */
export default function GuardianPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();
  const [nudgedSlotId, setNudgedSlotId] = useState(null);

  const dashboardQuery = useQuery({
    queryKey: GUARDIAN_DASHBOARD_QUERY_KEY,
    queryFn: getGuardianDashboard,
    retry: retryUnlessForbidden,
  });
  useRestartRedirect(dashboardQuery.error);

  const nudgeMutation = useMutation({
    mutationFn: (slotId) => nudgePatient(slotId),
    onSuccess: (_, slotId) => {
      setNudgedSlotId(slotId);
      showToast(`${dashboardQuery.data?.patient.name ?? ""} 님께 알림을 보냈어요`);
      queryClient.invalidateQueries({ queryKey: GUARDIAN_DASHBOARD_QUERY_KEY });
    },
    onError: (error) => {
      showToast(error.message);
      if (NUDGE_REFRESH_ERROR_CODES.includes(error.errorCode)) {
        queryClient.invalidateQueries({ queryKey: GUARDIAN_DASHBOARD_QUERY_KEY });
      }
      if (error.errorCode === "GUARDIAN_NOT_CONNECTED") {
        queryClient.invalidateQueries({ queryKey: GUARDIAN_LINKS_QUERY_KEY });
      }
    },
  });

  const dashboard = dashboardQuery.data;
  const isDenied = isGuardianNotConnected(dashboardQuery.error);
  const title = dashboard ? `${dashboard.patient.name} 님 복약 현황` : "복약 현황";

  return (
    <>
      <ScreenHeader hasBack title={title} right={<Tag tone="dark">보호자 화면</Tag>} />
      <ScreenBody>
        {dashboardQuery.isPending && <LoadingState />}
        {isDenied && <GuardianAccessDenied />}
        {dashboardQuery.isError && !isDenied && (
          <ErrorState
            message={dashboardQuery.error.message}
            onRetry={() => dashboardQuery.refetch()}
          />
        )}
        {dashboard && (
          <>
            <GuardianStatusCard
              statusCard={dashboard.statusCard}
              patient={dashboard.patient}
              isNudgePending={nudgeMutation.isPending}
              hasNudged={nudgedSlotId !== null && nudgedSlotId === dashboard.statusCard.slotId}
              onNudge={() => nudgeMutation.mutate(dashboard.statusCard.slotId)}
            />
            <WeeklyAdherenceCard
              weeklyAdherence={dashboard.weeklyAdherence}
              onSelectDate={(date) => router.push(`/guardian/day?date=${date}`)}
            />
            <PatientHealthCard patientName={dashboard.patient.name} health={dashboard.health} />
            <PatientMedicationList
              patientName={dashboard.patient.name}
              medications={dashboard.medications}
            />
            {/* 대신 등록 진입 주소는 약 등록 담당과 맞춘다 (MED-02 targetUserId) */}
            <Button
              variant="secondary"
              fullWidth
              onClick={() =>
                router.push(`/meds/new?targetUserId=${dashboard.patient.patientId}&from=guardian`)
              }
            >
              <Icon name="plus" />
              {dashboard.patient.name} 님 약 대신 등록하기
            </Button>
          </>
        )}
      </ScreenBody>
    </>
  );
}
