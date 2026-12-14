"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card, { CardRow } from "@/components/common/Card";
import CheckCircle from "@/components/common/CheckCircle";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import ScreenHeader from "@/components/common/ScreenHeader";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import TextButton from "@/components/common/TextButton";
import { useToast } from "@/components/common/Toast";
import { PENDING_ALARMS_QUERY_KEY } from "@/hooks/useAlarmPolling";
import { getSlot, takeSlot } from "@/lib/api/slotApi";
import { SLOT_LABELS, formatTime } from "@/lib/format";

// 주소: /today/check?slotId=88&alarmId=501 (정적 배포라 /today/check/{slotId} 대신 쿼리를 쓴다)
export default function CheckPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <Checklist />
    </Suspense>
  );
}

const GROUP_KIND = {
  PRESCRIPTION: { label: "처방약", tone: "gray" },
  OTC: { label: "일반의약품", tone: "gray" },
  SUPPLEMENT: { label: "영양제", tone: "blue" },
};

// SLT-01 groups → 체크할 줄. 처방 이름 묶음은 한 줄(한 번에 체크), 일반의약품·영양제는 하나씩
function buildEntries(groups) {
  return groups.flatMap((group) => {
    if (group.groupType === "PRESCRIPTION") {
      return [
        {
          key: `rx-${group.prescriptionId}`,
          groupType: group.groupType,
          name: group.prescriptionName,
          items: group.items,
        },
      ];
    }
    return group.items.map((item) => ({
      key: `dose-${item.doseRecordId}`,
      groupType: group.groupType,
      name: item.displayName,
      items: [item],
    }));
  });
}

const isEntryDone = (entry) => entry.items.every((item) => item.doseStatus === "TAKEN");

/**
 * SCR-022 복용 체크리스트
 * 식사 체크는 약 체크와 따로. 식후 약을 식사 체크 없이 고르면 경고(체크는 그대로 됨).
 */
