package com.yoyak.common.client;

public record AiHealthResponse(

    String status,
    Components components,
    String version
) {

    public record Components(
        String postgres,
        String neo4j,
        String openaiKey
    ) {
    }
}
