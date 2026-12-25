package com.wifiyar.mobile

import org.junit.Assert.assertEquals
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
    fun allowsTelephoneAndMailLinksToUseTheirNativeHandlers() {
        assertEquals(NavigationTarget.EXTERNAL, PanelNavigationPolicy.classify(base, "tel:+981234"))
        assertEquals(NavigationTarget.EXTERNAL, PanelNavigationPolicy.classify(base, "mailto:help@example.com"))
    }
}
