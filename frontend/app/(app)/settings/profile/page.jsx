"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import ScreenHeader from "@/components/common/ScreenHeader";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import TextField from "@/components/common/TextField";
import { useToast } from "@/components/common/Toast";
import { ME_QUERY_KEY, useMe } from "@/hooks/useMe";
import { updateProfile } from "@/lib/api/meApi";
import { formatBirthDate } from "@/lib/format";

// ME-02: 숫자 10~11자리, 하이픈 허용. 빈 값이면 삭제
const PHONE_PATTERN = /^\d{2,3}-?\d{3,4}-?\d{4}$/;

/**
 * SCR-071 내 정보: 이름·생년월일(보기), 휴대폰 번호 저장
 */
export default function ProfilePage() {
  const meQuery = useMe();

  return (
    <>
      <ScreenHeader hasBack title="내 정보" />
      {meQuery.isPending && <LoadingState />}
      {meQuery.isError && (
        <ScreenBody>
          <ErrorState message={meQuery.error.message} onRetry={() => meQuery.refetch()} />
        </ScreenBody>
      )}
      {meQuery.data && <ProfileForm key={meQuery.data.phone ?? ""} me={meQuery.data} />}
    </>
  );
}

function ProfileForm({ me }) {
  const queryClient = useQueryClient();
  const showToast = useToast();
  const [phone, setPhone] = useState(me.phone ?? "");

  const trimmedPhone = phone.trim();
  const isValid = trimmedPhone === "" || PHONE_PATTERN.test(trimmedPhone);
  const isChanged = trimmedPhone !== (me.phone ?? "");

  const saveMutation = useMutation({
    mutationFn: () => updateProfile(trimmedPhone),
    onSuccess: () => {
      showToast("저장했어요");
      queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
    },
    onError: (error) => showToast(error.message),
  });

  return (
    <>
      <ScreenBody>
        <Card>
          <InfoRow label="이름" value={me.name} />
          <InfoRow label="생년월일" value={formatBirthDate(me.birthDate)} />
        </Card>
        <Card>
          <TextField
            id="phone"
            label="휴대폰 번호"
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            placeholder="010-0000-0000"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            error={isValid ? undefined : "입력 값을 확인해 주세요."}
            hint="보호자의 전화하기와 응급 정보 카드에 써요."
          />
        </Card>
      </ScreenBody>
      <ScreenFooter>
        <Button
          fullWidth
          disabled={!isValid || !isChanged || saveMutation.isPending}
          onClick={() => saveMutation.mutate()}
        >
          {saveMutation.isPending ? "저장하는 중이에요" : "저장"}
        </Button>
      </ScreenFooter>
    </>
  );
}

function InfoRow({ label, value }) {
  return (
    <div className="flex justify-between gap-3 text-[15px]">
      <span className="text-sub">{label}</span>
      <b className="text-right">{value}</b>
    </div>
  );
}
