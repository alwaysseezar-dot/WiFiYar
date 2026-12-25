package com.wifiyar.mobile

import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.util.Locale

/**
 * A tiny launcher for the existing WiFiYar staff pages.
 *
 * Authentication and permissions stay in the website. Panel links are opened
 * in Chrome so the app does not duplicate or store website login credentials.
 */
class MainActivity : Activity() {
    private lateinit var serverLabel: TextView
    private lateinit var baseUrl: String

    private val preferences by lazy {
        getSharedPreferences(PREFS_NAME, MODE_PRIVATE)
    }

    override fun attachBaseContext(newBase: Context) {
        val language = newBase.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .getString(KEY_LANGUAGE, null)

        if (language.isNullOrBlank()) {
            super.attachBaseContext(newBase)
            return
        }

        val locale = Locale.forLanguageTag(language)
        Locale.setDefault(locale)
        val configuration = Configuration(newBase.resources.configuration).apply {
            setLocale(locale)
            setLayoutDirection(locale)
        }
        super.attachBaseContext(newBase.createConfigurationContext(configuration))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = Color.rgb(23, 23, 23)
        window.navigationBarColor = Color.rgb(23, 23, 23)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutDirection = View.LAYOUT_DIRECTION_LOCALE
            setBackgroundColor(Color.rgb(248, 248, 248))
        }

        val toolbar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutDirection = View.LAYOUT_DIRECTION_LOCALE
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(14), dp(8), dp(10), dp(8))
            setBackgroundColor(Color.rgb(23, 23, 23))
        }

        val title = TextView(this).apply {
            text = getString(R.string.app_name)
            textSize = 20f
            setTextColor(Color.WHITE)
            setTypeface(null, android.graphics.Typeface.BOLD)
        }
        toolbar.addView(title, LinearLayout.LayoutParams(0, dp(48), 1f))

        val languageButton = Button(this).apply {
            text = getString(R.string.switch_language)
            textSize = 12f
            isAllCaps = false
            setOnClickListener { toggleLanguage() }
        }
        toolbar.addView(languageButton, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)
        ))

        val settingsButton = Button(this).apply {
            text = getString(R.string.settings)
            textSize = 12f
            isAllCaps = false
            setOnClickListener { showServerDialog() }
        }
        toolbar.addView(settingsButton, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)
        ))
        root.addView(toolbar)

        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutDirection = View.LAYOUT_DIRECTION_LOCALE
            setPadding(dp(16), dp(12), dp(16), dp(20))
        }

        val intro = TextView(this).apply {
            text = getString(R.string.app_intro)
            textSize = 15f
            setTextColor(Color.rgb(50, 50, 50))
            setPadding(dp(2), dp(4), dp(2), dp(12))
        }
        content.addView(intro)

        serverLabel = TextView(this).apply {
            textSize = 12f
            setTextColor(Color.rgb(95, 95, 95))
            setPadding(dp(2), dp(4), dp(2), dp(12))
        }
        content.addView(serverLabel)

        addPanelButton(content, R.string.dashboard, "/admin/")
        addPanelButton(content, R.string.pos, "/admin/pos")
        addPanelButton(content, R.string.shift, "/admin/shift")
        addPanelButton(content, R.string.floor, "/admin/floor")
        addPanelButton(content, R.string.seats, "/admin/seats")
        addPanelButton(content, R.string.queue, "/admin/queue")
        addPanelButton(content, R.string.sessions, "/admin/sessions")

        val note = TextView(this).apply {
            text = getString(R.string.role_note)
            textSize = 12f
            setTextColor(Color.rgb(100, 100, 100))
            setPadding(dp(2), dp(12), dp(2), dp(4))
        }
        content.addView(note)

        val scroll = ScrollView(this).apply {
            addView(content)
        }
        root.addView(scroll, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))
        setContentView(root)

        baseUrl = preferences.getString(KEY_SERVER_URL, "") ?: ""
        refreshServerLabel()
        if (baseUrl.isBlank()) showServerDialog()
    }

    private fun toggleLanguage() {
        val current = preferences.getString(KEY_LANGUAGE, null)
            ?: resources.configuration.locales[0].language
        val next = if (current.equals("fa", ignoreCase = true)) "en" else "fa"
        preferences.edit().putString(KEY_LANGUAGE, next).apply()
        recreate()
    }

    private fun addPanelButton(parent: LinearLayout, labelId: Int, route: String) {
        val button = Button(this).apply {
            text = getString(labelId)
            textSize = 15f
            isAllCaps = false
            minHeight = dp(54)
            setPadding(dp(12), dp(8), dp(12), dp(8))
            setOnClickListener { openInChrome(route) }
        }
        parent.addView(button, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply {
            bottomMargin = dp(7)
        })
    }

    private fun openInChrome(route: String) {
        if (baseUrl.isBlank()) {
            showServerDialog()
            return
        }

        val uri = Uri.parse(ServerAddress.route(baseUrl, route))
        val chromeIntent = Intent(Intent.ACTION_VIEW, uri).setPackage(CHROME_PACKAGE)
        try {
            startActivity(chromeIntent)
        } catch (_: ActivityNotFoundException) {
            val browserIntent = Intent(Intent.ACTION_VIEW, uri)
            try {
                startActivity(Intent.createChooser(browserIntent, getString(R.string.open_in_browser)))
            } catch (_: ActivityNotFoundException) {
                Toast.makeText(this, getString(R.string.browser_unavailable), Toast.LENGTH_LONG).show()
            }
        }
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
                refreshServerLabel()
                dialog.dismiss()
                Toast.makeText(this, getString(R.string.server_saved), Toast.LENGTH_SHORT).show()
            }
        }
        dialog.show()
    }

    private fun refreshServerLabel() {
        serverLabel.text = if (baseUrl.isBlank()) {
            getString(R.string.server_not_set)
        } else {
            getString(R.string.current_server, baseUrl)
        }
    }

    private fun dp(value: Int): Int =
        (value * resources.displayMetrics.density).toInt()

    companion object {
        private const val PREFS_NAME = "wifiyar_app"
        private const val KEY_SERVER_URL = "server_url"
        private const val KEY_LANGUAGE = "language"
        private const val CHROME_PACKAGE = "com.android.chrome"
    }
}
