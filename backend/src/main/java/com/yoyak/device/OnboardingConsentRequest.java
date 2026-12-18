package com.yoyak.device;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.PastOrPresent;
import jakarta.validation.constraints.Size;

import java.time.LocalDate;
import java.util.EnumMap;
import java.util.Map;

public record OnboardingConsentRequest (
    @NotBlank
    @Size(max=20)
    String termsVersion,
    @NotNull
    @Valid
    Consents consents,
    @NotBlank
    @Size(max = 50)
    String name,
    @NotNull
    @PastOrPresent
    LocalDate birthDate
) {

    public record Consents(
        @NotNull
        Boolean terms,
        @NotNull
        Boolean privacy,
        @NotNull
        Boolean sensitive,
        @NotNull
        Boolean guardianShare

    ) {

        public Map<ConsentType, Boolean> toMap() {
            Map<ConsentType, Boolean> consentMap = new EnumMap<>(ConsentType.class);
            consentMap.put(ConsentType.TERMS, terms);
            consentMap.put(ConsentType.PRIVACY, privacy);
            consentMap.put(ConsentType.SENSITIVE, sensitive);
            consentMap.put(ConsentType.GUARDIAN_SHARE, guardianShare);
            return consentMap;
        }

    }

}
