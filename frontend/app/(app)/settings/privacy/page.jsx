"use client";

import { useState } from "react";
import Card, { CardRow } from "@/components/common/Card";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import Tag from "@/components/common/Tag";
import Toggle from "@/components/common/Toggle";

/**
 * SCR-076 동의 관리·보관 기간과 삭제 (화면만)
 * 화면 안에서 바뀌는 모습만 보여주고 서버에 저장하지 않는다. 삭제는 설정의 내 데이터 모두 삭제로 동작한다.
 */
export default function PrivacyPage() {
  // 화면만: 보호자 공유 토글은 저장하지 않는다
  const [isGuardianShareOn, setIsGuardianShareOn] = useState(false);

  return (
    <>
      <ScreenHeader
        hasBack
        title="동의 관리 · 보관 기간과 삭제"
        right={<Tag tone="blue">화면만</Tag>}
      />
      <ScreenBody>
        <Card>
          <SectionTitle>얼마나 보관하나요</SectionTitle>
          <InfoRow label="약봉투·약 상자 사진" value="저장하지 않아요" />
          <p className="m-0 -mt-1.5 text-sm text-sub">
            약 표 부분만 잘라 인식에만 쓰고 바로 지워요. 읽은 약 정보만 텍스트로 남겨요.
          </p>
          <InfoRow label="복용 기록·건강 정보" value="탈퇴할 때까지" />
          <InfoRow label="상담 대화" value="1년" />
        </Card>

        <Card>
          <SectionTitle>사진을 올리기 전에</SectionTitle>
          <p className="m-0 text-sm text-sub">
            약봉투 사진은 약 표 부분만 남기고 잘라 주세요. 이름·주민번호·병원명이 보이면 손가락으로
            칠해 가린 뒤 올려요.
          </p>
        </Card>

        <Card>
          <SectionTitle>AI에 보내기 전에 가려요</SectionTitle>
          <p className="m-0 text-sm text-sub">이름, 주민번호, 연락처, 병원명은 가린 뒤 보내요.</p>
          <div className="flex flex-col gap-1 rounded-[14px] bg-muted px-3.5 py-3 text-[15px] text-ink2">
            <span className="text-sm text-sub">보낸 내용</span>
            <span>&quot;홍길동, 010-0000-0000, OO내과에서 받은 약이 어지러워요&quot;</span>
          </div>
          <div className="flex flex-col gap-1 rounded-[14px] bg-pri-s px-3.5 py-3 text-[15px] text-pri-d">
            <span className="text-sm">AI가 받는 내용</span>
            <span>&quot;[이름], [연락처], [병원]에서 받은 약이 어지러워요&quot;</span>
          </div>
          <p className="m-0 text-sm text-sub">
            답변을 만들 때 OpenAI(미국) 서버로 보내요 (개인정보 국외 이전).
          </p>
        </Card>

        <Card variant="list">
          <CardRow>
            <SectionTitle>동의 항목</SectionTitle>
          </CardRow>
          <ConsentRow label="[필수] 서비스 이용약관" />
          <ConsentRow label="[필수] 개인정보 수집·이용" />
          <ConsentRow label="[필수] 민감정보(건강 정보) 처리" />
          <CardRow>
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span>[선택] 보호자와 복용·건강 정보 공유</span>
              <span className="text-sm text-sub">복용 현황, 약 목록, 알레르기·질환·수술 이력</span>
            </div>
            <Toggle
              isOn={isGuardianShareOn}
              label="보호자와 정보 공유"
              onChange={setIsGuardianShareOn}
            />
          </CardRow>
        </Card>

        <Card>
          <SectionTitle>탈퇴하면 (= 내 데이터 모두 삭제)</SectionTitle>
          <p className="m-0 text-sm text-sub">
            회원가입이 없어서 데이터 삭제가 곧 탈퇴예요. 기기 토큰, 건강 정보, 약·복용 기록, 상담
            대화를 모두 지우고 보호자 연결을 해제해요. 삭제 버튼은 설정에 있어요.
          </p>
        </Card>
      </ScreenBody>
    </>
  );
}

function SectionTitle({ children }) {
  return <h2 className="m-0 text-[15px] font-bold text-ink2">{children}</h2>;
}

function InfoRow({ label, value }) {
  return (
    <div className="flex justify-between gap-3 text-[15px]">
      <span className="text-sub">{label}</span>
      <b className="text-right">{value}</b>
    </div>
  );
}

function ConsentRow({ label }) {
  return (
    <CardRow>
      <span className="flex-1">{label}</span>
      <span className="text-sm text-sub">동의함</span>
    </CardRow>
  );
}
