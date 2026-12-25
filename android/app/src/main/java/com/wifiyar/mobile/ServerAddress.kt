package com.wifiyar.mobile

import java.net.URI
import java.util.Locale

/**
 * Small, platform-independent URL policy for the WebView wrapper.
 *
 * Credentials must only be sent to HTTPS. A configured base URL may include
 * a context path (for example https://example.com/wifiyar).
 */
object ServerAddress {
    fun normalize(input: String): String? {
        val raw = input.trim()
        if (raw.isEmpty()) return null

        val uri = runCatching { URI(raw) }.getOrNull() ?: return null
        val scheme = uri.scheme?.lowercase(Locale.ROOT) ?: return null
        val host = uri.host ?: return null

        if (scheme != "https") return null
        if (uri.rawUserInfo != null || uri.rawQuery != null || uri.rawFragment != null) return null
        if (host.isBlank()) return null
        if (uri.port != -1 && uri.port !in 1..65535) return null

        val path = (uri.rawPath ?: "").trimEnd('/')
        val normalized = runCatching {
            URI(scheme, null, host.lowercase(Locale.ROOT), uri.port, path, null, null).toASCIIString()
        }.getOrNull() ?: return null

        return normalized.trimEnd('/')
    }

    fun route(baseUrl: String, path: String): String {
        val suffix = if (path.startsWith('/')) path else "/$path"
        return baseUrl.trimEnd('/') + suffix
    }

    fun isSameOrigin(baseUrl: String, targetUrl: String): Boolean {
        val base = runCatching { URI(baseUrl) }.getOrNull() ?: return false
        val target = runCatching { URI(targetUrl) }.getOrNull() ?: return false
        if (!target.scheme.equals("https", ignoreCase = true)) return false
        if (!base.scheme.equals(target.scheme, ignoreCase = true)) return false
        if (!base.host.equals(target.host, ignoreCase = true)) return false
        return effectivePort(base) == effectivePort(target)
    }

    private fun effectivePort(uri: URI): Int =
        if (uri.port == -1) 443 else uri.port
}
