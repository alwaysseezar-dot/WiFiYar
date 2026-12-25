package com.wifiyar.mobile

import java.net.URI
import java.util.Locale

/**
 * URL policy for the WiFiYar panel client.
 * Staff credentials and session cookies must only travel to HTTPS destinations.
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
        if (uri.path?.contains("//") == true) return null

        val decodedPath = (uri.path ?: "").trimEnd('/')
        val normalized = runCatching {
            URI(scheme, null, host.lowercase(Locale.ROOT), uri.port, decodedPath, null, null).toASCIIString()
        }.getOrNull() ?: return null

        return normalized.trimEnd('/')
    }

    fun route(baseUrl: String, path: String): String {
        val suffix = if (path.startsWith('/')) path else "/$path"
        return baseUrl.trimEnd('/') + suffix
    }
}
