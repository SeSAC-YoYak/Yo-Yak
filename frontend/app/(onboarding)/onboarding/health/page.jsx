"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Chip, { ChipGroup } from "@/components/common/Chip";
import IconButton from "@/components/common/IconButton";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import TextButton from "@/components/common/TextButton";
import TextField from "@/components/common/TextField";
import { useToast } from "@/components/common/Toast";
import OnboardingHeader from "@/components/onboarding/OnboardingHeader";
import OnboardingTitle from "@/components/onboarding/OnboardingTitle";
import { useApiErrorRedirect } from "@/hooks/useApiErrorRedirect";
import { ME_QUERY_KEY } from "@/hooks/useMe";
import { completeOnboarding } from "@/lib/api/onboardingApi";
import {
  DISEASE_CHIPS,
  DRUG_ALLERGY_CHIPS,
  FOOD_ALLERGY_CHIPS,
  PREGNANCY_OPTIONS,
} from "@/lib/constants/healthChips";

function toggleItem(list, item) {
  return list.includes(item) ? list.filter((value) => value !== item) : [...list, item];
}

function getToday() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

// 화면 상태 → ONB-03 health
function buildHealthPayload({ drugLabels, foodLabels, diseaseCodes, surgeries, pregnancy }) {
  return {
    drugAllergies: DRUG_ALLERGY_CHIPS.filter((chip) => drugLabels.includes(chip.label)).map(
      (chip) => ({
        inputName: chip.label,
        ingredientCode: chip.ingredientCode,
        atcCode: chip.atcCode,
      }),
    ),
    foodAllergenCodes: FOOD_ALLERGY_CHIPS.filter((chip) => foodLabels.includes(chip.label)).flatMap(
      (chip) => chip.codes,
    ),
    diseaseCodes,
    surgeries: surgeries.map(({ surgeryName, surgeryDate }) => ({
      surgeryName,
      surgeryDate: surgeryDate || null,
    })),
    // 고르지 않으면 null (미입력)
    isPregnant: pregnancy ? pregnancy === "PREGNANT" : null,
    isLactating: pregnancy ? pregnancy === "LACTATING" : null,
  };
}

/**
 * SCR-004 건강 정보 (온보딩 3/3, 모두 선택)
 * [시작하기] → ONB-03 저장 → 오늘 화면 / [건너뛰기] → ONB-03 skipped → 오늘 화면
 */
