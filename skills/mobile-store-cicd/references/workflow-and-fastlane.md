# Mobile Release Workflow & Fastlane Templates

Companion reference to [`../SKILL.md`](../SKILL.md). Adapt paths, bundle IDs, Flutter version, and Android `compileSdk` to the target repo.

## GitHub Actions workflow (`mobile-release.yml`)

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
          # --- MOST IMPORTANT STEP: verify vars/secrets point to PROD ---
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
          # ^ read the ACTUAL required compileSdk off your plugins' android/build.gradle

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
    runs-on: macos-15   # NOT macos-14
    defaults:
      run:
        working-directory: apps/native
    steps:
      - uses: actions/checkout@v7
      - name: Select a modern Xcode
        run: sudo xcode-select -s /Applications/Xcode_26.3.app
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
