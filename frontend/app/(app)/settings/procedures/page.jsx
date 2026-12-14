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
import TextField from "@/components/common/TextField";
import { useToast } from "@/components/common/Toast";
import HoldMedicationRow from "@/components/health/HoldMedicationRow";
import { createProcedure, getMyMedicationsForHold, getProcedures } from "@/lib/api/healthApi";
import { formatYmdShort, getKstToday } from "@/lib/care/careDate";
import { PROCEDURES_QUERY_KEY } from "@/lib/care/careQueryKeys";
import { useRestartRedirect } from "@/lib/care/useRestartRedirect";
import { formatShortDate } from "@/lib/format";

const MY_MEDICATIONS_QUERY_KEY = ["care", "holdMedications"];
const MAX_PROCEDURE_TYPE_LENGTH = 100;

// DRW-01 → 멈출 수 있는 내 ACTIVE 약 목록 (처방약·일반의약품·영양제)
function flattenMedications(drawer) {
  if (!drawer) return [];
  return [
    ...(drawer.prescriptions ?? []).flatMap((prescription) => prescription.medications ?? []),
    ...(drawer.otc ?? []),
    ...(drawer.supplements ?? []),
  ];
}

/**
 * SCR-074 시술·수술 일정
 * 종류, 날짜, 약별 멈춤 토글과 기간 → [저장하기](HLT-04). 저장한 일정은 HLT-03.
 * 들은 대로만 기록한다. 앱이 멈출지 판단하지 않고, 알림도 자동으로 멈추지 않는다.
 */
export default function ProceduresPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();
  const [procedureType, setProcedureType] = useState("");
  const [scheduledDate, setScheduledDate] = useState("");
  // { [medicationId]: { isOn, holdStartDate, holdEndDate } }
  const [holds, setHolds] = useState({});
  const [formError, setFormError] = useState("");

  const medicationsQuery = useQuery({
    queryKey: MY_MEDICATIONS_QUERY_KEY,
    queryFn: getMyMedicationsForHold,
  });
  const proceduresQuery = useQuery({ queryKey: PROCEDURES_QUERY_KEY, queryFn: getProcedures });
  useRestartRedirect(medicationsQuery.error ?? proceduresQuery.error);

  const medications = flattenMedications(medicationsQuery.data);
  const heldEntries = Object.entries(holds).filter(([, hold]) => hold.isOn);

  const saveMutation = useMutation({
    mutationFn: () =>
      createProcedure({
        procedureType: procedureType.trim(),
        scheduledDate,
        heldMedications: heldEntries.map(([medicationId, hold]) => ({
          medicationId: Number(medicationId),
          holdStartDate: hold.holdStartDate,
          holdEndDate: hold.holdEndDate,
        })),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: PROCEDURES_QUERY_KEY });
      showToast("시술 일정을 저장했어요");
      router.back();
    },
    onError: (error) => setFormError(error.message),
  });

  const handleChangeHold = (medicationId, nextHold) => {
    setFormError("");
    setHolds((prev) => {
      const previous = prev[medicationId];
      // 처음 켤 때 기본 기간: 오늘 ~ 시술일
      const hold =
        nextHold.isOn && !previous
          ? {
              isOn: true,
              holdStartDate: getKstToday(),
              holdEndDate: scheduledDate || getKstToday(),
            }
          : nextHold;
      return { ...prev, [medicationId]: hold };
    });
  };

  const handleSave = () => {
    const trimmedType = procedureType.trim();
    const isHoldInvalid = heldEntries.some(
      ([, hold]) =>
        !hold.holdStartDate || !hold.holdEndDate || hold.holdEndDate < hold.holdStartDate,
    );
    if (
      !trimmedType ||
      trimmedType.length > MAX_PROCEDURE_TYPE_LENGTH ||
      !scheduledDate ||
      isHoldInvalid
    ) {
      setFormError("입력 값을 확인해 주세요.");
      return;
    }
    setFormError("");
    saveMutation.mutate();
  };

  const procedures = proceduresQuery.data?.procedures ?? [];

  return (
    <>
      <ScreenHeader hasBack title="시술·수술 일정" />
      <ScreenBody>
        <Card>
          <TextField
            id="procedureType"
            label="종류"
            isRequired
            placeholder="예: 위 내시경"
            maxLength={MAX_PROCEDURE_TYPE_LENGTH}
            value={procedureType}
            onChange={(event) => {
              setProcedureType(event.target.value);
              setFormError("");
            }}
          />
          <TextField
            id="scheduledDate"
            label="날짜"
            isRequired
            type="date"
            value={scheduledDate}
            onChange={(event) => {
              setScheduledDate(event.target.value);
              setFormError("");
            }}
          />
        </Card>

        <Note tone="blue" icon="info" title="의료진에게 미리 보여주세요">
          시술 전에 먹고 있는 약과 영양제를 알려야 해요.
        </Note>

        <h2 className="m-0 text-lg font-bold">의료진이 멈추라고 한 약이 있나요?</h2>
        <p className="m-0 text-sub">
          들은 대로만 기록해요. 앱이 멈출지 판단하지 않고, 알림도 자동으로 멈추지 않아요.
        </p>

        {medicationsQuery.isPending && <LoadingState />}
        {medicationsQuery.isError && (
          <ErrorState
            message={medicationsQuery.error.message}
            onRetry={() => medicationsQuery.refetch()}
          />
        )}
        {medicationsQuery.isSuccess &&
          (medications.length === 0 ? (
            <Card>
              <span className="text-sub">등록된 약이 없어요. 일정만 저장할 수 있어요.</span>
            </Card>
          ) : (
            <Card variant="list">
              {medications.map((medication) => (
                <HoldMedicationRow
                  key={medication.medicationId}
                  medication={medication}
                  hold={holds[medication.medicationId]}
                  onChange={(nextHold) => handleChangeHold(medication.medicationId, nextHold)}
                />
              ))}
            </Card>
          ))}

        {procedures.length > 0 && (
          <Card variant="list">
            <CardRow>
              <h2 className="m-0 text-[15px] font-bold text-ink2">저장한 일정</h2>
            </CardRow>
            {procedures.map((procedure) => (
              <CardRow key={procedure.procedureId} className="items-start">
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="font-bold">
                    {procedure.procedureType} · {formatYmdShort(procedure.scheduledDate)}
                  </span>
                  {procedure.heldMedications.length === 0 ? (
                    <span className="text-sm text-sub">멈추라고 한 약 없음</span>
                  ) : (
                    procedure.heldMedications.map((held) => (
                      <span key={held.medicationId} className="text-sm text-sub">
                        {held.displayName} · {formatShortDate(held.holdStartDate)} ~{" "}
                        {formatShortDate(held.holdEndDate)} 멈춤
                      </span>
                    ))
                  )}
                </div>
              </CardRow>
            ))}
          </Card>
        )}
        {proceduresQuery.isError && (
          <ErrorState
            message={proceduresQuery.error.message}
            onRetry={() => proceduresQuery.refetch()}
          />
        )}
      </ScreenBody>

      <ScreenFooter>
        {formError && (
          <span role="alert" className="text-center text-sm text-danger-d">
            {formError}
          </span>
        )}
        <Button fullWidth disabled={saveMutation.isPending} onClick={handleSave}>
          {saveMutation.isPending ? "저장하는 중이에요" : "저장하기"}
        </Button>
      </ScreenFooter>
    </>
  );
}