export default function HealthPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();
  const redirectOnApiError = useApiErrorRedirect();

  const [drugLabels, setDrugLabels] = useState([]);
  const [foodLabels, setFoodLabels] = useState([]);
  const [diseaseCodes, setDiseaseCodes] = useState([]);
  const [surgeries, setSurgeries] = useState([]);
  const [pregnancy, setPregnancy] = useState(null);
  const [isAddingSurgery, setIsAddingSurgery] = useState(false);
  const [surgeryDraft, setSurgeryDraft] = useState({ surgeryName: "", surgeryDate: "" });

  const completeMutation = useMutation({
    mutationFn: ({ skipped }) =>
      completeOnboarding({
        skipped,
        health: buildHealthPayload({ drugLabels, foodLabels, diseaseCodes, surgeries, pregnancy }),
      }),
    onSuccess: async (_, { skipped }) => {
      await queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
      showToast(
        skipped
          ? "건강 정보는 설정 > 내 건강 정보에서 언제든 입력할 수 있어요"
          : "준비됐어요. 이제 드시는 약을 등록해 보세요",
      );
      router.replace("/today");
    },
    onError: (error) => redirectOnApiError(error),
  });

  const handleAddSurgery = () => {
    const surgeryName = surgeryDraft.surgeryName.trim();
    if (!surgeryName) {
      return;
    }
    setSurgeries((prev) => [
      ...prev,
      { id: Date.now(), surgeryName, surgeryDate: surgeryDraft.surgeryDate },
    ]);
    setSurgeryDraft({ surgeryName: "", surgeryDate: "" });
    setIsAddingSurgery(false);
  };

  const handleRemoveSurgery = (id) => {
    setSurgeries((prev) => prev.filter((surgery) => surgery.id !== id));
  };

  return (
    <>
      <OnboardingHeader step={3} isOptional />
      <ScreenBody>
        <OnboardingTitle
          title={"알레르기나 앓고 있는\n질환이 있나요?"}
          description="약을 등록할 때 알레르기·질환·임부 금기를 바로 확인하는 데 써요. 건너뛰고 나중에 설정에서 입력해도 돼요."
        />
        <Note tone="gray" icon="user">
          보호자와 연결하면 보호자에게도 보여요. 임신·수유 여부는 보이지 않아요.
        </Note>

        <SectionTitle>약 알레르기</SectionTitle>
        <ChipGroup label="약 알레르기">
          {DRUG_ALLERGY_CHIPS.map(({ label }) => (
            <Chip
              key={label}
              isSelected={drugLabels.includes(label)}
              onClick={() => setDrugLabels((prev) => toggleItem(prev, label))}
            >
              {label}
            </Chip>
          ))}
        </ChipGroup>

        <SectionTitle hint="(영양제 원재료 확인용)">식품 알레르기</SectionTitle>
        <ChipGroup label="식품 알레르기">
          {FOOD_ALLERGY_CHIPS.map(({ label }) => (
            <Chip
              key={label}
              isSelected={foodLabels.includes(label)}
              onClick={() => setFoodLabels((prev) => toggleItem(prev, label))}
            >
              {label}
            </Chip>
          ))}
        </ChipGroup>

        <SectionTitle hint={`(${DISEASE_CHIPS.length}개 중에서 골라요)`}>
          앓고 있는 질환
        </SectionTitle>
        <ChipGroup label="앓고 있는 질환">
          {DISEASE_CHIPS.map(({ code, label }) => (
            <Chip
              key={code}
              isSelected={diseaseCodes.includes(code)}
              onClick={() => setDiseaseCodes((prev) => toggleItem(prev, code))}
            >
              {label}
            </Chip>
          ))}
        </ChipGroup>

        <SectionTitle>수술 이력</SectionTitle>
        {surgeries.length > 0 && (
          <Card className="py-2.5">
            {surgeries.map(({ id, surgeryName, surgeryDate }) => (
              <div key={id} className="flex items-center gap-2 text-[15px]">
                <span className="flex-1">{surgeryName}</span>
                <b>{surgeryDate || "날짜 모름"}</b>
                <IconButton
                  icon="close"
                  label={`${surgeryName} 지우기`}
                  onClick={() => handleRemoveSurgery(id)}
                />
              </div>
            ))}
          </Card>
        )}
        {isAddingSurgery ? (
          <Card>
            <TextField
              id="surgeryName"
              label="수술 이름"
              value={surgeryDraft.surgeryName}
              maxLength={100}
              onChange={(event) =>
                setSurgeryDraft((prev) => ({ ...prev, surgeryName: event.target.value }))
              }
            />
            <TextField
              id="surgeryDate"
              label="수술한 날 (모르면 비워 두세요)"
              type="date"
              max={getToday()}
              value={surgeryDraft.surgeryDate}
              onChange={(event) =>
                setSurgeryDraft((prev) => ({ ...prev, surgeryDate: event.target.value }))
              }
            />
            <div className="flex gap-2">
              <Button
                variant="secondary"
                size="sm"
                className="flex-1"
                onClick={() => setIsAddingSurgery(false)}
              >
                취소
              </Button>
              <Button
                size="sm"
                className="flex-1"
                disabled={!surgeryDraft.surgeryName.trim()}
                onClick={handleAddSurgery}
              >
                추가
              </Button>
            </div>
          </Card>
        ) : (
          <TextButton className="self-start" onClick={() => setIsAddingSurgery(true)}>
            + 수술 이력 추가
          </TextButton>
        )}

        <SectionTitle>임신·수유</SectionTitle>
        <ChipGroup label="임신·수유">
          {PREGNANCY_OPTIONS.map(({ value, label }) => (
            <Chip
              key={value}
              isSelected={pregnancy === value}
              onClick={() => setPregnancy((prev) => (prev === value ? null : value))}
            >
              {label}
            </Chip>
          ))}
        </ChipGroup>
      </ScreenBody>

      <ScreenFooter>
        {completeMutation.isError && !completeMutation.isPending && (
          <span role="alert" className="text-center text-sm text-danger-d">
            {completeMutation.error.message}
          </span>
        )}
        <Button
          fullWidth
          disabled={completeMutation.isPending}
          onClick={() => completeMutation.mutate({ skipped: false })}
        >
          {completeMutation.isPending ? "저장하는 중이에요" : "시작하기"}
        </Button>
        <TextButton
          className="self-center"
          disabled={completeMutation.isPending}
          onClick={() => completeMutation.mutate({ skipped: true })}
        >
          건너뛰기
        </TextButton>
      </ScreenFooter>
    </>
  );
}

function SectionTitle({ hint, children }) {
  return (
    <h2 className="m-0 text-[15px] font-bold text-ink2">
      {children}
      {hint && <span className="ml-1 text-sm font-normal text-sub">{hint}</span>}
    </h2>
  );
}
