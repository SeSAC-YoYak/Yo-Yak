package com.yoyak.common.exception;

import static org.hamcrest.Matchers.nullValue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

class GlobalExceptionHandlerTest {

    private MockMvc mockMvc;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.standaloneSetup(new TestController())
            .setControllerAdvice(new GlobalExceptionHandler())
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
    }

    @Test
    @DisplayName("BusinessException은 ErrorCode의 상태 코드·문구·errorCode로 응답한다")
    void businessException() throws Exception {
        mockMvc.perform(get("/test/business"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.success").value(false))
            .andExpect(jsonPath("$.data").value(nullValue()))
            .andExpect(jsonPath("$.message").value("초대 코드를 다시 확인해 주세요."))
            .andExpect(jsonPath("$.errorCode").value("INVITE_CODE_INVALID"));
    }

    @Test
    @DisplayName("입력 값 오류는 400 INVALID_INPUT으로 응답한다")
    void invalidInput() throws Exception {
        mockMvc.perform(get("/test/param"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.message").value("입력 값을 확인해 주세요."))
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("처리하지 못한 오류는 500, 내부 내용 없이 '잠시 후 다시 시도해 주세요.'로 응답하고 errorCode를 뺀다")
    void unexpectedException() throws Exception {
        mockMvc.perform(get("/test/unexpected"))
            .andExpect(status().isInternalServerError())
            .andExpect(jsonPath("$.success").value(false))
            .andExpect(jsonPath("$.message").value("잠시 후 다시 시도해 주세요."))
            .andExpect(jsonPath("$.errorCode").doesNotExist());
    }

    @RestController
    static class TestController {

        @GetMapping("/test/business")
        void business() {
            throw new BusinessException(ErrorCode.INVITE_CODE_INVALID);
        }

        @GetMapping("/test/param")
        void param(@RequestParam int count) {
        }

        @GetMapping("/test/unexpected")
        void unexpected() {
            throw new IllegalStateException("테스트용 내부 오류");
        }
    }
}
