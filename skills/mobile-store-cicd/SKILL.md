---
name: mobile-store-cicd
description: Set up or troubleshoot GitHub Actions CI/CD that builds a Flutter (or other native) mobile app and ships it to Google Play (Internal/Closed testing) and TestFlight automatically. Use whenever the user wants to add store-release automation to a personal project, is debugging a failing mobile build/upload workflow, or is chasing a "works everywhere except the store build" bug (wrong URLs baked into a release build, build-number conflicts, signing failures). Companion to the `coolify-deploy` skill, which covers the web/API half of the same pattern (GitHub Actions → GHCR → Coolify) — use both together for a full-stack project that has a web app plus a mobile app.
---

# Mobile app store CI/CD (GitHub Actions → Play Store + TestFlight)

Built and debugged for real on `oewang` (`apps/native`, Flutter). Reuse this
shape for any other personal project with a native mobile app — don't
re-derive it. Update this file when something changes (new gotcha, new
project's variant of the workflow).

## The pattern

One `workflow_dispatch` GitHub Actions workflow, two independent jobs
(`android`, `ios`), each: checkout → set up toolchain → decode signing
secrets from base64 → write a `.env` from GH vars/secrets → build → run
static checks → upload via `fastlane`. Trigger manually
(`gh workflow run mobile-release.yml --ref <branch> -f platform=android|ios|both`)
rather than on every push — store uploads are semi-irreversible (build
numbers only go up) and worth doing deliberately.

Android uploads to the **Internal testing** track automatically via
fastlane — Google doesn't review internal-track uploads. iOS uploads to
**TestFlight** automatically — Apple's is a much lighter processing step
than a full review, no manual click needed either.

**Closed/production Play tracks are NOT touched by CI** — Google's
"upload to closed testing" API path needs an explicit per-release
confirmation flow that isn't a clean one-shot fastlane call. After CI
finishes, go into Play Console → your closed-testing track → Create
release → "Add from library" (the AAB fastlane just uploaded is already
sitting in Play's library) → submit for review. Budget for this manual
step every release until you decide it's worth automating with the Play
Developer API's `edits.commit` flow directly.

## One-time prerequisites (per project)

Before writing the workflow, unify the app identifier across platforms —
**do this before any signing setup**, changing it later invalidates
keystores/provisioning profiles tied to the old id:

- Android `applicationId` / `namespace` in `android/app/build.gradle.kts`
- iOS `PRODUCT_BUNDLE_IDENTIFIER` in the Xcode project (all Runner +
  RunnerTests configs)
- Firebase config files (`google-services.json`, `GoogleService-Info.plist`)
  if the project uses Firebase — regenerate them for the new id, don't
  hand-edit

### Android signing

1. Generate an upload keystore once:
   `keytool -genkey -v -keystore upload-keystore.jks -keyalg RSA -keysize 2048 -validity 10000 -alias upload`
2. **Back up the keystore file and its password to a password manager
   immediately.** Losing either means the app can never be updated under
   the same Play listing again.
3. Enroll in **Play App Signing** when creating the Play Console listing —
   Google re-signs your upload with its own key, and this keystore becomes
   a recoverable "upload key" instead of the sole signing key.
4. Play Console → Setup → API access → create/link a Google Cloud service
   account with **Release manager** access → download its JSON key. This
   is `PLAY_SERVICE_ACCOUNT_JSON`.

### iOS signing

1. Apple Developer Portal: create the App ID under the unified bundle id,
   with whatever capabilities the app needs (Push Notifications, Sign in
   with Apple, etc. — each capability toggled on there must also be listed
   in the app's `.entitlements` file, and `aps-environment` must be
   `production` for a store build, not `development`).
2. Create a **Distribution** certificate (`.p12`, exported with a
   password) and a matching **App Store** provisioning profile for the
   bundle id. Both get base64-encoded into GH secrets.
3. App Store Connect → Users and Access → Integrations → create an **API
   Key** (Admin or App Manager role) → note the Key ID, Issuer ID, and
   download the `.p8` private key file.

### GitHub repo secrets and variables

**Secrets** (`gh secret set NAME --body "value"`) — sensitive, never
logged, never readable back:
- `ANDROID_KEYSTORE_BASE64` (`base64 -i upload-keystore.jks`),
  `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`
- `PLAY_SERVICE_ACCOUNT_JSON` (the whole JSON file content)
- `IOS_CERT_P12_BASE64` (`base64 -i dist_cert.p12`), `IOS_CERT_PASSWORD`
- `IOS_PROVISIONING_PROFILE_BASE64` (`base64 -i profile.mobileprovision`)
- `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_API_KEY_P8` (the `.p8` file's raw
  content)
- Any app-secret the client's `.env` needs at build time (encryption key,
  etc.) — see the production-URL warning below, this is where that bug
  lives

**Variables** (`gh variable set NAME --body "value"`) — non-secret,
readable via `gh variable list`, good for anything that's just a URL or
config string:
- Whatever `.env` keys the app's own env-loading code expects (API base
  URL, app URL, marketing site URL, cookie/token name, etc.)

