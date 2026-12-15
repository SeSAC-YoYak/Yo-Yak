"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card, { CardRow } from "@/components/common/Card";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import ScreenHeader from "@/components/common/ScreenHeader";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import { useToast } from "@/components/common/Toast";
import HealthChipSection from "@/components/health/HealthChipSection";
import SurgeryEditor from "@/components/health/SurgeryEditor";
import { getMyHealth, getProcedures, updateMyHealth } from "@/lib/api/healthApi";
import { formatYmdShort } from "@/lib/care/careDate";
import {
  EMERGENCY_CARD_QUERY_KEY,
  HEALTH_QUERY_KEY,
  PROCEDURES_QUERY_KEY,
} from "@/lib/care/careQueryKeys";
import {
  getExtraDiseaseCodes,
  getExtraDrugAllergies,
  getExtraFoodCodes,
  isDrugChipMatch,
  toHealthForm,
  toHealthPayload,
} from "@/lib/care/healthForm";
import { useRestartRedirect } from "@/lib/care/useRestartRedirect";
import {
  DISEASE_CHIPS,
  DRUG_ALLERGY_CHIPS,
  FOOD_ALLERGY_CHIPS,
  PREGNANCY_OPTIONS,
} from "@/lib/constants/healthChips";
import { formatBirthDate } from "@/lib/format";

/**
 * SCR-073 내 건강 정보
 * 보기(HLT-01) → 고치기 → [저장하기](HLT-02). 수술·시술 일정 목록(HLT-03), [+ 시술·수술 일정 추가] → SCR-074.
 * 바뀐 값은 다음 등록 전 확인부터 반영된다.
 */
export default function HealthSettingsPage() {
  const healthQuery = useQuery({ queryKey: HEALTH_QUERY_KEY, queryFn: getMyHealth });
  useRestartRedirect(healthQuery.error);

  if (healthQuery.isPending || healthQuery.isError) {
    return (
      <>
        <ScreenHeader hasBack title="내 건강 정보" />
        <ScreenBody>
          {healthQuery.isPending ? (
            <LoadingState />
          ) : (
            <ErrorState message={healthQuery.error.message} onRetry={() => healthQuery.refetch()} />
          )}
        </ScreenBody>
      </>
    );
  }

  // 저장 뒤 서버 값으로 화면 상태를 다시 만든다
  return <HealthForm key={healthQuery.data.healthCheckedAt ?? "none"} data={healthQuery.data} />;
}

function toggleValue(list, value) {
  return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
}

