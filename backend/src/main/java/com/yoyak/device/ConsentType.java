package com.yoyak.device;

public enum ConsentType {
    TERMS,
    PRIVACY,
    SENSITIVE,
    GUARDIAN_SHARE;

    public boolean isRequired() {
        return this != GUARDIAN_SHARE;
    }
}

