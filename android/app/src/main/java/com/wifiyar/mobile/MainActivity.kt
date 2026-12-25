package com.wifiyar.mobile

import android.app.Activity
import android.app.AlertDialog
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.WindowInsets
import android.webkit.CookieManager
import android.webkit.DownloadListener
import android.webkit.SslErrorHandler
import android.webkit.URLUtil
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import android.webkit.ValueCallback
import java.util.Locale

/**
 * Persian-only WiFiYar client. Admin pages are rendered in an app-owned WebView;
 * server-side authentication, session expiry, CSRF, 2FA and RBAC remain authoritative.
 */
class MainActivity : Activity() {
    private lateinit var baseUrl: String
    private lateinit var root: LinearLayout
    private lateinit var homeView: ScrollView
    private lateinit var webView: WebView
    private lateinit var progress: ProgressBar
    private lateinit var pageLabel: TextView
    private var fileChooserCallback: ValueCallback<Array<Uri>>? = null

    private val preferences by lazy {
        getSharedPreferences(PREFS_NAME, MODE_PRIVATE)
    }

    override fun attachBaseContext(newBase: Context) {
        val locale = Locale.forLanguageTag("fa")
        val configuration = android.content.res.Configuration(newBase.resources.configuration).apply {
            setLocale(locale)
            setLayoutDirection(locale)
        }
        super.attachBaseContext(newBase.createConfigurationContext(configuration))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = Color.rgb(23, 23, 23)
        window.navigationBarColor = Color.rgb(23, 23, 23)
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)

        baseUrl = preferences.getString(KEY_SERVER_URL, "") ?: ""
        buildLayout()
        configureWebView()

        if (savedInstanceState != null) {
            val restored = webView.restoreState(savedInstanceState) != null
            if (restored && webView.url != null) showBrowser()
            else showHome()
        } else {
            showHome()
        }