function HealthForm({ data }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();
  const [form, setForm] = useState(() => toHealthForm(data));

  const proceduresQuery = useQuery({ queryKey: PROCEDURES_QUERY_KEY, queryFn: getProcedures });

  const saveMutation = useMutation({
    mutationFn: () => updateMyHealth(toHealthPayload(form)),
    onSuccess: (saved) => {
      queryClient.setQueryData(HEALTH_QUERY_KEY, saved);
      queryClient.invalidateQueries({ queryKey: EMERGENCY_CARD_QUERY_KEY });
      showToast("건강 정보를 저장했어요. 다음 등록 전 확인부터 반영돼요");
    },
    onError: (error) => showToast(error.message),
  });

  const updateForm = (patch) => setForm((prev) => ({ ...prev, ...patch }));

  const handleToggleDrug = (key) => {
    const chip = DRUG_ALLERGY_CHIPS.find((item) => item.label === key);
    if (!chip) {
      // 칩 목록에 없는 예전 값: 누르면 지운다
      updateForm({
        drugAllergies: form.drugAllergies.filter((allergy) => allergy.inputName !== key),
      });
      return;
    }
    const isSelected = form.drugAllergies.some((allergy) => isDrugChipMatch(chip, allergy));
    updateForm({
      drugAllergies: isSelected
        ? form.drugAllergies.filter((allergy) => !isDrugChipMatch(chip, allergy))
        : [
            ...form.drugAllergies,
            { inputName: chip.label, ingredientCode: chip.ingredientCode, atcCode: chip.atcCode },
          ],
    });
  };

  const handleToggleFood = (key) => {
    const chip = FOOD_ALLERGY_CHIPS.find((item) => item.label === key);
    const codes = chip ? chip.codes : [key];
    const isSelected = codes.some((code) => form.foodCodes.includes(code));
    updateForm({
      foodCodes: isSelected
        ? form.foodCodes.filter((code) => !codes.includes(code))
        : [...form.foodCodes, ...codes],
    });
  };

  const drugOptions = [
    ...DRUG_ALLERGY_CHIPS.map((chip) => ({
      key: chip.label,
      label: chip.label,
      isSelected: form.drugAllergies.some((allergy) => isDrugChipMatch(chip, allergy)),
    })),
    ...getExtraDrugAllergies(form).map((allergy) => ({
      key: allergy.inputName,
      label: allergy.inputName,
      isSelected: true,
    })),
  ];
  const foodOptions = [
    ...FOOD_ALLERGY_CHIPS.map((chip) => ({
      key: chip.label,
      label: chip.label,
      isSelected: chip.codes.some((code) => form.foodCodes.includes(code)),
    })),
    ...getExtraFoodCodes(form).map((code) => ({
      key: code,
      label: form.foodNames[code] ?? code,
      isSelected: true,
    })),
  ];
  const diseaseOptions = [
    ...DISEASE_CHIPS.map((chip) => ({
      key: chip.code,
      label: chip.label,
      isSelected: form.diseaseCodes.includes(chip.code),
    })),
    ...getExtraDiseaseCodes(form).map((code) => ({
      key: code,
      label: form.diseaseNames[code] ?? code,
      isSelected: true,
    })),
  ];
  const pregnancyOptions = PREGNANCY_OPTIONS.map((option) => ({
    key: option.value,
    label: option.label,
    isSelected: form.pregnancy === option.value,
  }));

  const procedures = proceduresQuery.data?.procedures ?? [];

  return (
    <>
      <ScreenHeader hasBack title="내 건강 정보" />
      <ScreenBody>
        <Note tone="gray" icon="user">
          {data.guardianName
            ? `보호자 ${data.guardianName} 님에게도 보여요. 임신·수유 여부는 보이지 않아요.`
            : "보호자와 연결하면 보호자에게도 보여요. 임신·수유 여부는 보이지 않아요."}
        </Note>

        {/* 화면 설계서의 '알레르기 + 추가'는 칩을 골라 추가한다 (직접 입력 없음, 12/11) */}
        <HealthChipSection title="약 알레르기" options={drugOptions} onToggle={handleToggleDrug} />
        <HealthChipSection
          title="식품 알레르기"
          hint="(영양제 원재료 확인용)"
          options={foodOptions}
          onToggle={handleToggleFood}
        />
        <HealthChipSection
          title="앓고 있는 질환"
          options={diseaseOptions}
          onToggle={(code) => updateForm({ diseaseCodes: toggleValue(form.diseaseCodes, code) })}
        />

        <Card variant="list">
          <CardRow>
            <h2 className="m-0 text-[15px] font-bold text-ink2">수술 이력</h2>
          </CardRow>
          <SurgeryEditor
            surgeries={form.surgeries}
            onChange={(surgeries) => updateForm({ surgeries })}
          />
        </Card>

        <Card variant="list">
          <CardRow>
            <h2 className="m-0 text-[15px] font-bold text-ink2">예정된 시술·수술</h2>
          </CardRow>
          {proceduresQuery.isPending && (
            <CardRow>
              <span className="text-sub">불러오는 중이에요</span>
            </CardRow>
          )}
          {proceduresQuery.isError && (
            <CardRow>
              <span className="flex-1 text-danger-d">{proceduresQuery.error.message}</span>
              <Button variant="secondary" size="sm" onClick={() => proceduresQuery.refetch()}>
                다시 시도
              </Button>
            </CardRow>
          )}
          {proceduresQuery.isSuccess && procedures.length === 0 && (
            <CardRow>
              <span className="text-sub">등록한 일정이 없어요</span>
            </CardRow>
          )}
          {procedures.map((procedure) => (
            <CardRow key={procedure.procedureId}>
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="font-bold">{procedure.procedureType}</span>
                <span className="text-sm text-sub">
                  {formatYmdShort(procedure.scheduledDate)}
                  {procedure.heldMedications.length > 0
                    ? ` · 멈추라고 한 약 ${procedure.heldMedications.length}개`
                    : ""}
                </span>
              </div>
            </CardRow>
          ))}
          <CardRow>
            <Button
              variant="secondary"
              size="sm"
              fullWidth
              onClick={() => router.push("/settings/procedures")}
            >
              + 시술·수술 일정 추가
            </Button>
          </CardRow>
        </Card>

        <HealthChipSection
          title="임신·수유"
          hint="(보호자에게 보이지 않아요)"
          options={pregnancyOptions}
          onToggle={(value) => updateForm({ pregnancy: form.pregnancy === value ? null : value })}
        />

        <p className="m-0 text-sm text-sub">
          {data.healthCheckedAt
            ? `최근 확인 · ${formatBirthDate(data.healthCheckedAt.slice(0, 10))} · `
            : ""}
          바뀐 값은 다음 등록 전 확인부터 반영돼요.
        </p>
      </ScreenBody>

      <ScreenFooter>
        <Button fullWidth disabled={saveMutation.isPending} onClick={() => saveMutation.mutate()}>
          {saveMutation.isPending ? "저장하는 중이에요" : "저장하기"}
        </Button>
      </ScreenFooter>
    </>
  );
}
