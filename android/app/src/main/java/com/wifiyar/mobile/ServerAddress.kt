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
        val authority = uri.rawAuthority ?: return null

        if (uri.isOpaque || scheme != "https") return null
        if (uri.rawUserInfo != null || uri.rawQuery != null || uri.rawFragment != null) return null
        if (host.isBlank() || authority.endsWith(':')) return null
        if (uri.port != -1 && uri.port !in 1..65535) return null

        val rawPath = uri.rawPath ?: ""
        val path = uri.path ?: ""
        if (path.any { it == '\\' || Character.isISOControl(it) }) return null
        if (ENCODED_SEPARATOR.containsMatchIn(rawPath)) return null
        if (path.split('/').any { it == "." || it == ".." }) return null

        val normalizedPath = path.trimEnd('/')
        return runCatching {
            URI(
                scheme,
                null,
                host.lowercase(Locale.ROOT),
                uri.port,
                normalizedPath,
                null,
                null
            ).toASCIIString().trimEnd('/')
        }.getOrNull()
    }

    fun route(baseUrl: String, path: String): String {
        val normalizedBase = normalize(baseUrl)
            ?: throw IllegalArgumentException("Base URL must be a valid HTTPS server address.")
        val suffix = if (path.startsWith('/')) path else "/$path"
        val routeUri = runCatching { URI(suffix) }.getOrNull()
        require(
            routeUri != null &&
                !routeUri.isAbsolute &&
                routeUri.rawAuthority == null &&
                routeUri.rawQuery == null &&
                routeUri.rawFragment == null &&
                !suffix.startsWith("//") &&
                !suffix.contains('\\') &&
                suffix.split('/').none { it == "." || it == ".." }
        ) { "Route must be a safe absolute path on the configured server." }
        return normalizedBase + suffix
    }

    private val ENCODED_SEPARATOR = Regex("(?i)%2f|%5c")
}
