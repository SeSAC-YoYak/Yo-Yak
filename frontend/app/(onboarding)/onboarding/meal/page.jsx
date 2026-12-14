"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card, { CardRow } from "@/components/common/Card";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import OnboardingHeader from "@/components/onboarding/OnboardingHeader";
import OnboardingTitle from "@/components/onboarding/OnboardingTitle";
import { useApiErrorRedirect } from "@/hooks/useApiErrorRedirect";
import { AFTER_MEAL_MINUTES, addMinutes, getAlarmTimeline } from "@/lib/alarmSchedule";
import { saveMealTimes } from "@/lib/api/onboardingApi";

// 화면 설계서 SCR-003 기본값 (ONB-02)
const DEFAULT_MEAL_TIMES = {
  breakfastTime: "08:00",
  lunchTime: "12:30",
  dinnerTime: "18:30",
  bedTime: "22:00",
};

const MEAL_FIELDS = [
  { key: "breakfastTime", label: "아침" },
  { key: "lunchTime", label: "점심" },
  { key: "dinnerTime", label: "저녁" },
  { key: "bedTime", label: "취침" },
];

/**
 * SCR-003 식사·취침 시간 (온보딩 2/3)
 * 알림 예시는 저녁 식후 30분 기준으로 입력한 시간에 맞춰 바뀐다.
 */
export default function MealPage() {
  const router = useRouter();
  const redirectOnApiError = useApiErrorRedirect();
  const [mealTimes, setMealTimes] = useState(DEFAULT_MEAL_TIMES);

  const isFilled = MEAL_FIELDS.every(({ key }) => mealTimes[key]);
  const exampleAlarm = addMinutes(
    mealTimes.dinnerTime || DEFAULT_MEAL_TIMES.dinnerTime,
    AFTER_MEAL_MINUTES,
  );
  const timeline = getAlarmTimeline(exampleAlarm);

  const mealMutation = useMutation({
    mutationFn: () => saveMealTimes(mealTimes),
    onSuccess: () => router.push("/onboarding/health"),
    onError: (error) => redirectOnApiError(error),
  });

  const handleChangeTime = (key) => (event) => {
    setMealTimes((prev) => ({ ...prev, [key]: event.target.value }));
  };

  return (
    <>
      <OnboardingHeader step={2} />
      <ScreenBody>
        <OnboardingTitle
          title={"평소 식사·취침 시간을\n알려주세요"}
          description="식후·식전·취침 전에 먹는 약은 이 시간에 맞춰 알려드려요."
        />

        <Card variant="list">
          {MEAL_FIELDS.map(({ key, label }) => (
            <CardRow key={key}>
              <label htmlFor={key} className="flex-1 text-base font-bold">
                {label}
              </label>
              <input
                id={key}
                type="time"
                value={mealTimes[key]}
                onChange={handleChangeTime(key)}
                className="min-h-11 rounded-[10px] border border-line2 bg-white px-2 text-base font-bold"
              />
            </CardRow>
          ))}
        </Card>

        <span className="text-[15px] font-bold text-ink2">알림은 이렇게 와요</span>
        <div className="flex flex-col items-center gap-1.5 rounded-[18px] bg-gradient-to-b from-alarm to-alarm-d p-4 text-center text-white">
          <span className="text-sm text-alarm-sub">
            약 챙기기 · {timeline.first} (저녁 {mealTimes.dinnerTime} + 식후 {AFTER_MEAL_MINUTES}분)
          </span>
          <b className="text-[22px]">복용 시간이에요</b>
          <div className="mt-1.5 flex w-full gap-2">
            <span className="grid min-h-11 flex-1 place-items-center rounded-xl bg-white font-bold text-alarm-d">
              먹었어요
            </span>
            <span className="grid min-h-11 flex-1 place-items-center rounded-xl border-[1.5px] border-white/50 font-bold">
              미룰게요
            </span>
          </div>
        </div>

        <Card variant="list">
          <RuleRow
            title="미루거나 답이 없으면"
            description={`${timeline.second}, ${timeline.guardian}에 다시 알려드려요 (15분 간격)`}
          />
          <RuleRow title="30분이 지나도 안 드시면" description="연결된 보호자에게 알려요" />
          <RuleRow
            title={`${timeline.last} 마지막 알림`}
            description={`더 미룰 수 없어요. ${timeline.missed}까지 체크가 없으면 '못 먹음'으로 기록하고 보호자에게 알려요.`}
          />
        </Card>
      </ScreenBody>

      <ScreenFooter>
        {mealMutation.isError && !mealMutation.isPending && (
          <span role="alert" className="text-center text-sm text-danger-d">
            {mealMutation.error.message}
          </span>
        )}
        <Button
          fullWidth
          disabled={!isFilled || mealMutation.isPending}
          onClick={() => mealMutation.mutate()}
        >
          {mealMutation.isPending ? "저장하는 중이에요" : "다음"}
        </Button>
      </ScreenFooter>
    </>
  );
}

function RuleRow({ title, description }) {
  return (
    <CardRow>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="font-bold">{title}</span>
        <span className="text-sm text-sub">{description}</span>
      </div>
    </CardRow>
  );
}
