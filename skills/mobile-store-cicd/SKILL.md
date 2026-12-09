---
name: mobile-store-cicd
description: >-
  Set up or troubleshoot GitHub Actions CI/CD shipping Flutter/native mobile apps to
  Google Play (Internal/Closed) and TestFlight via fastlane. Use for store-release setup,
  signing/build-number errors, or baked-in env bugs. Companion to coolify-deploy.
---

# Mobile app store CI/CD (GitHub Actions → Play Store + TestFlight)

Built and debugged on `oewang` (`apps/native`, Flutter). Reuse this shape for personal native mobile projects and update when a new gotcha appears.

> **Full GitHub Actions YAML & Fastlane (`Appfile`/`Fastfile`) templates**: [`references/workflow-and-fastlane.md`](references/workflow-and-fastlane.md)

## The pattern

One `workflow_dispatch` workflow with two independent jobs (`android`, `ios`): checkout → toolchain → decode base64 signing secrets → write `.env` from GH vars/secrets → build → analyze/test → upload via `fastlane`. Trigger deliberately (`gh workflow run mobile-release.yml --ref <branch> -f platform=android|ios|both`) because store build numbers only go up.

- **Android** uploads automatically to **Internal testing** (no Google review). **Closed/Production tracks** are promoted manually in Play Console → Create release → "Add from library" → submit for review.
- **iOS** uploads automatically to **TestFlight** (lightweight processing, no manual click).

## One-time prerequisites (per project)

Unify app identifiers **before any signing setup** (changing later invalidates keystores and profiles):
- Android `applicationId` / `namespace` in `android/app/build.gradle.kts`
- iOS `PRODUCT_BUNDLE_IDENTIFIER` across all `Runner` + `RunnerTests` configs
- Regenerate Firebase configs (`google-services.json`, `GoogleService-Info.plist`) for the unified ID; never hand-edit

### Android signing
1. Generate upload keystore: `keytool -genkey -v -keystore upload-keystore.jks -keyalg RSA -keysize 2048 -validity 10000 -alias upload`.
2. **Back up keystore + password in a password manager immediately** (losing them blocks future updates).
3. Enroll in **Play App Signing** when creating the Play Console listing.
4. Play Console → Setup → API access → link GCP service account with **Release manager** role → download JSON key (`PLAY_SERVICE_ACCOUNT_JSON`).

### iOS signing
1. Apple Developer Portal: create App ID with needed capabilities (matching `.entitlements`, with `aps-environment: production` for store builds).
2. Create a **Distribution** cert (`.p12` + password) and matching **App Store** provisioning profile.
3. App Store Connect → Users & Access → Integrations → create **API Key** (Admin/App Manager) → record Key ID, Issuer ID, and `.p8` file.

### GitHub secrets & variables
- **Secrets** (`gh secret set`): `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`, `PLAY_SERVICE_ACCOUNT_JSON`, `IOS_CERT_P12_BASE64`, `IOS_CERT_PASSWORD`, `IOS_PROVISIONING_PROFILE_BASE64`, `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_API_KEY_P8`, plus build-time app secrets (e.g. `NATIVE_ENCRYPTION_KEY`).
- **Variables** (`gh variable set`): non-secret `.env` URLs/config (`NATIVE_API_URL`, `NATIVE_APP_URL`, etc.).

## Critical bug to check every time: dev URLs baked into release builds

A native build's `.env` is baked at CI build time from repo `vars.*`/`secrets.*`. If those still contain `localhost` or a dev tunnel URL, the shipped app silently breaks on every network (WiFi and cellular alike), even when OAuth deep-links still look alive.

- **Before every release**: diff `gh variable list` / `gh secret list` against real production domains.
- If mobile and web share a transport/encryption secret, verify byte-identity against Coolify's live production env — never regenerate a fresh one.
- Bumping `pubspec.yaml`'s `+N` only lets stores accept a new upload; fix the repo vars/secrets first.

## Field-tested gotchas

- **`sdkmanager` isn't on `ubuntu-latest` PATH**: call `$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager`.
- **Match exact plugin `compileSdk`**: grep the pickiest plugin's `android/build.gradle` (e.g. `flutter_secure_storage`) and install that exact `platforms;android-<N>`.
- **Use `macos-15` + explicit Xcode pin**: `macos-14` is too old for Swift 6 SPM dependencies; pin via `sudo xcode-select -s /Applications/Xcode_<version>.app` based on `runner-images`.
- **`xcodebuild -showBuildSettings` timeouts**: set `FASTLANE_XCODEBUILD_SETTINGS_TIMEOUT=30` and `FASTLANE_XCODEBUILD_SETTINGS_RETRIES=5`.
- **Bump `+N` in `pubspec.yaml` before every trigger**: Play and TestFlight both reject reused/lower build numbers.
- **Pass `--ref <branch>` explicitly**: omitting `--ref` silently runs against the default branch.
- **Closed-testing "Available to 0 users"**: listed testers must open `https://play.google.com/apps/testing/<package>` to opt in.

## Pre-shipped verification checklist

- `gh run view <id> --json jobs -q '.jobs[] | "\(.name): \(.conclusion)"'` — both jobs `success`.
- Confirm all repo vars/secrets point to production domains **before** triggering.
- Android: verify new version code reached target track (promote Closed/Production manually via "Add from library").
- iOS: verify new build number appears in TestFlight on a real device.
