# WiFiYar Android Alpha 0.3 — embedded browser

A Persian-only native Android shell with an in-app WebView for the existing WiFiYar staff website.

## What changed from Alpha 0.2

- Updates the build to Android Gradle Plugin 9.4.1, Gradle 9.6.0, AndroidX Activity 1.13.1, AGP built-in Kotlin, and Android 17 (API 37.0).
- Increases the app version to 0.3.0 (version code 3).
- Hardens server-address and navigation parsing: malformed authorities, URL credentials, invalid ports, traversal segments and encoded path separators are rejected.
- Restores a WebView page only when it belongs to the currently configured HTTPS origin.
- Changing the configured server clears cached WebView data, website cookies and Web Storage so a previous staff session is not carried to the new server.
- Uses AndroidX's lifecycle-aware back dispatcher for system gestures and hardware-back handling across supported Android versions, while retaining the in-page Back control.
- Sanitizes download filenames and requests legacy external-storage permission only on Android 9 and older. Android 10 and newer use scoped storage without that permission.
- The embedded browser continues to reject certificate errors, mixed content, unsupported URL schemes and third-party cookies.
- Cross-origin form submissions from staff pages are restricted by the server's Content Security Policy (`form-action 'self'`). WebView's navigation callbacks do not expose every POST request, so same-origin form enforcement must remain a server-side rule; the few customer/payment forms allowed to post off-origin are separately allowlisted by the server.

## Android client

- Staff pages open inside WiFiYar Mobile. The app keeps the existing server-side login, sessions, CSRF, 2FA and role permissions.
- The app keeps WebView's own website session cookies in its private application storage. It does not copy or separately store staff passwords.
- File selection for website uploads and authenticated downloads from the configured WiFiYar origin are supported.
- Top-level navigation stays inside the exact configured HTTPS origin. Other HTTPS destinations are handed to Android; insecure or unsupported schemes are blocked.
- The app does not create, activate, or replace an Android VPN. The employee's normal VPN remains under the employee's control.

## First launch

1. Install the APK.
2. Enter the WiFiYar HTTPS server address in Settings.
3. Choose a panel. The page loads inside the app.
4. Sign in with the normal staff account. The server continues to enforce the session, CSRF, 2FA and role permissions.

## Remote access and personal VPNs

The Android app is VPN-neutral: it does not claim Android's VPN slot, activate WireGuard, or disconnect another VPN. WebView requests use the phone's normal network path, including the employee's existing personal VPN.

The VPS must still permit remote staff traffic. The installer keeps the safer `ADMIN_ACCESS_MODE=allowlist` default. For staff who need to connect from changing mobile or personal-VPN exit IPs, the installer offers `ADMIN_ACCESS_MODE=public` with important safeguards: it requires production HTTPS and secure cookies, forces TOTP for all four staff roles, verifies that every active staff account has already enrolled TOTP before exposing `/admin`, refuses password-only login for an un-enrolled account, and throttles login endpoints. See `docs/SERVER_INSTALL_FA.md` for the initial enrolment and ongoing new-staff workflow.

Enabling public mode is an explicit server-operator decision; it is not performed by the Android app. Until the server is deployed and this policy is configured, remote access may still be rejected by Nginx.

## Security notes

- JavaScript is enabled because the current WiFiYar admin pages use it. No JavaScript-to-native bridge is exposed.
- Website session cookies are maintained by Android WebView's cookie store, isolated from Chrome.
- Downloads are accepted only from the configured WiFiYar HTTPS origin and include the WebView's session cookie.
- Downloads use Android's DownloadManager and are written to the system Downloads directory. Android 9 and older require a one-time storage permission; Android 10 and newer use scoped storage.
- Uploads use Android's document picker; no broad storage permission is requested for uploads.
- External HTTPS links open outside the app. Only the configured server origin is kept inside the WebView.
- This is an embedded browser shell, not a custom browser engine. Android System WebView should be kept updated.

## Build

Open the `android/` folder in Android Studio, or use Gradle 9.6.0 with JDK 17:

```bash
gradle -p android test
gradle -p android lint
gradle -p android assembleDebug
```

GitHub Actions runs unit tests, lint, and a debug APK build. The app uses AndroidX Activity's back dispatcher (1.13.1). A private production APK still needs a protected release-signing key in CI.
