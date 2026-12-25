# Changelog

## [Unreleased] - 2026-12-25

### Added
- Added a controlled RouterOS upgrade policy for the hAP ax³ deployment: Stable-only initial installation, no unattended upgrades, encrypted backups, manual acceptance, and a documented recovery path.
- Extended the guided self-test with read-only checks for update-channel security, scheduled package installs, CMR upgrade rules, auto-install packages, and RouterBOOT firmware status.
- Added backend occupancy invariants: force=True cannot double-assign an active whole-only room/table or exceed shared-space capacity, including the floor-map endpoint.
- Added regression tests for occupied rooms, whole-only resources, shared-space over-capacity, concurrent cashier attempts, and the floor route.
- Removed the production RouterOS legacy MD5 challenge-response fallback; API login support is explicitly limited to RouterOS 6.43+.

### Changed
- Clarified that force applies only to soft future-reservation warnings, never current physical occupancy or hard capacity.
- Corrected Cafe Pi hero image instructions: the current page uses the existing local img/logo.webp fallback; a real cafe.jpg is optional and has not been supplied.

### Notes
- This work is on the isolated `alpha_6_routeros_upgrade_governance` preparation branch. The application version string was not changed; this is not an official Alpha 6 release.

All notable project changes are documented here. Historical Alpha notes remain in their corresponding `CHANGELOG_ALPHA_*_FA.md` files.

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