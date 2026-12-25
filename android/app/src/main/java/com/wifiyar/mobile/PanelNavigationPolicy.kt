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
        val base = runCatching { URI(baseUrl) }.getOrNull() ?: return NavigationTarget.BLOCK
        val target = runCatching { URI(targetUrl) }.getOrNull() ?: return NavigationTarget.BLOCK
        val scheme = target.scheme?.lowercase(Locale.ROOT) ?: return NavigationTarget.BLOCK

        if (scheme == "mailto" || scheme == "tel") return NavigationTarget.EXTERNAL
        if (scheme != "https") return NavigationTarget.BLOCK

        val baseHost = base.host?.lowercase(Locale.ROOT) ?: return NavigationTarget.BLOCK
        val targetHost = target.host?.lowercase(Locale.ROOT) ?: return NavigationTarget.BLOCK
        val basePort = if (base.port == -1) 443 else base.port
        val targetPort = if (target.port == -1) 443 else target.port

        return if (base.scheme.equals("https", ignoreCase = true) &&
            baseHost == targetHost && basePort == targetPort
        ) {
            NavigationTarget.INTERNAL
        } else {
            NavigationTarget.EXTERNAL
        }
    }

    fun isInternal(baseUrl: String, targetUrl: String): Boolean =
        classify(baseUrl, targetUrl) == NavigationTarget.INTERNAL
}
