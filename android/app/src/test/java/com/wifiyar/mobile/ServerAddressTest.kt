package com.wifiyar.mobile

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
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
    fun rejectsInvalidPortsAndAmbiguousAuthorities() {
        assertNull(ServerAddress.normalize("https://example.com:"))
        assertNull(ServerAddress.normalize("https://example.com:0"))
        assertNull(ServerAddress.normalize("https://example.com:65536"))
        assertNull(ServerAddress.normalize("https://example.com:abc"))
    }

    @Test
    fun rejectsTraversalAndEncodedPathSeparators() {
        assertNull(ServerAddress.normalize("https://example.com/base/../admin"))
        assertNull(ServerAddress.normalize("https://example.com/%2e%2e/admin"))
        assertNull(ServerAddress.normalize("https://example.com/a%2fb"))
        assertNull(ServerAddress.normalize("https://example.com/a%5cb"))
        assertNull(ServerAddress.normalize("https://example.com/a\\b"))
    }

    @Test
    fun buildsPanelRoutesWithoutDuplicatingSlashes() {
        assertEquals(
            "https://example.com/wifiyar/admin/pos",
            ServerAddress.route("https://example.com/wifiyar/", "/admin/pos")
        )
    }

    @Test
    fun rejectsRoutesOutsideTheConfiguredOriginOrWithTraversal() {
        assertThrows(IllegalArgumentException::class.java) {
            ServerAddress.route("https://example.com", "//evil.example/path")
        }
        assertThrows(IllegalArgumentException::class.java) {
            ServerAddress.route("https://example.com", "/admin/../login")
        }
        assertThrows(IllegalArgumentException::class.java) {
            ServerAddress.route("http://example.com", "/admin/")
        }
    }
}
