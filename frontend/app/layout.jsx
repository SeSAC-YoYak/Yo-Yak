import "./globals.css";
import { ToastProvider } from "@/components/common/Toast";
import Providers from "./providers";

export const metadata = {
  title: "Yo-약",
  description: "AI 복약 관리 서비스",
};

export const viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#f6f6f3",
};

export default function RootLayout({ children }) {
  return (
    <html lang="ko">
      <body>
        <Providers>
          {/*
            앱 틀. 화면 설계서: 390px 기준 모바일 웹앱.
            폰에서는 화면 폭을 채우고, PC에서는 480px까지만 넓어진다.
            전체 화면 알림·확인 모달·토스트는 이 틀 안에 absolute로 뜬다.
          */}
          <div className="relative mx-auto flex h-dvh w-full max-w-[480px] flex-col overflow-hidden bg-canvas">
            <ToastProvider>{children}</ToastProvider>
          </div>
        </Providers>
      </body>
    </html>
  );
}
