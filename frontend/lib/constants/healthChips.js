// 온보딩 SCR-004·내 건강 정보 SCR-073의 칩 목록
// 약·식품 알레르기: data/mapping/tables/allergy_chips.csv (12/11 결정, 직접 입력 없음)
// 질환: data/seed/seed_common.sql의 disease 16개 (display_order 순)

// ONB-03 health.drugAllergies[]: { inputName, ingredientCode, atcCode }
export const DRUG_ALLERGY_CHIPS = [
  { label: "페니실린계 항생제", ingredientCode: null, atcCode: "J01C" },
  { label: "아스피린·소염진통제", ingredientCode: "D000452", atcCode: null },
  { label: "세팔로스포린계", ingredientCode: null, atcCode: "J01D" },
  { label: "조영제", ingredientCode: null, atcCode: "V08" },
];

// ONB-03 health.foodAllergenCodes (allergen_group.code). 갑각류는 두 코드로 저장 (12/11)
export const FOOD_ALLERGY_CHIPS = [
  { label: "갑각류(새우·게)", codes: ["CRAB", "SHRIMP"] },
  { label: "굴", codes: ["OYSTER"] },
  { label: "대두", codes: ["SOY"] },
  { label: "우유", codes: ["MILK"] },
  { label: "땅콩", codes: ["PEANUT"] },
  { label: "밀", codes: ["WHEAT"] },
];

// ONB-03 health.diseaseCodes
export const DISEASE_CHIPS = [
  { code: "HYPERTENSION", label: "고혈압" },
  { code: "DIABETES", label: "당뇨병" },
  { code: "DYSLIPIDEMIA", label: "이상지질혈증(고지혈증)" },
  { code: "HEART_DISEASE", label: "심장 질환" },
  { code: "CEREBROVASCULAR", label: "뇌혈관 질환(뇌졸중)" },
  { code: "KIDNEY_DISEASE", label: "신장 질환" },
  { code: "LIVER_DISEASE", label: "간 질환" },
  { code: "GASTRITIS_ULCER", label: "위염·위궤양" },
  { code: "ASTHMA", label: "천식" },
  { code: "THYROID_DISEASE", label: "갑상선 질환" },
  { code: "GLAUCOMA", label: "녹내장" },
  { code: "BPH", label: "전립선비대증" },
  { code: "GOUT", label: "통풍" },
  { code: "BLOOD_DISORDER", label: "혈액 질환·출혈 경향" },
  { code: "EPILEPSY", label: "뇌전증" },
  { code: "OSTEOPOROSIS", label: "골다공증" },
];

// ONB-03 health.isPregnant / isLactating (질환 칩과 따로 묻는다, 12/11)
export const PREGNANCY_OPTIONS = [
  { value: "PREGNANT", label: "임신 중" },
  { value: "LACTATING", label: "수유 중" },
  { value: "NONE", label: "해당 없음" },
];