function Checklist() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const showToast = useToast();
  const slotId = searchParams.get("slotId");
  const alarmId = searchParams.get("alarmId");

  const [mealTaken, setMealTaken] = useState(false);
  const [selectedKeys, setSelectedKeys] = useState([]);
  const [openedKey, setOpenedKey] = useState(null);

  const slotQuery = useQuery({
    queryKey: ["slot", slotId],
    queryFn: () => getSlot(slotId),
    enabled: Boolean(slotId),
  });

  const finish = () => {
    queryClient.invalidateQueries({ queryKey: ["today"] });
    queryClient.invalidateQueries({ queryKey: PENDING_ALARMS_QUERY_KEY });
    router.replace("/today");
  };

  const takeMutation = useMutation({
    mutationFn: (doseRecordIds) =>
      takeSlot(slotId, {
        alarmId: alarmId ? Number(alarmId) : undefined,
        mealTaken,
        doseRecordIds,
      }),
    onSuccess: ({ remainingCount, nextAlarmAt }) => {
      showToast(
        remainingCount > 0
          ? `남은 약은 ${nextAlarmAt ? formatTime(nextAlarmAt) : "15분 뒤"}에 다시 알려드려요`
          : "기록했어요",
      );
      finish();
    },
    onError: (error) => {
      showToast(error.message);
      if (error.errorCode === "ALREADY_RECORDED") {
        finish();
      }
    },
  });

  if (!slotId) {
    return (
      <>
        <ScreenHeader hasBack title="복용 체크" />
        <ScreenBody>
          <ErrorState message="약 정보를 찾을 수 없습니다." />
        </ScreenBody>
      </>
    );
  }

  if (slotQuery.isPending) {
    return (
      <>
        <ScreenHeader hasBack title="복용 체크" />
        <LoadingState />
      </>
    );
  }

  if (slotQuery.isError) {
    return (
      <>
        <ScreenHeader hasBack title="복용 체크" />
        <ScreenBody>
          <ErrorState message={slotQuery.error.message} onRetry={() => slotQuery.refetch()} />
        </ScreenBody>
      </>
    );
  }

  const slot = slotQuery.data;
  const entries = buildEntries(slot.groups);
  const pendingEntries = entries.filter((entry) => !isEntryDone(entry));
  const selectedEntries = pendingEntries.filter((entry) => selectedKeys.includes(entry.key));
  const hasAfterMealSelected = selectedEntries.some((entry) =>
    entry.items.some((item) => item.timingType === "AFTER_MEAL"),
  );
  const showMealWarning = slot.hasAfterMeal && !mealTaken && hasAfterMealSelected;
  const isAllDone = pendingEntries.length === 0;

  const handleToggleEntry = (key) => {
    setSelectedKeys((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key],
    );
  };

  const handleSubmit = () => {
    if (isAllDone) {
      router.replace("/today");
      return;
    }
    takeMutation.mutate(
      selectedEntries.flatMap((entry) => entry.items.map((item) => item.doseRecordId)),
    );
  };

  const buttonLabel = isAllDone
    ? "확인"
    : selectedEntries.length
      ? `${selectedEntries.length}개 먹었어요`
      : "드신 것에 체크해 주세요";

  return (
    <>
      <ScreenHeader
        hasBack
        title={`${SLOT_LABELS[slot.slotType]} · ${formatTime(slot.scheduledAt)} 복용 체크`}
      />
      <ScreenBody>
        <h1 className="m-0 text-2xl leading-[1.38] font-bold">드신 것에 체크해 주세요</h1>
        <p className="m-0 text-sub">
          체크한 것만 먹은 걸로 기록해요. 식사 체크와 약 체크는 따로예요.
        </p>

        <Card variant="list">
          <CardRow className="min-h-[68px]" onClick={() => setMealTaken((prev) => !prev)}>
            <CheckCircle state={mealTaken ? "done" : "empty"} size="lg" />
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="text-[17px] font-bold">식사했어요</span>
              <span className="text-sm text-sub">약 체크와 따로 기록해요</span>
            </div>
          </CardRow>
        </Card>

        {slot.hasBeforeMeal && (
          <Note tone="blue" icon="info">
            식사 전에 드시는 약이 있어요. 식사하기 전에 드세요.
          </Note>
        )}

        <Card variant="list">
          {entries.map((entry) => {
            const isDone = isEntryDone(entry);
            const isSelected = selectedKeys.includes(entry.key);
            const kind = GROUP_KIND[entry.groupType];
            return (
              <div key={entry.key} className="border-b border-[#eef0ec] last:border-b-0">
                <CardRow
                  className={`min-h-[68px] border-b-0 ${isDone ? "opacity-55" : ""}`}
                  onClick={isDone ? undefined : () => handleToggleEntry(entry.key)}
                >
                  <CheckCircle state={isDone || isSelected ? "done" : "empty"} size="lg" />
                  <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="text-[17px] font-bold">{entry.name}</span>
                    <span className="text-sm text-sub">
                      {isDone
                        ? "이미 기록했어요"
                        : entry.groupType === "PRESCRIPTION"
                          ? `약 ${entry.items.length}개 한 번에 체크`
                          : `${entry.items[0].doseAmount}${entry.items[0].doseUnit}`}
                    </span>
                  </div>
                  <Tag tone={kind.tone} className="self-center">
                    {kind.label}
                  </Tag>
                </CardRow>
                {entry.groupType === "PRESCRIPTION" && !isDone && (
                  <div className="pb-2 pl-[42px]">
                    <TextButton
                      className="min-h-8 px-0"
                      onClick={() =>
                        setOpenedKey((prev) => (prev === entry.key ? null : entry.key))
                      }
                    >
                      {openedKey === entry.key ? "든 약 닫기" : "든 약 보기"}
                    </TextButton>
                    {openedKey === entry.key && (
                      <div className="flex flex-col gap-1 rounded-xl bg-canvas px-3 py-2">
                        {entry.items.map((item) => (
                          <div key={item.doseRecordId} className="flex justify-between text-[15px]">
                            <span>{item.displayName}</span>
                            <b>
                              {item.doseAmount}
                              {item.doseUnit}
                            </b>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </Card>

        {showMealWarning && (
          <Note tone="orange" icon="warn" title="식후에 드시는 약이에요">
            식사 후 드시는 게 좋아요. 그래도 체크하면 기록돼요.
          </Note>
        )}
      </ScreenBody>

      <ScreenFooter>
        <Button
          fullWidth
          disabled={(!isAllDone && selectedEntries.length === 0) || takeMutation.isPending}
          onClick={handleSubmit}
        >
          {takeMutation.isPending ? "기록하는 중이에요" : buttonLabel}
        </Button>
      </ScreenFooter>
    </>
  );
}
