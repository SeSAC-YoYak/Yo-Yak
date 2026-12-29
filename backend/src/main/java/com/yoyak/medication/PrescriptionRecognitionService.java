package com.yoyak.medication;

import com.yoyak.common.client.AiServerClient;
import com.yoyak.common.client.PrescriptionRecognitionResult;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import java.io.IOException;
import java.util.Arrays;
import java.util.List;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

@Slf4j
@Service
@RequiredArgsConstructor
public class PrescriptionRecognitionService {

    private static final byte[] JPEG_SIGNATURE = {(byte) 0xFF, (byte) 0xD8, (byte) 0xFF};
    private static final byte[] PNG_SIGNATURE = {(byte) 0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'};

    private final AiServerClient aiServerClient;
    private final RegistrationDraftService registrationDraftService;

    // @Transactional을 붙이지 않는다. AI를 최대 25초 기다리는 동안 DB 연결을 잡고 있지 않게 저장만 따로 묶는다
    public PrescriptionRecognizeResponse recognize(Long deviceUserId, Long targetUserId, List<MultipartFile> images) {
        // 권한이 없으면 사진을 AI 서버로 보내기 전에 끝낸다
        Long resolvedTargetUserId = registrationDraftService.resolveTargetUserId(deviceUserId, targetUserId);
        byte[] image = readSingleImage(images);

        PrescriptionRecognitionResult result = aiServerClient.recognizePrescription(image, detectMediaType(image));
        Long draftId = registrationDraftService.saveRecognition(deviceUserId, resolvedTargetUserId, result);

        // 약 이름과 인식 결과는 남기지 않는다 (NFR-002)
        log.info("약봉투 인식 완료: draftId={}, medicationCount={}", draftId, result.medications().size());
        return new PrescriptionRecognizeResponse(draftId, result.dispensedDate(), result.medications());
    }

    private byte[] readSingleImage(List<MultipartFile> images) {
        if (images == null || images.size() != 1) {
            throw new BusinessException(ErrorCode.INVALID_IMAGE);
        }
        try {
            return images.getFirst().getBytes();
        } catch (IOException exception) {
            throw new BusinessException(ErrorCode.INVALID_IMAGE);
        }
    }

    // 파일 이름이나 신고한 형식은 믿지 않고 파일 앞부분으로 확인한다
    private MediaType detectMediaType(byte[] image) {
        if (startsWith(image, JPEG_SIGNATURE)) {
            return MediaType.IMAGE_JPEG;
        }
        if (startsWith(image, PNG_SIGNATURE)) {
            return MediaType.IMAGE_PNG;
        }
        throw new BusinessException(ErrorCode.INVALID_IMAGE);
    }

    private static boolean startsWith(byte[] image, byte[] signature) {
        return image.length >= signature.length
            && Arrays.equals(image, 0, signature.length, signature, 0, signature.length);
    }
}
