// SCR-073 내 건강 정보: HLT-01 응답 ↔ 화면 상태 ↔ HLT-02 요청(ONB-03 health와 같은 구조)
import { DISEASE_CHIPS, DRUG_ALLERGY_CHIPS, FOOD_ALLERGY_CHIPS } from "@/lib/constants/healthChips";

let nextSurgeryKey = 1;

function toPregnancy(isPregnant, isLactating) {
  if (isPregnant) return "PREGNANT";
  if (isLactating) return "LACTATING";
  if (isPregnant === false && isLactating === false) return "NONE";
  return null;
}

export function isDrugChipMatch(chip, allergy) {
  return (
    allergy.inputName === chip.label ||
    (chip.atcCode && allergy.atcCode === chip.atcCode) ||
    (chip.ingredientCode && allergy.ingredientCode === chip.ingredientCode)
  );
}

// HLT-01 → 화면 상태
export function toHealthForm(data) {
  return {
    drugAllergies: (data.drugAllergies ?? []).map(({ inputName, ingredientCode, atcCode }) => ({
      inputName,
      ingredientCode: ingredientCode ?? null,
      atcCode: atcCode ?? null,
    })),
    foodCodes: (data.foodAllergies ?? []).map((item) => item.allergenGroupCode),
    foodNames: Object.fromEntries(
      (data.foodAllergies ?? []).map((item) => [item.allergenGroupCode, item.name]),
    ),
    diseaseCodes: (data.diseases ?? []).map((item) => item.diseaseCode),
    diseaseNames: Object.fromEntries(
      (data.diseases ?? []).map((item) => [item.diseaseCode, item.name]),
    ),
    surgeries: (data.surgeries ?? []).map(({ surgeryName, surgeryDate }) => ({
      key: nextSurgeryKey++,
      surgeryName,
      surgeryDate: surgeryDate ?? "",
    })),
    pregnancy: toPregnancy(data.isPregnant, data.isLactating),
  };
}

export function newSurgeryKey() {
  return nextSurgeryKey++;
}

// 칩 목록에 없는 값(예전에 저장된 값)은 지우지 않고 따로 보여준다
export function getExtraDrugAllergies(form) {
  return form.drugAllergies.filter(
    (allergy) => !DRUG_ALLERGY_CHIPS.some((chip) => isDrugChipMatch(chip, allergy)),
  );
}

export function getExtraFoodCodes(form) {
  const chipCodes = FOOD_ALLERGY_CHIPS.flatMap((chip) => chip.codes);
  return form.foodCodes.filter((code) => !chipCodes.includes(code));
}

export function getExtraDiseaseCodes(form) {
  return form.diseaseCodes.filter((code) => !DISEASE_CHIPS.some((chip) => chip.code === code));
}

// 화면 상태 → HLT-02 (보낸 목록이 통째로 저장된다)
export function toHealthPayload(form) {
  return {
    drugAllergies: form.drugAllergies,
    foodAllergenCodes: [...new Set(form.foodCodes)],
    diseaseCodes: form.diseaseCodes,
    surgeries: form.surgeries.map(({ surgeryName, surgeryDate }) => ({
      surgeryName,
      surgeryDate: surgeryDate || null,
    })),
    // 고르지 않으면 null (미입력)
    isPregnant: form.pregnancy ? form.pregnancy === "PREGNANT" : null,
    isLactating: form.pregnancy ? form.pregnancy === "LACTATING" : null,
  };
}
