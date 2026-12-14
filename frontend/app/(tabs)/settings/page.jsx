"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Card from "@/components/common/Card";
import ConfirmModal from "@/components/common/ConfirmModal";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import Toggle from "@/components/common/Toggle";
import { useToast } from "@/components/common/Toast";
import MealTimesCard from "@/components/settings/MealTimesCard";
import SettingsLinkRow from "@/components/settings/SettingsLinkRow";
import { ME_QUERY_KEY, useMe } from "@/hooks/useMe";
import { clearDeviceToken } from "@/lib/api/client";
import { getMyGuardianLinks } from "@/lib/api/guardianLinkApi";
import { deleteMe, updateNotificationSettings } from "@/lib/api/meApi";

const DEFAULT_MEAL_TIMES = {
  breakfastTime: "08:00",
  lunchTime: "12:30",
  dinnerTime: "18:30",
  bedTime: "22:00",
};

function describeGuardianLink(links) {
  if (!links) return "";
  if (links.asPatient) return `${links.asPatient.guardianName} 님과 연결됨`;
  if (links.asGuardian) return `${links.asGuardian.patientName} 님의 보호자로 연결됨`;
  return "연결된 보호자가 없어요";
}

/**
 * SCR-070 설정
 * 내 정보, 식사·취침 시간(저장), 알림 켜기·끄기(SET-01), 보호자 연결 상태(GDN-04), 각 메뉴, 내 데이터 모두 삭제(ME-03)
 */
export default function SettingsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();
  const meQuery = useMe();
  const linksQuery = useQuery({ queryKey: ["guardianLinks"], queryFn: getMyGuardianLinks });
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);

  const alarmMutation = useMutation({
    mutationFn: (alarmEnabled) => updateNotificationSettings(alarmEnabled),
    onSuccess: ({ alarmEnabled }) => {
      showToast(alarmEnabled ? "알림을 켰어요" : "알림을 껐어요");
      queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
    },
    onError: (error) => showToast(error.message),
  });

  const deleteMutation = useMutation({
    mutationFn: deleteMe,
    onSuccess: () => {
      // ME-03: 성공하면 기기 토큰을 지우고 시작 화면으로
      clearDeviceToken();
      queryClient.clear();
      router.replace("/start");
    },
    onError: (error) => {
      setIsDeleteOpen(false);
      showToast(error.message);
    },
  });

  const me = meQuery.data;
  const mealTimes = me?.mealTimes ?? DEFAULT_MEAL_TIMES;
  const alarmEnabled = alarmMutation.isPending
    ? alarmMutation.variables
    : (me?.alarmEnabled ?? true);

  return (
    <>
      <ScreenHeader title="설정" isLargeTitle />
      <ScreenBody>
        {meQuery.isPending && <LoadingState />}
        {meQuery.isError && (
          <ErrorState message={meQuery.error.message} onRetry={() => meQuery.refetch()} />
        )}
        {me && (
          <>
            <Card variant="list">
              <SettingsLinkRow
                href="/settings/profile"
                title="내 정보"
                description={me.phone || "휴대폰 번호가 없어요"}
              />
            </Card>

            <h2 className="m-0 text-[15px] font-bold text-ink2">평소 식사·취침 시간</h2>
            <MealTimesCard key={JSON.stringify(mealTimes)} initialMealTimes={mealTimes} />

            <Card>
              <h2 className="m-0 text-[15px] font-bold text-ink2">알림</h2>
              <div className="flex items-center gap-2">
                <span className="flex-1">알림 켜기</span>
                <Toggle
                  isOn={alarmEnabled}
                  label="알림 켜기"
                  disabled={alarmMutation.isPending}
                  onChange={(isOn) => alarmMutation.mutate(isOn)}
                />
              </div>
              <InfoRow label="다시 알림" value="15분 · 15분 · 30분 (고정)" />
              <InfoRow label="보호자 알림" value="30분 미확인·미복용 시" />
              <p className="m-0 text-sm text-sub">
                알림을 끄면 복용 알림과 보호자 알림이 모두 멈춰요. 약은 오늘 화면에서 직접 체크하고,
                체크하지 않은 약은 미복용으로 기록돼요.
              </p>
            </Card>

            <Card variant="list">
              <SettingsLinkRow
                href="/settings/guardian"
                title="보호자 연결"
                description={linksQuery.isError ? "" : describeGuardianLink(linksQuery.data)}
              />
              <SettingsLinkRow
                href="/settings/health"
                title="내 건강 정보 (알레르기·질환·수술·임신)"
              />
              <SettingsLinkRow href="/settings/procedures" title="시술·수술 일정" />
              <SettingsLinkRow href="/settings/emergency" title="응급 정보 카드 보기" />
            </Card>

            <Card variant="list">
              <SettingsLinkRow
                href="/settings/privacy"
                title="동의 관리 · 보관 기간과 삭제"
                badge={<ScreenOnlyTag />}
              />
              <SettingsLinkRow
                href="/settings/scope"
                title="약 상담 답변 범위"
                badge={<ScreenOnlyTag />}
              />
              <SettingsLinkRow
                title="내 데이터 모두 삭제 (탈퇴)"
                tone="danger"
                onClick={() => setIsDeleteOpen(true)}
              />
            </Card>
          </>
        )}
      </ScreenBody>

      <ConfirmModal
        isOpen={isDeleteOpen}
        title="내 데이터를 모두 삭제할까요?"
        description="모든 기록이 지워지고 되돌릴 수 없어요. 보호자 연결도 해제돼요."
        confirmLabel={deleteMutation.isPending ? "삭제하는 중이에요" : "모두 삭제"}
        tone="danger"
        isPending={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
        onCancel={() => setIsDeleteOpen(false)}
      />
    </>
  );
}

function InfoRow({ label, value }) {
  return (
    <div className="flex justify-between gap-3 text-[15px]">
      <span className="text-sub">{label}</span>
      <b className="text-right">{value}</b>
    </div>
  );
}

function ScreenOnlyTag() {
  return (
    <Tag tone="blue" className="ml-1.5 align-middle">
      화면만
    </Tag>
  );
}