## GitHub Actions workflow (adapt, don't reinvent)

```yaml
name: Mobile Release

on:
  workflow_dispatch:
    inputs:
      platform:
        description: 'Platform to build and release'
        required: true
        default: 'both'
        type: choice
        options: [android, ios, both]

concurrency:
  group: mobile-release-${{ github.ref }}
  cancel-in-progress: false

jobs:
  android:
    name: Build & Release Android (Play Internal)
    if: inputs.platform == 'android' || inputs.platform == 'both'
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: apps/native   # adjust to your mobile app's path
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-java@v4
        with: { distribution: 'temurin', java-version: '17' }
      - uses: subosito/flutter-action@v2
        with: { channel: 'stable', flutter-version: '3.44.4', cache: true }
      - uses: ruby/setup-ruby@v1
        with:
          ruby-version: '3.3'
          bundler-cache: true
          working-directory: apps/native/android

      - name: Validate Android secrets
        run: |
          if [ -z "${{ secrets.ANDROID_KEYSTORE_BASE64 }}" ] || \
             [ -z "${{ secrets.ANDROID_KEYSTORE_PASSWORD }}" ] || \
             [ -z "${{ secrets.ANDROID_KEY_ALIAS }}" ] || \
             [ -z "${{ secrets.ANDROID_KEY_PASSWORD }}" ]; then
            echo "::error::Missing Android signing secrets!"; exit 1
          fi

      - name: Configure signing & environment
        env:
          PLAY_SERVICE_ACCOUNT_JSON: ${{ secrets.PLAY_SERVICE_ACCOUNT_JSON }}
        run: |
          echo "${{ secrets.ANDROID_KEYSTORE_BASE64 }}" | base64 -d > android/app/upload-keystore.jks
          cat <<EOF > android/key.properties
          storeFile=upload-keystore.jks
          storePassword=${{ secrets.ANDROID_KEYSTORE_PASSWORD }}
          keyAlias=${{ secrets.ANDROID_KEY_ALIAS }}
          keyPassword=${{ secrets.ANDROID_KEY_PASSWORD }}
          EOF
          # --- THE MOST IMPORTANT STEP IN THIS WHOLE FILE, see warning below ---
          cat <<EOF > .env
          API_URL=${{ vars.NATIVE_API_URL }}
          APP_URL=${{ vars.NATIVE_APP_URL }}
          ENCRYPTION_KEY=${{ secrets.NATIVE_ENCRYPTION_KEY }}
          EOF
          cp .env .env.production
          if [ -n "$PLAY_SERVICE_ACCOUNT_JSON" ]; then
            echo "$PLAY_SERVICE_ACCOUNT_JSON" > android/fastlane/play-service-account.json
          fi

      - name: Install Android SDK
        run: |
          SDKMANAGER="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
          yes | "$SDKMANAGER" --licenses || true
          "$SDKMANAGER" "platforms;android-<N>" "build-tools;<version>"
          # ^ read the ACTUAL required compileSdk off your plugins' own
          # android/build.gradle files — don't guess a round number, see
          # gotcha below

      - run: flutter pub get
      - run: dart run build_runner build --delete-conflicting-outputs   # only if using code-gen (Drift/Riverpod/Freezed)
      - run: flutter analyze
      - run: flutter test
      - run: flutter build appbundle --release

      - name: Upload to Google Play Internal
        if: env.HAS_PLAY_KEY == 'true'
        env:
          HAS_PLAY_KEY: ${{ secrets.PLAY_SERVICE_ACCOUNT_JSON != '' }}
        run: cd android && bundle exec fastlane android_internal

  ios:
    name: Build & Release iOS (TestFlight)
    if: inputs.platform == 'ios' || inputs.platform == 'both'
    runs-on: macos-15   # NOT macos-14 — see gotcha below
    defaults:
      run:
        working-directory: apps/native
    steps:
      - uses: actions/checkout@v7
      - name: Select a modern Xcode
        run: sudo xcode-select -s /Applications/Xcode_26.3.app   # see gotcha below
      - uses: subosito/flutter-action@v2
        with: { channel: 'stable', flutter-version: '3.44.4', cache: true }
      - uses: ruby/setup-ruby@v1
        with:
          ruby-version: '3.3'
          bundler-cache: true
          working-directory: apps/native/ios

      - name: Validate iOS secrets
        run: |
          if [ -z "${{ secrets.IOS_CERT_P12_BASE64 }}" ] || \
             [ -z "${{ secrets.IOS_CERT_PASSWORD }}" ] || \
             [ -z "${{ secrets.IOS_PROVISIONING_PROFILE_BASE64 }}" ] || \
             [ -z "${{ secrets.ASC_KEY_ID }}" ] || \
             [ -z "${{ secrets.ASC_ISSUER_ID }}" ] || \
             [ -z "${{ secrets.ASC_API_KEY_P8 }}" ]; then
            echo "::error::Missing iOS signing / App Store Connect secrets!"; exit 1
          fi

      - name: Configure signing & environment
        run: |
          echo "${{ secrets.IOS_CERT_P12_BASE64 }}" | base64 -d > ios/ios_distribution.p12
          echo "${{ secrets.IOS_PROVISIONING_PROFILE_BASE64 }}" | base64 -d > ios/distribution.mobileprovision
          cat <<EOF > .env
          API_URL=${{ vars.NATIVE_API_URL }}
          APP_URL=${{ vars.NATIVE_APP_URL }}
          ENCRYPTION_KEY=${{ secrets.NATIVE_ENCRYPTION_KEY }}
          EOF
          cp .env .env.production

      - run: flutter pub get
      - run: dart run build_runner build --delete-conflicting-outputs
      - run: flutter analyze
      - run: flutter test
      - run: flutter build ios --release --no-codesign
      - name: Install CocoaPods
        run: cd ios && pod install

      - name: Upload to TestFlight
        env:
          ASC_KEY_ID: ${{ secrets.ASC_KEY_ID }}
          ASC_ISSUER_ID: ${{ secrets.ASC_ISSUER_ID }}
          ASC_API_KEY_P8: ${{ secrets.ASC_API_KEY_P8 }}
          IOS_CERT_PASSWORD: ${{ secrets.IOS_CERT_PASSWORD }}
          KEYCHAIN_PASSWORD: ${{ secrets.KEYCHAIN_PASSWORD || 'temporary-ci-password' }}
          PROVISIONING_PROFILE_NAME: ${{ secrets.PROVISIONING_PROFILE_NAME || 'match AppStore com.yourapp.id' }}
          FASTLANE_XCODEBUILD_SETTINGS_TIMEOUT: 30
          FASTLANE_XCODEBUILD_SETTINGS_RETRIES: 5
        run: cd ios && bundle exec fastlane ios_testflight
```

