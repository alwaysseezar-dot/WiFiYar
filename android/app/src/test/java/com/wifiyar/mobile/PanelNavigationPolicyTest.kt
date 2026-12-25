package com.wifiyar.mobile

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PanelNavigationPolicyTest {
    private val base = "https://portal.example.com"

    @Test
    fun keepsConfiguredHttpsOriginInsideApp() {
        assertEquals(
            NavigationTarget.INTERNAL,
            PanelNavigationPolicy.classify(base, "https://portal.example.com/admin/pos")
        )
        assertEquals(
            NavigationTarget.INTERNAL,
            PanelNavigationPolicy.classify(base, "https://PORTAL.example.com:443/admin/")
        )
    }

    @Test
    fun sendsDifferentHttpsOriginsOutsideTheApp() {
        assertEquals(
            NavigationTarget.EXTERNAL,
            PanelNavigationPolicy.classify(base, "https://payment.example.net/pay")
        )
        assertEquals(
            NavigationTarget.EXTERNAL,
            PanelNavigationPolicy.classify(base, "https://portal.example.com:8443/admin/")
        )
    }

    @Test
    fun secondLayerBlocksNonInternalMainFrameRequests() {
        assertFalse(PanelNavigationPolicy.shouldBlockMainFrameRequest(
            base,
            "https://portal.example.com/admin/pos"
        ))
        assertTrue(PanelNavigationPolicy.shouldBlockMainFrameRequest(
            base,
            "https://outside.example.net/submit"
        ))
        assertTrue(PanelNavigationPolicy.shouldBlockMainFrameRequest(
            base,
            "http://portal.example.com/admin/"
        ))
    }

    @Test
    fun blocksInsecureAndUnsupportedSchemes() {
        assertEquals(
            NavigationTarget.BLOCK,
            PanelNavigationPolicy.classify(base, "http://portal.example.com/admin/")
        )
        assertEquals(
            NavigationTarget.BLOCK,
            PanelNavigationPolicy.classify(base, "javascript:alert(1)")
        )
        assertEquals(
            NavigationTarget.BLOCK,
            PanelNavigationPolicy.classify(base, "file:///etc/passwd")
        )
    }

    @Test
    fun blocksCredentialBearingAndMalformedHttpsUrls() {
        assertEquals(
            NavigationTarget.BLOCK,
            PanelNavigationPolicy.classify(base, "https://staff@portal.example.com/admin/")
        )
        assertEquals(
            NavigationTarget.BLOCK,
            PanelNavigationPolicy.classify(base, "https://portal.example.com:0/admin/")
        )
        assertEquals(
            NavigationTarget.BLOCK,
            PanelNavigationPolicy.classify(base, "https://portal.example.com:/admin/")
        )
        assertEquals(
            NavigationTarget.BLOCK,
            PanelNavigationPolicy.classify(base, "https:///admin/")
        )
    }

    @Test
    fun blocksAnInvalidConfiguredBaseAddress() {
        assertEquals(
            NavigationTarget.BLOCK,
            PanelNavigationPolicy.classify("http://portal.example.com", "https://portal.example.com/admin/")
        )
        assertEquals(
            NavigationTarget.BLOCK,
            PanelNavigationPolicy.classify("https://user@portal.example.com", "https://portal.example.com/admin/")
        )
    }

    @Test
    fun allowsTelephoneAndMailLinksToUseTheirNativeHandlers() {
        assertEquals(NavigationTarget.EXTERNAL, PanelNavigationPolicy.classify(base, "tel:+981234"))
        assertEquals(NavigationTarget.EXTERNAL, PanelNavigationPolicy.classify(base, "mailto:help@example.com"))
    }

    @Test
    fun sanitizesDownloadFileNamesWithoutDroppingUnicode() {
        assertEquals(
            "report_2026.pdf",
            PanelNavigationPolicy.safeDownloadFileName("../report:2026.pdf")
        )
        assertEquals(
            "گزارش_روزانه.pdf",
            PanelNavigationPolicy.safeDownloadFileName("گزارش/روزانه.pdf")
        )
        assertEquals("download", PanelNavigationPolicy.safeDownloadFileName(".."))
        assertEquals("safe_name.txt", PanelNavigationPolicy.safeDownloadFileName("safe\u0000name.txt"))
    }
}
