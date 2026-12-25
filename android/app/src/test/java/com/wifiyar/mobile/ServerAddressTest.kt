package com.wifiyar.mobile

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ServerAddressTest {
    @Test
    fun normalizesHttpsAddressAndTrailingSlash() {
        assertEquals("https://example.com/panel", ServerAddress.normalize(" https://Example.com/panel/// "))
    }

    @Test
    fun rejectsInsecureOrCredentialBearingAddresses() {
        assertNull(ServerAddress.normalize("http://example.com"))
        assertNull(ServerAddress.normalize("https://user:pass@example.com"))
        assertNull(ServerAddress.normalize("https://example.com?next=/admin"))
        assertNull(ServerAddress.normalize("https://example.com/#fragment"))
    }

    @Test
    fun buildsPanelRoutesWithoutDuplicatingSlashes() {
        assertEquals(
            "https://example.com/wifiyar/admin/pos",
            ServerAddress.route("https://example.com/wifiyar/", "/admin/pos")
        )
    }

    @Test
    fun allowsOnlyTheConfiguredHttpsOriginInsideWebView() {
        val base = "https://example.com/wifiyar"
        assertTrue(ServerAddress.isSameOrigin(base, "https://example.com/admin/"))
        assertFalse(ServerAddress.isSameOrigin(base, "https://other.example.com/admin/"))
        assertFalse(ServerAddress.isSameOrigin(base, "http://example.com/admin/"))
        assertFalse(ServerAddress.isSameOrigin(base, "https://example.com:8443/admin/"))
    }
}
