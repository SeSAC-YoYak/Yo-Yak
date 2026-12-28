package com.yoyak.chat.domain;

import lombok.Getter;
import lombok.RequiredArgsConstructor;

// CHT-01 질문 주제 6개
@Getter
@RequiredArgsConstructor
public enum ChatTopic {

    MANAGE_MED("바꾸거나 그만 먹을 약과 내용을 말씀해 주세요."),
    RECORD_DOSE("언제 어떤 약을 드셨는지 말씀해 주세요."),
    COMBINATION("같이 먹을 약 이름을 알려주세요."),
    EXTRA_DOSE("더 드시려는 약 이름을 알려주세요."),
    SYMPTOM("어디가 어떻게 불편한지 말씀해 주세요."),
    OTHER("궁금한 점을 말씀해 주세요.");

    // 인사 문구에서 약 개수 뒤에 붙는 주제별 안내
    private final String guide;
}
