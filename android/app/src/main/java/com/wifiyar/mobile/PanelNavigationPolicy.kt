package com.wifiyar.mobile

import java.net.URI
import java.util.Locale

enum class NavigationTarget {
    INTERNAL,
    EXTERNAL,
    BLOCK
}

/**
 * Top-level browser navigation policy: stay inside the configured WiFiYar HTTPS origin.
 * External HTTPS links are handed to Android; insecure and unsupported schemes are blocked.
 */
object PanelNavigationPolicy {
    fun classify(baseUrl: String, targetUrl: String): NavigationTarget {
        val normalizedBase = ServerAddress.normalize(baseUrl) ?: return NavigationTarget.BLOCK
        val base = runCatching { URI(normalizedBase) }.getOrNull() ?: return NavigationTarget.BLOCK
        val target = runCatching { URI(targetUrl) }.getOrNull() ?: return NavigationTarget.BLOCK

        if (target.rawUserInfo != null) return NavigationTarget.BLOCK

        val scheme = target.scheme?.lowercase(Locale.ROOT) ?: return NavigationTarget.BLOCK
        if (scheme == "mailto" || scheme == "tel") {
            val targetPart = target.rawSchemeSpecificPart ?: return NavigationTarget.BLOCK
            return if (target.isOpaque && targetPart.isNotBlank() &&
                targetPart.none { Character.isISOControl(it) }
            ) NavigationTarget.EXTERNAL else NavigationTarget.BLOCK
        }

        if (scheme != "https" || target.isOpaque) return NavigationTarget.BLOCK
        val targetHost = target.host?.lowercase(Locale.ROOT) ?: return NavigationTarget.BLOCK
        val targetAuthority = target.rawAuthority ?: return NavigationTarget.BLOCK
        if (targetHost.isBlank() || targetAuthority.endsWith(':')) return NavigationTarget.BLOCK
        if (target.port != -1 && target.port !in 1..65535) return NavigationTarget.BLOCK

        val baseHost = base.host?.lowercase(Locale.ROOT) ?: return NavigationTarget.BLOCK
        val basePort = if (base.port == -1) 443 else base.port
        val targetPort = if (target.port == -1) 443 else target.port

        return if (baseHost == targetHost && basePort == targetPort) {
            NavigationTarget.INTERNAL
        } else {
            NavigationTarget.EXTERNAL
        }
    }

    fun isInternal(baseUrl: String, targetUrl: String): Boolean =
        classify(baseUrl, targetUrl) == NavigationTarget.INTERNAL

    /**
     * A second-line guard for main-frame requests that bypass shouldOverrideUrlLoading,
     * including WebView POST navigations and redirects.
     */
    fun shouldBlockMainFrameRequest(baseUrl: String, targetUrl: String): Boolean =
        classify(baseUrl, targetUrl) != NavigationTarget.INTERNAL

    /**
     * Keep download names inside the Downloads directory and remove control/path characters.
     * Persian and other Unicode letters are intentionally preserved.
     */
    fun safeDownloadFileName(candidate: String): String {
        val cleaned = buildString {
            candidate.forEach { character ->
                append(
                    if (Character.isISOControl(character) || character in FORBIDDEN_FILE_NAME_CHARS) {
                        '_'
                    } else {
                        character
                    }
                )
            }
        }.trim().trimStart('.', '_').trimEnd('.').take(MAX_FILE_NAME_LENGTH)

        return cleaned.ifBlank { "download" }
    }

    private const val MAX_FILE_NAME_LENGTH = 120
    private const val FORBIDDEN_FILE_NAME_CHARS = "/\\:*?\"<>|"
}
