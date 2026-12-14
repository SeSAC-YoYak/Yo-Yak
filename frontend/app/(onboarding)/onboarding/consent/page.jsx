"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card, { CardRow } from "@/components/common/Card";
import CheckBox from "@/components/common/CheckBox";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import TextButton from "@/components/common/TextButton";
import TextField from "@/components/common/TextField";
import { useToast } from "@/components/common/Toast";
import OnboardingHeader from "@/components/onboarding/OnboardingHeader";
import OnboardingTitle from "@/components/onboarding/OnboardingTitle";
import { useApiErrorRedirect } from "@/hooks/useApiErrorRedirect";
import { getDeviceToken, setDeviceToken } from "@/lib/api/client";
import { createDevice, saveConsent } from "@/lib/api/onboardingApi";

// ONB-01 consents: 필수 3개 + [선택] 보호자 공유
const REQUIRED_CONSENTS = [
  { key: "terms", label: "[필수] 서비스 이용약관" },
  { key: "privacy", label: "[필수] 개인정보 수집·이용" },
  { key: "sensitive", label: "[필수] 민감정보(건강 정보) 처리" },
];

const INITIAL_CONSENTS = { terms: false, privacy: false, sensitive: false, guardianShare: false };

function getToday() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

/**
 * SCR-002 동의·기본 정보 (온보딩 1/3)
 * [동의하고 시작하기] → 기기 토큰이 없으면 DEV-01로 발급 → ONB-01 저장 → SCR-003
 */
export default function ConsentPage() {
  const router = useRouter();
  const showToast = useToast();
  const redirectOnApiError = useApiErrorRedirect();
  const [name, setName] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [consents, setConsents] = useState(INITIAL_CONSENTS);

  const isRequiredAgreed = REQUIRED_CONSENTS.every(({ key }) => consents[key]);
  const isFilled = name.trim().length > 0 && birthDate.length > 0;
  const canSubmit = isRequiredAgreed && isFilled;

  const consentMutation = useMutation({
    mutationFn: async () => {
      // 온보딩 중간에 앱을 닫고 다시 시작하면 기존 토큰을 그대로 쓴다 (SCR-001)
      if (!getDeviceToken()) {
        const { deviceToken } = await createDevice();
        setDeviceToken(deviceToken);
      }
      return saveConsent({ consents, name: name.trim(), birthDate });
    },
    onSuccess: () => router.push("/onboarding/meal"),
    onError: (error) => redirectOnApiError(error),
  });

  const handleToggleConsent = (key) => (isChecked) => {
    setConsents((prev) => ({ ...prev, [key]: isChecked }));
  };

  // TODO(약관 확정 후): 약관 전문 화면으로 연결
  const handleShowTerms = () => showToast("약관 내용을 준비하고 있어요");

  // TODO(SCR-076 작업): /settings/privacy 화면이 생기면 연결
  const handleShowPrivacy = () => showToast("보관 기간과 삭제 방법 화면을 준비하고 있어요");

  return (
    <>
      <OnboardingHeader step={1} />
      <ScreenBody>
        <OnboardingTitle
          title={"시작하기 전에\n확인할게요"}
          description="이름·생년월일과 필수 동의 3개는 꼭 필요해요."
        />

        <Card>
          <TextField
            id="name"
            label="이름"
            isRequired
            value={name}
            maxLength={50}
            autoComplete="name"
            onChange={(event) => setName(event.target.value)}
          />
          <TextField
            id="birthDate"
            label="생년월일"
            type="date"
            isRequired
            value={birthDate}
            max={getToday()}
            onChange={(event) => setBirthDate(event.target.value)}
            hint="연령 주의(DUR)와 나이별 허가 용법을 확인하는 데 써요."
          />
        </Card>

        <Card variant="list">
          {REQUIRED_CONSENTS.map(({ key, label }) => (
            <CardRow key={key} className="py-1">
              <CheckBox
                isChecked={consents[key]}
                onChange={handleToggleConsent(key)}
                label={label}
              />
              <span className="flex-1">{label}</span>
              <TextButton onClick={handleShowTerms}>보기</TextButton>
            </CardRow>
          ))}
          <CardRow className="items-start py-1">
            <CheckBox
              isChecked={consents.guardianShare}
              onChange={handleToggleConsent("guardianShare")}
              label="[선택] 보호자와 복용·건강 정보 공유"
            />
            <div className="flex flex-1 flex-col gap-1 py-2.5">
              <span>[선택] 보호자와 복용·건강 정보 공유</span>
              <span className="text-sm text-sub">
                보호자와 연결하면 복용 현황, 약 목록, 알레르기·질환·수술 이력이 보호자에게 보여요.
                임신·수유 여부는 보이지 않아요. 동의하지 않으면 보호자를 연결할 수 없어요.
              </span>
            </div>
          </CardRow>
        </Card>

        <Card>
          <span className="text-[15px] font-bold text-ink2">내 정보는 이렇게 지켜요</span>
          <PrivacyRow label="아이디·비밀번호" value="없이 이 기기에서 시작" />
          <PrivacyRow label="약봉투 사진" value="저장하지 않고 약 정보만 읽음" />
          <PrivacyRow label="AI에 보낼 때" value="이름·연락처·병원명 가림" />
          <PrivacyRow label="국외 이전" value="OpenAI(미국)로 전송" />
          <p className="m-0 text-sm text-sub">
            사진에 이름·주민번호 같은 개인정보가 보이면 OpenAI로 전송될 수 있어요.
          </p>
          <TextButton className="self-start px-0" onClick={handleShowPrivacy}>
            보관 기간과 삭제 방법 자세히
          </TextButton>
        </Card>
      </ScreenBody>

      <ScreenFooter>
        {!isRequiredAgreed && isFilled && (
          <span className="text-center text-sm text-danger-d">필수 항목에 동의해 주세요.</span>
        )}
        {consentMutation.isError && !consentMutation.isPending && (
          <span role="alert" className="text-center text-sm text-danger-d">
            {consentMutation.error.message}
          </span>
        )}
        <Button
          fullWidth
          disabled={!canSubmit || consentMutation.isPending}
          onClick={() => consentMutation.mutate()}
        >
          {consentMutation.isPending ? "저장하는 중이에요" : "동의하고 시작하기"}
        </Button>
      </ScreenFooter>
    </>
  );
}

function PrivacyRow({ label, value }) {
  return (
    <div className="flex justify-between gap-3 text-[15px]">
      <span className="text-sub">{label}</span>
      <b className="text-right">{value}</b>
    </div>
  );
}
