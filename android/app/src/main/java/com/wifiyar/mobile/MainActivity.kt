package com.wifiyar.mobile

import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {
    private lateinit var webView: WebView
    private lateinit var statusView: TextView
    private lateinit var baseUrl: String

    private val preferences by lazy {
        getSharedPreferences("wifiyar_app", MODE_PRIVATE)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = Color.rgb(23, 23, 23)
        window.navigationBarColor = Color.rgb(23, 23, 23)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.WHITE)
        }

        val toolbar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(14), dp(8), dp(10), dp(8))
            setBackgroundColor(Color.rgb(23, 23, 23))
        }

        val title = TextView(this).apply {
            text = getString(R.string.app_name)
            textSize = 19f
            setTextColor(Color.WHITE)
            setTypeface(null, android.graphics.Typeface.BOLD)
        }
        toolbar.addView(title, LinearLayout.LayoutParams(0, dp(44), 1f))

        val settingsButton = Button(this).apply {
            text = getString(R.string.settings)
            textSize = 12f
            isAllCaps = false
            setOnClickListener { showServerDialog() }
        }
        toolbar.addView(settingsButton, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)
        ))

        val shortcutsScroll = HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            setBackgroundColor(Color.rgb(245, 245, 245))
        }
        val shortcuts = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(6), dp(3), dp(6), dp(3))
        }

        addShortcut(shortcuts, R.string.dashboard, "/admin/")
        addShortcut(shortcuts, R.string.pos, "/admin/pos")
        addShortcut(shortcuts, R.string.shift, "/admin/shift")
        addShortcut(shortcuts, R.string.seats, "/admin/seats")
        addShortcut(shortcuts, R.string.queue, "/admin/queue")
        addShortcut(shortcuts, R.string.sessions, "/admin/sessions")
        shortcutsScroll.addView(shortcuts)
        root.addView(toolbar)
        root.addView(shortcutsScroll)

        webView = WebView(this).apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
            )
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.loadsImagesAutomatically = true
            settings.javaScriptCanOpenWindowsAutomatically = false
            settings.setSupportMultipleWindows(false)
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            settings.cacheMode = WebSettings.LOAD_DEFAULT
            CookieManager.getInstance().setAcceptCookie(true)
            CookieManager.getInstance().setAcceptThirdPartyCookies(this, false)
            webChromeClient = WebChromeClient()
            webViewClient = createWebViewClient()
        }

        statusView = TextView(this).apply {
            text = getString(R.string.server_not_set)
            textSize = 12f
            setTextColor(Color.DKGRAY)
            setPadding(dp(12), dp(8), dp(12), dp(8))
            setBackgroundColor(Color.rgb(248, 248, 248))
        }

        root.addView(webView)
        root.addView(statusView)
        setContentView(root)

        val saved = preferences.getString(KEY_SERVER_URL, null)
        baseUrl = saved ?: ""
        if (baseUrl.isBlank()) {
            showServerDialog()
        } else {
            openPanel("/admin/")
        }
    }

    private fun createWebViewClient(): WebViewClient = object : WebViewClient() {
        override fun shouldOverrideUrlLoading(
            view: WebView?,
            request: WebResourceRequest?
        ): Boolean {
            val url = request?.url?.toString() ?: return false
            return routeNavigation(url)
        }

        @Suppress("DEPRECATION")
        override fun shouldOverrideUrlLoading(view: WebView?, url: String?): Boolean {
            return url?.let(::routeNavigation) ?: false
        }

        override fun onPageStarted(view: WebView?, url: String?, favicon: android.graphics.Bitmap?) {
            statusView.text = getString(R.string.loading)
        }

        override fun onPageFinished(view: WebView?, url: String?) {
            CookieManager.getInstance().flush()
            statusView.text = getString(R.string.ready)
        }

        override fun onReceivedError(
            view: WebView?,
            request: WebResourceRequest?,
            error: WebResourceError?
        ) {
            if (request?.isForMainFrame == true) {
                statusView.text = getString(R.string.connection_error)
            }
        }
    }

    private fun routeNavigation(url: String): Boolean {
        val uri = runCatching { Uri.parse(url) }.getOrNull() ?: return true
        val scheme = uri.scheme?.lowercase()
        if (scheme == "https" && baseUrl.isNotBlank() &&
            ServerAddress.isSameOrigin(baseUrl, url)
        ) {
            return false
        }

        if (scheme == "https" || scheme == "mailto" || scheme == "tel") {
            openExternal(uri)
        }
        // Block file:, content:, javascript: and unknown schemes.
        return true
    }

    private fun openExternal(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, getString(R.string.connection_error), Toast.LENGTH_SHORT).show()
        }
    }

    private fun addShortcut(parent: LinearLayout, labelId: Int, route: String) {
        val button = Button(this).apply {
            text = getString(labelId)
            textSize = 12f
            isAllCaps = false
            minHeight = dp(42)
            setPadding(dp(8), 0, dp(8), 0)
            setOnClickListener { openPanel(route) }
        }
        parent.addView(button, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)
        ))
    }

    private fun openPanel(route: String) {
        if (baseUrl.isBlank()) {
            showServerDialog()
            return
        }
        statusView.text = getString(R.string.loading)
        webView.loadUrl(ServerAddress.route(baseUrl, route))
    }

    private fun showServerDialog() {
        val input = EditText(this).apply {
            hint = getString(R.string.server_address_hint)
            setSingleLine(true)
            inputType = android.text.InputType.TYPE_CLASS_TEXT or
                android.text.InputType.TYPE_TEXT_VARIATION_URI
            setText(baseUrl)
            selectAll()
        }

        val dialog = AlertDialog.Builder(this)
            .setTitle(getString(R.string.server_address))
            .setView(input)
            .setPositiveButton(getString(R.string.save), null)
            .setNegativeButton(getString(R.string.cancel), null)
            .create()

        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val normalized = ServerAddress.normalize(input.text.toString())
                if (normalized == null) {
                    input.error = getString(R.string.invalid_server)
                    return@setOnClickListener
                }

                baseUrl = normalized
                preferences.edit().putString(KEY_SERVER_URL, baseUrl).apply()
                dialog.dismiss()
                Toast.makeText(this, getString(R.string.server_saved), Toast.LENGTH_SHORT).show()
                openPanel("/admin/")
            }
        }
        dialog.show()
    }

    override fun onBackPressed() {
        if (::webView.isInitialized && webView.canGoBack()) {
            webView.goBack()
        } else {
            super.onBackPressed()
        }
    }

    override fun onPause() {
        if (::webView.isInitialized) {
            CookieManager.getInstance().flush()
            webView.onPause()
        }
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        if (::webView.isInitialized) webView.onResume()
    }

    override fun onDestroy() {
        if (::webView.isInitialized) {
            CookieManager.getInstance().flush()
            webView.stopLoading()
            webView.destroy()
        }
        super.onDestroy()
    }

    private fun dp(value: Int): Int =
        (value * resources.displayMetrics.density).toInt()

    companion object {
        private const val KEY_SERVER_URL = "server_url"
    }
}
