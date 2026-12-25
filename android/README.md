# WiFiYar Android Alpha 0.1

A small native Android WebView wrapper for the existing WiFiYar staff website. It does **not** reimplement the admin, cashier or support business logic.

## What it opens

All pages are served by the existing WiFiYar backend and retain its normal login and permission checks.

| Shortcut | Existing page |
| --- | --- |
| Dashboard | `/admin/` |
| Cashier / POS | `/admin/pos` |
| Shift | `/admin/shift` |
| Coworking seats | `/admin/seats` |
| Kitchen queue | `/admin/queue` |
| Online sessions | `/admin/sessions` |

The server remains the authority for authentication and RBAC. A shortcut does not grant a role new access; unauthorized pages remain denied by the backend.

## First launch

1. Install the APK.
2. Enter the WiFiYar server's HTTPS base address, for example `https://wifi.example.com`.
3. The app opens `/admin/`; sign in using the existing staff account.
4. Use the shortcuts to open the pages already available to that account.

The base URL is stored in app-private preferences. WebView handles the existing HttpOnly session cookies; the app does not request, read or store the staff password or any API key.

## Security boundaries

- HTTPS is required; plain HTTP server addresses are rejected.
- Only pages on the configured HTTPS origin stay inside the WebView.
- External HTTPS links open in the device browser.
- File/content URLs and unknown URL schemes are blocked.
- File access and mixed content are disabled in WebView.
- The existing server-side login, CSRF checks, 2FA policy and role permissions remain in force.
- The current admin templates are Persian/RTL. Android navigation labels follow the device's English or Persian locale; this does not translate web page content.

## Build

Open the `android/` folder in Android Studio, or use Gradle 8.9 with JDK 17:

```bash
gradle -p android test
gradle -p android assembleDebug
```

The APK is created at:

```
android/app/build/outputs/apk/debug/app-debug.apk
```

The repository GitHub Actions workflow also builds and uploads this debug APK as an artifact. A privately distributable release APK should be signed using a dedicated key stored only in protected CI secrets; do not commit signing keys.

## Current alpha limitations

- This is a website wrapper, not a set of native admin screens.
- The web panels must be reachable on a public or otherwise device-accessible HTTPS address.
- If the server redirects to another hostname for login or static resources, that hostname must be consolidated under the configured origin or the WebView origin policy intentionally extended after review.
- Push notifications and offline panel functionality are not included.
