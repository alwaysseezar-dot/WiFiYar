# Changelog

## [Unreleased]

### Android
- Prepare WiFiYar Android Alpha 0.3.0 on a separate branch: Android 17 (API 37.0), AGP 9.4.1, Gradle 9.6.0, AndroidX Activity 1.13.1 and built-in Kotlin.
- Harden server URL/navigation validation, verify restored WebView pages against the configured origin, clear prior-server browser state on server changes, use AndroidX system-back dispatch, and validate download filenames.
- Request legacy external-storage permission only for downloads on Android 9 and older; retain scoped-storage behavior on newer versions.

### Added
- Add WiFiYar Android Alpha 0.2: Persian-only embedded WebView for the existing staff panels, with same-origin HTTPS navigation, upload/download support, and no Android VPN takeover.
- Add an opt-in public staff-panel access mode for personal-VPN/mobile access. The installer keeps allowlist mode by default and checks that every active staff account has enrolled TOTP before opening the panel publicly.

### Security
- Reject password-only login for staff accounts without pre-enrolled TOTP when public admin access is enabled; prevent users from disabling their own required TOTP.
- Add a second login-request throttle at Nginx while retaining the application's per-account and per-IP controls.

### Notes
- Android and server changes are on separate development branches and remain unmerged.
- Physical Android-device testing and deployment against a live VPS/domain remain pending.

## [alpha-6.0.1] - 2026-12-25

### Added
- Enforce transactional whole-room occupancy and shared-space capacity invariants, including the cashier floor-map endpoint.
- Add a controlled RouterOS upgrade policy for the hAP ax³ target: Stable-only initial installation, no unattended upgrades, encrypted backups, manual acceptance, and documented recovery.
- Extend the guided self-test with read-only checks for update-channel security, scheduled package installs, CMR upgrade rules, auto-install packages, and RouterBOOT firmware status.
- Add a source-package build and archive-security verification job to the Alpha 6 GitHub Actions workflow.

### Changed
- Clarify in the cashier and floor-map interfaces that override applies only to future-reservation warnings, never current occupancy or physical capacity.
- Document the existing local `img/logo.webp` hero fallback; the optional real `cafe.jpg` asset has not been supplied.

### Fixed
- Align floor occupancy tests with the current Cafe Pi seed resource codes.
- Align the room-occupancy assertion with the enforced occupied-room invariant.
- Fix a test import line that exceeded the repository's 110-character style limit.

### Security
- Remove the production RouterOS legacy MD5 challenge-response fallback. RouterOS API login support is explicitly limited to RouterOS 6.43+; use API-SSL with certificate validation/pinning or a secure tunnel.

### Notes
- Application version metadata is now `alpha-6.0.1`.
- Real-router, payment-gateway, printer, and production-site acceptance are deliberately deferred to a later hardware/pilot alpha; they are tracked in `STATUS.md` and `docs/HARDWARE_ACCEPTANCE_FA.md`.
- This branch build does not create a Git tag, GitHub Release, merge to `main`, or deployment.

## [alpha-4.0.1] - 2026-12-23

### Added
- A deployable standalone Cafe Pi About page, plus independent local previews for the home page, About page, and menu/order page.
- A release index that points to current and historical project documentation.

### Changed
- Aligned project version metadata and its regression test with `alpha-4.0.1`.
- Integrated the 13 numbered middle-table seats (`s7`) through reservation preview, API, and service validation.
- Set the reservation closing time to 22:30 in the current configuration and preview data.
- Updated the Cafe Pi site navigation for the operational `/order` route and standalone About page.
- Flattened the release archive to a repository-root layout and aligned the selected CI workflows with the Alpha 4.0.1 branch layout.
- Updated status and README references while preserving historical Alpha 1–3 changelogs.

### Notes
- This archive is a reviewable working package; it does not itself create a Git branch, tag, hosted release, merge, or deployment.
- Clarified the cashier and floor-map override controls: they apply only to future-reservation warnings; current occupancy and physical capacity remain non-overridable.
- Added a current Bandit triage report with exact run metrics, B324 removal, and reviewed B608/B104/B704 classifications.
- Added a UI regression test that preserves the distinction between a future reservation warning and a hard occupancy/capacity rejection.

All notable project changes are documented here. Historical Alpha notes remain in their corresponding `CHANGELOG_ALPHA_*_FA.md` files.
