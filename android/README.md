# WiFiYar Android Alpha 0.1

A lightweight native Android shortcut launcher for the existing WiFiYar staff website. It does not reimplement the admin, cashier or support panels.

## What it opens

Each shortcut opens the existing page in Google Chrome. If Chrome is unavailable, Android asks the user to choose another browser.

| Shortcut | Existing page |
| --- | --- |
| Administrator dashboard | `/admin/` |
| Cashier / POS | `/admin/pos` |
| Cashier shift | `/admin/shift` |
| Floor map | `/admin/floor` |
| Coworking seats | `/admin/seats` |
| Kitchen queue | `/admin/queue` |
| Online sessions | `/admin/sessions` |

These are shortcuts only. The existing server remains authoritative for login, 2FA, role permissions and every action.

## First launch

1. Install the APK.
2. Open Settings and enter the WiFiYar server's HTTPS base address, for example `https://wifi.example.com`.
3. Tap a panel shortcut.
4. Chrome opens the existing WiFiYar page. Sign in there using the normal staff account.
5. Use the language button in the app toolbar to switch its labels between Persian and English.

The base URL and selected app language are stored in app-private preferences. The app never handles website passwords, session cookies, API keys or MikroTik credentials. Chrome owns the browser login session.

## Security boundaries

- HTTPS is required; plain HTTP server addresses are rejected.
- The app only constructs links under the configured HTTPS base address.
- It uses Android's normal browser intent, preferring Google Chrome and falling back to the user's available browsers.
- Authentication, CSRF checks, 2FA and role permissions remain in WiFiYar.
- The launcher itself supports Persian/RTL and English/LTR. The staff web pages retain the language currently implemented by the website (the staff templates are presently Persian/RTL).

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

GitHub Actions also tests, lints and uploads the debug APK as a workflow artifact. For private release distribution, sign the APK with a dedicated key stored only in protected CI secrets; never commit signing keys.

## Language switch

Use the language button in the app toolbar to switch the launcher labels and layout between Persian/RTL and English/LTR. This choice is saved on the device and does not change the website's own language.

## Alpha limitations

- This is a shortcut launcher, not a native copy of the website panels.
- The WiFiYar server must be reachable by the Android device using HTTPS.
- The first version has no push notifications or offline mode.
