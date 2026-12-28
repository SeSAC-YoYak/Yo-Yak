package com.yoyak.chat.dto;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import java.io.IOException;
import java.util.Set;
import org.springframework.http.MediaType;
import org.springframework.web.multipart.MultipartFile;

// CHT-02 약 상자 사진. JPG·PNG 1장, 10MB (크기는 application.yml의 multipart 설정이 먼저 막는다)
// NFR-002: 메모리에서만 다루고 저장하지 않는다
public record ChatImage(byte[] bytes, MediaType contentType) {

    private static final Set<String> ALLOWED_TYPES =
        Set.of(MediaType.IMAGE_JPEG_VALUE, MediaType.IMAGE_PNG_VALUE);

    // 사진 칸이 없거나 비어 있으면 null
    public static ChatImage from(MultipartFile file) {
        if (file == null || file.isEmpty()) {
            return null;
        }
        String contentType = file.getContentType();
        if (contentType == null || !ALLOWED_TYPES.contains(contentType)) {
            throw new BusinessException(ErrorCode.INVALID_IMAGE);
        }
        try {
            return new ChatImage(file.getBytes(), MediaType.parseMediaType(contentType));
        } catch (IOException exception) {
            throw new BusinessException(ErrorCode.INVALID_IMAGE);
        }
    }
}
