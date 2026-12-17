package com.yoyak.common.auth;

import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUserRepository;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.util.StringUtils;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.List;

@RequiredArgsConstructor
public class DeviceTokenAuthenticationFilter extends OncePerRequestFilter {

    public static final String DEVICE_TOKEN_HEADER = "X-Device-Token";

    private final DeviceUserRepository deviceUserRepository;
    private final DeviceTokenProvider deviceTokenProvider;

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain filterChain) throws ServletException, IOException {

        String rawToken = request.getHeader(DEVICE_TOKEN_HEADER);

        if (StringUtils.hasText(rawToken)) {
            deviceUserRepository.findByDeviceTokenHash(deviceTokenProvider.hash(rawToken))
                .ifPresent(deviceUser -> {
                    UsernamePasswordAuthenticationToken authenticationToken =
                        new UsernamePasswordAuthenticationToken(deviceUser.getId(), null, List.of());
                    SecurityContextHolder.getContext().setAuthentication(authenticationToken);
                });
        }

        filterChain.doFilter(request, response);

    }

}