        if (baseUrl.isBlank()) showServerDialog()
    }

    private fun buildLayout() {
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutDirection = View.LAYOUT_DIRECTION_RTL
            // Keep status/gesture-bar areas dark on Android 15 edge-to-edge windows.
            setBackgroundColor(Color.rgb(23, 23, 23))
        }
        root.setOnApplyWindowInsetsListener { view, insets ->
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                val bars = insets.getInsets(WindowInsets.Type.systemBars())
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            } else {
                @Suppress("DEPRECATION")
                view.setPadding(
                    insets.systemWindowInsetLeft,
                    insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight,
                    insets.systemWindowInsetBottom
                )
            }
            insets
        }

        val toolbar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            layoutDirection = View.LAYOUT_DIRECTION_RTL
            setPadding(dp(12), dp(6), dp(12), dp(6))
            setBackgroundColor(Color.rgb(23, 23, 23))
        }

        val title = TextView(this).apply {
            text = getString(R.string.app_name)
            textSize = 19f
            setTextColor(Color.WHITE)
            setTypeface(null, android.graphics.Typeface.BOLD)
        }
        toolbar.addView(title, LinearLayout.LayoutParams(0, dp(48), 1f))

        val settingsButton = toolbarButton(R.string.settings) { showServerDialog() }
        toolbar.addView(settingsButton)
        root.addView(toolbar)

        pageLabel = TextView(this).apply {
            textSize = 11f
            setTextColor(Color.rgb(90, 90, 90))
            setPadding(dp(12), dp(5), dp(12), dp(5))
            maxLines = 1
            ellipsize = android.text.TextUtils.TruncateAt.END
            text = if (baseUrl.isBlank()) getString(R.string.server_not_set) else baseUrl
        }
        root.addView(pageLabel)

        progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            progress = 0
            visibility = View.GONE
        }
        root.addView(progress, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, dp(3)
        ))

        homeView = ScrollView(this).apply {
            visibility = View.VISIBLE
            setBackgroundColor(Color.rgb(248, 248, 248))
            addView(buildHomeContent())
        }
        root.addView(homeView, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))

        webView = WebView(this).apply {
            visibility = View.GONE
            layoutDirection = View.LAYOUT_DIRECTION_LTR
            setBackgroundColor(Color.WHITE)
        }
        root.addView(webView, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))

        val nav = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutDirection = View.LAYOUT_DIRECTION_RTL
            gravity = Gravity.CENTER
            setPadding(dp(8), dp(5), dp(8), dp(5))
            setBackgroundColor(Color.rgb(238, 238, 238))
        }
        nav.addView(toolbarButton(R.string.back) { goBack() }, weightedButtonParams())
        nav.addView(toolbarButton(R.string.home) { showHome() }, weightedButtonParams())
        nav.addView(toolbarButton(R.string.reload) { reloadPage() }, weightedButtonParams())
        root.addView(nav)

        setContentView(root)
    }

    private fun buildHomeContent(): View {
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutDirection = View.LAYOUT_DIRECTION_RTL
            setPadding(dp(16), dp(16), dp(16), dp(18))
        }

        content.addView(TextView(this).apply {
            text = getString(R.string.home_intro)
            textSize = 16f
            setTextColor(Color.rgb(45, 45, 45))
            setPadding(dp(2), dp(4), dp(2), dp(12))
        })

        content.addView(TextView(this).apply {
            text = getString(R.string.current_server, if (baseUrl.isBlank()) getString(R.string.not_configured) else baseUrl)
            textSize = 12f
            setTextColor(Color.rgb(100, 100, 100))
            setPadding(dp(2), dp(2), dp(2), dp(14))
        })

        addPanelButton(content, R.string.dashboard, "/admin/")
        addPanelButton(content, R.string.pos, "/admin/pos")
        addPanelButton(content, R.string.shift, "/admin/shift")
        addPanelButton(content, R.string.floor, "/admin/floor")
        addPanelButton(content, R.string.seats, "/admin/seats")
        addPanelButton(content, R.string.queue, "/admin/queue")
        addPanelButton(content, R.string.sessions, "/admin/sessions")

        content.addView(TextView(this).apply {
            text = getString(R.string.security_note)
            textSize = 12f
            setTextColor(Color.rgb(100, 100, 100))
            setPadding(dp(2), dp(14), dp(2), dp(4))
        })
        return content
    }

    private fun configureWebView() {
        CookieManager.getInstance().setAcceptCookie(true)
        webView.settings.apply {
            javaScriptEnabled = true // WiFiYar admin pages use JavaScript for forms and live operations.
            domStorageEnabled = true
            databaseEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            javaScriptCanOpenWindowsAutomatically = false
            setSupportMultipleWindows(false)
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            cacheMode = WebSettings.LOAD_DEFAULT
            builtInZoomControls = true
            displayZoomControls = false
            setSupportZoom(true)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) safeBrowsingEnabled = true
        }
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, false)
        WebView.setWebContentsDebuggingEnabled(false)

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (!request.isForMainFrame) return false
                return handleTopLevelNavigation(request.url)
            }

            @Suppress("DEPRECATION")
            override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean {
                return handleTopLevelNavigation(Uri.parse(url))
            }

            override fun onPageStarted(view: WebView, url: String, favicon: android.graphics.Bitmap?) {
                pageLabel.text = url
                progress.visibility = View.VISIBLE
                progress.progress = 5
            }

            override fun onPageFinished(view: WebView, url: String) {
                pageLabel.text = url
                progress.progress = 100
                progress.visibility = View.GONE
            }

            override fun onReceivedError(
                view: WebView,
                request: WebResourceRequest,
                error: WebResourceError
            ) {
                if (request.isForMainFrame) {
                    progress.visibility = View.GONE
                    Toast.makeText(this@MainActivity, getString(R.string.page_load_failed), Toast.LENGTH_LONG).show()
                }
            }

            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: android.net.http.SslError) {
                // Never let users bypass certificate errors for the staff panel.
                handler.cancel()
                progress.visibility = View.GONE
                Toast.makeText(this@MainActivity, getString(R.string.ssl_error), Toast.LENGTH_LONG).show()
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(view: WebView, newProgress: Int) {
                progress.progress = newProgress
                progress.visibility = if (newProgress >= 100) View.GONE else View.VISIBLE
            }

            override fun onShowFileChooser(
                webView: WebView,
                callback: ValueCallback<Array<Uri>>,
                fileChooserParams: FileChooserParams
            ): Boolean {
                fileChooserCallback?.onReceiveValue(null)
                fileChooserCallback = callback
                return try {
                    val intent = fileChooserParams.createIntent().apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                    }
                    startActivityForResult(intent, FILE_CHOOSER_REQUEST)
                    true
                } catch (_: Exception) {
                    fileChooserCallback = null
                    callback.onReceiveValue(null)
                    Toast.makeText(this@MainActivity, getString(R.string.file_picker_unavailable), Toast.LENGTH_SHORT).show()
                    false
                }
            }
        }

        webView.setDownloadListener(DownloadListener { url, userAgent, contentDisposition, mimeType, _ ->
            downloadFile(url, userAgent, contentDisposition, mimeType)
        })
    }

    private fun handleTopLevelNavigation(uri: Uri): Boolean {
        val target = uri.toString()
        return when (PanelNavigationPolicy.classify(baseUrl, target)) {
            NavigationTarget.INTERNAL -> false
            NavigationTarget.EXTERNAL -> {
                openExternal(uri)
                true
            }
            NavigationTarget.BLOCK -> {
                Toast.makeText(this, getString(R.string.navigation_blocked), Toast.LENGTH_SHORT).show()
                true
            }
        }
    }

    private fun openExternal(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri))
        } catch (_: Exception) {
            Toast.makeText(this, getString(R.string.external_app_unavailable), Toast.LENGTH_SHORT).show()
        }
    }

    private fun downloadFile(url: String, userAgent: String, contentDisposition: String?, mimeType: String?) {
        val uri = Uri.parse(url)
        if (PanelNavigationPolicy.classify(baseUrl, url) != NavigationTarget.INTERNAL) {
            Toast.makeText(this, getString(R.string.download_blocked), Toast.LENGTH_SHORT).show()
            return
        }
        try {
            val request = DownloadManager.Request(uri)
                .setTitle(URLUtil.guessFileName(url, contentDisposition, mimeType))
                .setMimeType(mimeType)
                .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                .setDestinationInExternalPublicDir(
                    Environment.DIRECTORY_DOWNLOADS,
                    URLUtil.guessFileName(url, contentDisposition, mimeType)
                )
                .addRequestHeader("User-Agent", userAgent)
            CookieManager.getInstance().getCookie(url)?.let { request.addRequestHeader("Cookie", it) }
            val manager = getSystemService(DOWNLOAD_SERVICE) as DownloadManager
            manager.enqueue(request)
            Toast.makeText(this, getString(R.string.download_started), Toast.LENGTH_SHORT).show()
        } catch (_: Exception) {
            Toast.makeText(this, getString(R.string.download_failed), Toast.LENGTH_LONG).show()
        }
    }

    private fun addPanelButton(parent: LinearLayout, labelId: Int, route: String) {
        val button = Button(this).apply {
            text = getString(labelId)
            textSize = 15f
            isAllCaps = false
            minHeight = dp(52)
            setPadding(dp(12), dp(8), dp(12), dp(8))
            setOnClickListener { openPanel(route) }
        }
        parent.addView(button, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(7) })
    }

    private fun openPanel(route: String) {
        if (baseUrl.isBlank()) {
            showServerDialog()
            return
        }
        val url = ServerAddress.route(baseUrl, route)
        if (!PanelNavigationPolicy.isInternal(baseUrl, url)) {
            Toast.makeText(this, getString(R.string.invalid_server), Toast.LENGTH_LONG).show()
            return
        }
        showBrowser()
        webView.loadUrl(url)
    }

    private fun showHome() {
        webView.stopLoading()
        webView.visibility = View.GONE
        homeView.visibility = View.VISIBLE
        progress.visibility = View.GONE
        pageLabel.text = if (baseUrl.isBlank()) getString(R.string.server_not_set) else baseUrl
    }

    private fun showBrowser() {
        homeView.visibility = View.GONE
        webView.visibility = View.VISIBLE
    }

    private fun goBack() {
        if (webView.visibility == View.VISIBLE && webView.canGoBack()) {
            webView.goBack()
        } else {
            showHome()
        }
    }

    private fun reloadPage() {
        if (webView.visibility == View.VISIBLE && webView.url != null) {
            webView.reload()
        } else if (baseUrl.isNotBlank()) {
            openPanel("/admin/")
        } else {
            showServerDialog()
        }
    }

    private fun showServerDialog() {
        val input = EditText(this).apply {
            hint = getString(R.string.server_address_hint)
            setSingleLine(true)
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI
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
                pageLabel.text = baseUrl
                homeView.removeAllViews()
                homeView.addView(buildHomeContent())
                dialog.dismiss()
                webView.clearHistory()
                showHome()
                Toast.makeText(this, getString(R.string.server_saved), Toast.LENGTH_SHORT).show()
            }
        }
        dialog.show()
    }

    @Suppress("DEPRECATION")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != FILE_CHOOSER_REQUEST) return
        val callback = fileChooserCallback ?: return
        fileChooserCallback = null
        val result = if (resultCode == RESULT_OK && data != null) {
            val uris = mutableListOf<Uri>()
            data.clipData?.let { clip ->
                for (i in 0 until clip.itemCount) uris.add(clip.getItemAt(i).uri)
            } ?: data.data?.let(uris::add)
            uris.takeIf { it.isNotEmpty() }?.toTypedArray()
        } else null
        callback.onReceiveValue(result)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        webView.saveState(outState)
        super.onSaveInstanceState(outState)
    }

    override fun onPause() {
        CookieManager.getInstance().flush()
        webView.onPause()
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        webView.onResume()
    }

    override fun onDestroy() {
        fileChooserCallback?.onReceiveValue(null)
        fileChooserCallback = null
        webView.stopLoading()
        webView.webChromeClient = null
        webView.webViewClient = WebViewClient()
        webView.destroy()
        super.onDestroy()
    }

    @Suppress("DEPRECATION")
    override fun onBackPressed() {
        goBack()
    }

    private fun toolbarButton(labelId: Int, action: () -> Unit): Button =
        Button(this).apply {
            text = getString(labelId)
            textSize = 12f
            isAllCaps = false
            minHeight = dp(42)
            setPadding(dp(8), dp(4), dp(8), dp(4))
            setOnClickListener { action() }
        }

    private fun weightedButtonParams() = LinearLayout.LayoutParams(
        0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f
    ).apply { marginStart = dp(4); marginEnd = dp(4) }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    companion object {
        private const val PREFS_NAME = "wifiyar_app"
        private const val KEY_SERVER_URL = "server_url"
        private const val FILE_CHOOSER_REQUEST = 2301
    }
}