## Fastlane files

`android/fastlane/Appfile`:
```ruby
package_name("com.yourapp.id")
json_key_file("fastlane/play-service-account.json")
```

`android/fastlane/Fastfile`:
```ruby
default_platform(:android)
platform :android do
  desc "Build and upload release bundle to Google Play Internal track"
  lane :android_internal do
    upload_to_play_store(
      track: "internal",
      aab: "../build/app/outputs/bundle/release/app-release.aab",
      skip_upload_metadata: true,
      skip_upload_images: true,
      skip_upload_screenshots: true,
      skip_upload_changelogs: true
    )
  end
end
```

`ios/fastlane/Appfile`:
```ruby
app_identifier("com.yourapp.id")
team_id("YOUR_APPLE_TEAM_ID")
```

`ios/fastlane/Fastfile`:
```ruby
default_platform(:ios)
platform :ios do
  desc "Build and upload release to TestFlight"
  lane :ios_testflight do
    app_store_connect_api_key(
      key_id: ENV["ASC_KEY_ID"],
      issuer_id: ENV["ASC_ISSUER_ID"],
      key_content: ENV["ASC_API_KEY_P8"],
      is_key_content_base64: false
    )
    create_keychain(
      name: "ci_keychain", password: ENV["KEYCHAIN_PASSWORD"],
      default_keychain: true, unlock: true, timeout: 3600, lock_when_sleeps: false
    )
    import_certificate(
      certificate_path: "ios_distribution.p12",
      certificate_password: ENV["IOS_CERT_PASSWORD"],
      keychain_name: "ci_keychain", keychain_password: ENV["KEYCHAIN_PASSWORD"]
    )
    install_provisioning_profile(path: "distribution.mobileprovision")
    update_code_signing_settings(
      use_automatic_signing: false, path: "Runner.xcodeproj",
      profile_name: ENV["PROVISIONING_PROFILE_NAME"],
      code_sign_identity: "Apple Distribution", targets: ["Runner"]
    )
    build_app(
      workspace: "Runner.xcworkspace", scheme: "Runner", export_method: "app-store",
      export_options: {
        signingStyle: "manual",
        provisioningProfiles: { "com.yourapp.id" => ENV["PROVISIONING_PROFILE_NAME"] }
      }
    )
    upload_to_testflight(distribute_external: false, skip_waiting_for_build_processing: true)
  end
end
```

