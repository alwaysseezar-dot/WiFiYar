# WiFiYar Android Alpha 0.2 — embedded browser

A Persian-only native Android shell with an in-app WebView for the existing WiFiYar staff website.

## What changed from Alpha 0.1

- Staff pages now open inside WiFiYar Mobile; Chrome is no longer used for panel navigation.
- The app is Persian-only; the language switch has been removed.
- Home, back and reload controls are provided around the embedded browser.
- The app keeps WebView's own website session cookies in its private application storage. It does not copy or separately store staff passwords.
- File selection for website uploads and authenticated downloads from the configured WiFiYar origin are supported.
- Top-level navigation stays inside the exact configured HTTPS origin. Other HTTPS destinations are handed to Android; insecure or unsupported schemes are blocked.
- SSL certificate errors are always cancelled. File and content URL access, mixed content, third-party cookies and JavaScript-opened windows are disabled.
- The app does not create, activate, or replace an Android VPN. The user's normal VPN remains under the user's control.

## First launch

1. Install the APK.
2. Enter the WiFiYar HTTPS server address in Settings.
3. Choose a panel. The page loads inside the app.
4. Sign in with the normal staff account. The server continues to enforce the session, CSRF, 2FA and role permissions.

## Network access limitation

This Android change does **not** change the VPS Nginx access policy. In the current Alpha 6.0.1 deployment, `/admin` and staff API login are restricted to localhost, the WireGuard subnet, and any `ADMIN_ALLOW` IPs configured during installation. A phone using mobile data or a personal VPN will still be blocked unless its exit IP is explicitly permitted or a separate identity-aware access gateway is implemented.

The app does not configure or interfere with the phone's VPN. Any active device-level VPN continues to handle the app's network traffic normally.

## Security notes

- JavaScript is enabled because the current WiFiYar admin pages use it. No JavaScript-to-native bridge is exposed.
- Website session cookies are maintained by Android WebView's cookie store, isolated from Chrome.
- Downloads are accepted only from the configured WiFiYar HTTPS origin and include the WebView's session cookie.
- Uploads use Android's document picker; no broad storage permission is requested.
- External HTTPS links open outside the app. Only the configured server origin is kept inside the WebView.
- This is an embedded browser shell, not a custom browser engine. Android System WebView should be kept updated.

## Build

Open the `android/` folder in Android Studio, or use Gradle 8.9 with JDK 17:

```bash
gradle -p android test
gradle -p android lint
gradle -p android assembleDebug
```

GitHub Actions runs unit tests, lint, and a debug APK build. A private production APK still needs a protected release-signing key in CI.
