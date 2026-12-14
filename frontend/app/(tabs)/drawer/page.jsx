"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import IconButton from "@/components/common/IconButton";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/ScreenState";
import MedicationRow from "@/components/drawer/MedicationRow";
import PastMedicationsSection from "@/components/drawer/PastMedicationsSection";
import PrescriptionGroupCard from "@/components/drawer/PrescriptionGroupCard";
import SegmentTabs from "@/components/drawer/SegmentTabs";
import SupplementPanel from "@/components/drawer/SupplementPanel";
import WarningSummaryCard from "@/components/drawer/WarningSummaryCard";
import { getDrawer } from "@/lib/api/drawerApi";

const ADD_URL = "/meds/new?from=drawer";

/**
 * SCR-040 약 서랍 (DRW-01)
 * 탭(처방약·일반의약품·영양제), 경고 요약, 처방 묶음 카드(남은 기간), 일반의약품 카드(경고 태그),
 * '보호자 등록' 표시, '필요할 때만' 약 [먹었어요](DOS-02), [지난 약](Should, DRW-04·05).
 * 기간이 끝난 약·중단한 약은 보이지 않는다.
 */
export default function DrawerPage() {
  const router = useRouter();
  const [tab, setTab] = useState("PRESCRIPTION");
  const drawerQuery = useQuery({ queryKey: ["drawer"], queryFn: getDrawer });
  const drawer = drawerQuery.data;

  const counts = drawer?.counts ?? { prescription: 0, otc: 0, supplement: 0 };
  const totalCount = counts.prescription + counts.otc + counts.supplement;

  return (
    <>
      <ScreenHeader
        title="내 약 서랍"
        isLargeTitle
        right={
          <IconButton
            icon="plus"
            label="약 추가"
            variant="fill"
            onClick={() => router.push(ADD_URL)}
          />
        }
      />
      <ScreenBody>
        {drawerQuery.isPending && <LoadingState />}
        {drawerQuery.isError && (
          <ErrorState message={drawerQuery.error.message} onRetry={() => drawerQuery.refetch()} />
        )}

        {drawer && totalCount === 0 && (
          <EmptyState
            icon="box"
            title="서랍에 약이 없어요"
            description="약봉투 사진이나 이름 검색으로 첫 약을 등록하세요."
            action={
              <Button fullWidth onClick={() => router.push(ADD_URL)}>
                약 추가하기
              </Button>
            }
          />
        )}

        {drawer && totalCount > 0 && (
          <>
            <SegmentTabs
              label="약 종류"
              value={tab}
              onChange={setTab}
              tabs={[
                { value: "PRESCRIPTION", label: `처방약 ${counts.prescription}` },
                { value: "OTC", label: `일반의약품 ${counts.otc}` },
                { value: "SUPPLEMENT", label: `영양제 ${counts.supplement}` },
              ]}
            />

            {tab !== "SUPPLEMENT" && (
              <WarningSummaryCard
                warningSummary={drawer.warningSummary}
                warningUnavailable={drawer.warningUnavailable}
              />
            )}

            {tab === "PRESCRIPTION" &&
              (drawer.prescriptions.length ? (
                drawer.prescriptions.map((prescription) => (
                  <PrescriptionGroupCard
                    key={prescription.prescriptionId}
                    prescription={prescription}
                  />
                ))
              ) : (
                <TabEmpty text="지금 먹는 처방약이 없어요." />
              ))}

            {tab === "OTC" &&
              (drawer.otc.length ? (
                <Card variant="list">
                  {drawer.otc.map((medication) => (
                    <MedicationRow
                      key={medication.medicationId}
                      medication={medication}
                      hasProgress
                    />
                  ))}
                </Card>
              ) : (
                <TabEmpty text="지금 먹는 일반의약품이 없어요." />
              ))}

            {tab === "SUPPLEMENT" && <SupplementPanel supplements={drawer.supplements} />}
          </>
        )}

        {drawer && <PastMedicationsSection />}

        {drawer && (
          <Note tone="gray" icon="box">
            복용 기간이 끝난 약과 중단한 약은 서랍에서 빠지고, 복용 기록에는 남아요.
          </Note>
        )}
      </ScreenBody>
    </>
  );
}

function TabEmpty({ text }) {
  return (
    <Card className="items-center py-6 text-center">
      <p className="m-0 text-sub">{text}</p>
    </Card>
  );
}