## The one bug that will bite you every time: dev URLs baked into a release build

**This is the single most common failure mode of this whole pattern** —
hit it repeatedly on `oewang`, cost hours each time. A native build's
`.env` is baked in **at CI build time**, from whatever `vars.*`/`secrets.*`
values the GitHub repo currently has. If those repo variables still hold
local-dev or personal-tunnel values (`http://localhost:3000`,
`https://xxxx.yourtunnel.dev`) — left over from before store-release CI
existed, or never updated after switching to production — **the shipped
app silently ships pointed at your dev machine**, and:

- Login/OAuth may still work (some flows, like an OAuth deep-link
  callback, don't round-trip through the same client the rest of the app
  uses).
- Every other request fails — 502/connection-refused if the tunnel is
  down, or silently if your client swallows errors into a loading
  skeleton instead of surfacing them (audit for this pattern too: does
  every repository method that fails just show a spinner forever, or does
  it surface an actual error state?).
- It reproduces **on every network** (WiFi and cellular both fail
  identically) — a strong tell that it's baked-in config, not
  connectivity.

**Before every release build**, explicitly diff the actual `gh variable
list` / `gh secret list` values (you can read variable values back; you
cannot read secret values back, so track what you set them to) against
the real production domains. If the client and a same-stack web app share
an encryption key or similar transport secret, verify they're
byte-identical — pull the authoritative value from the production
deploy's own env store (e.g. Coolify's env UI, which *can* show secret
values to an authenticated user even though the GitHub CLI can't read
its own secrets back) and copy it over, don't regenerate a fresh one.

A build number bump alone (`pubspec.yaml`'s `+N`) is not a fix — it's the
*mechanism* for shipping a fix, required because Play/TestFlight both
reject an upload whose build number was already used. The actual fix is
always in the repo vars/secrets, and the build/upload after it is just how
the fix reaches devices.

## Other real gotchas (hit for real, this session)

- **`sdkmanager` isn't on `ubuntu-latest`'s PATH** — invoke it via the
  full path: `$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager`.
- **Don't guess the Android SDK platform version** — grep the actual
  `compileSdk` requirement out of whichever plugin's own
  `android/build.gradle` is pickiest (e.g. `flutter_secure_storage`), and
  install exactly that (`platforms;android-<N>`). A newer-sounding number
  may not exist in Google's SDK repo at all and the install step fails
  outright.
- **`macos-14`'s bundled Xcode is too old** for Swift 6 syntax that shows
  up in freshly-fetched SPM dependencies (Firebase, etc.) — use
  `macos-15`.
- **Even `macos-15`'s *default* Xcode can be too old** for a specific
  dependency's newest API usage — pin explicitly with `sudo xcode-select
  -s /Applications/Xcode_<version>.app`, checking the runner image's
  `runner-images` GitHub readme for what's actually installed on that
  image.
- **`xcodebuild -showBuildSettings` can time out under CI load** during
  SPM package resolution — set `FASTLANE_XCODEBUILD_SETTINGS_TIMEOUT` /
  `_RETRIES` env vars on the upload step.
- **TestFlight/Play both reject a reused/lower build number** — bump
  `pubspec.yaml`'s `+N` before every release trigger, even a rebuild for
  an unrelated fix.
- **Always dispatch against the intended branch explicitly** —
  `gh workflow run ... --ref development`. Omitting `--ref` silently
  defaults to the repo's default branch (usually `main`), which is easy
  to not notice until you check `gh run view <id> --json headBranch`.
- **A closed-testing track can sit at "Available to 0 users"** even after
  a release is live — testers must actively open the join link
  (`https://play.google.com/apps/testing/<package>`) with an account
  that's in the track's email list; being listed isn't the same as having
  opted in.

## Verification checklist before calling a release "shipped"

- `gh run view <id> --json jobs -q '.jobs[] | "\(.name): \(.conclusion)"'`
  — both platforms `success`, not just "no red X in the summary".
- Pull the actual repo vars/secrets used to build this release and
  confirm every URL is a real production domain, not a tunnel/localhost
  value — do this *before* triggering the build, not after a report comes
  in.
- Android: confirm the new version code actually reached the intended
  track (Internal is automatic; Closed/Production needs the manual
  "Create release → Add from library" step in Play Console).
- iOS: confirm the new build number shows in TestFlight's installed-build
  list on a real device, not just in App Store Connect's dashboard.
