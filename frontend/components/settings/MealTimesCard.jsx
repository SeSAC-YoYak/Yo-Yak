"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card, { CardRow } from "@/components/common/Card";
import { useToast } from "@/components/common/Toast";
import { ME_QUERY_KEY } from "@/hooks/useMe";
import { saveMealTimes } from "@/lib/api/onboardingApi";

const MEAL_FIELDS = [
  { key: "breakfastTime", label: "아침" },
  { key: "lunchTime", label: "점심" },
  { key: "dinnerTime", label: "저녁" },
  { key: "bedTime", label: "취침" },
];

/**
 * 설정의 평소 식사·취침 시간 (SCR-070, ONB-02)
 * 바꾸면 오늘 아직 첫 알림 전인 회차와 내일 이후 회차를 새 시각으로 다시 잡는다 (12/9 결정, 서버 처리).
 * 서버 값이 바뀌면 부모가 key로 다시 만든다.
 */
export default function MealTimesCard({ initialMealTimes }) {
  const queryClient = useQueryClient();
  const showToast = useToast();
  const [mealTimes, setMealTimes] = useState(initialMealTimes);

  const isChanged = MEAL_FIELDS.some(({ key }) => mealTimes[key] !== initialMealTimes[key]);
  const isFilled = MEAL_FIELDS.every(({ key }) => mealTimes[key]);

  const saveMutation = useMutation({
    mutationFn: () => saveMealTimes(mealTimes),
    onSuccess: () => {
      showToast("저장했어요. 바뀐 시간으로 알림을 다시 잡았어요");
      queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: ["today"] });
    },
    onError: (error) => showToast(error.message),
  });

  return (
    <>
      <Card variant="list">
        {MEAL_FIELDS.map(({ key, label }) => (
          <CardRow key={key}>
            <label htmlFor={`settings-${key}`} className="flex-1 font-bold">
              {label}
            </label>
            <input
              id={`settings-${key}`}
              type="time"
              value={mealTimes[key] ?? ""}
              onChange={(event) => setMealTimes((prev) => ({ ...prev, [key]: event.target.value }))}
              className="min-h-11 rounded-[10px] border border-line2 bg-white px-2 text-base font-bold"
            />
          </CardRow>
        ))}
      </Card>
      {isChanged && (
        <Button
          fullWidth
          disabled={!isFilled || saveMutation.isPending}
          onClick={() => saveMutation.mutate()}
        >
          {saveMutation.isPending ? "저장하는 중이에요" : "식사·취침 시간 저장"}
        </Button>
      )}
    </>
  );
}
