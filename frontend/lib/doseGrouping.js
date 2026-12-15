// 오늘 일정 한 줄 표시: 처방약은 처방 이름으로 묶고(목업 "혈압·당뇨약(○○정 · □□정)"), 영양제는 따로

export function describeSlotItems(items) {
  const prescriptions = new Map();
  const others = [];
  const supplements = [];

  items.forEach((item) => {
    if (item.medicationType === "SUPPLEMENT") {
      supplements.push(item.displayName);
    } else if (item.medicationType === "PRESCRIPTION" && item.prescriptionName) {
      const names = prescriptions.get(item.prescriptionName) ?? [];
      prescriptions.set(item.prescriptionName, [...names, item.displayName]);
    } else {
      others.push(item.displayName);
    }
  });

  const medicineText = [
    ...[...prescriptions].map(([name, drugs]) => `${name}(${drugs.join(" · ")})`),
    ...others,
  ].join(" · ");

  return {
    medicineText,
    supplementText: supplements.length ? `영양제 ${supplements.join(" · ")}` : "",
  };
}

// 회차 전체 상태: 약(영양제 제외)이 모두 TAKEN이면 done
export function getSlotState(items) {
  const medicines = items.filter((item) => item.medicationType !== "SUPPLEMENT");
  const targets = medicines.length ? medicines : items;
  if (targets.every((item) => item.doseStatus === "TAKEN")) return "done";
  if (targets.some((item) => item.doseStatus === "MISSED")) return "missed";
  if (targets.some((item) => item.doseStatus === "REMINDING")) return "pending";
  return "empty";
}
