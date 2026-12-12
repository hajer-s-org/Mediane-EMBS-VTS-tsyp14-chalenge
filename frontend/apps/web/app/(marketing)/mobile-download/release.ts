/**
 * The Android release offered on /mobile-download. The APK itself is a
 * GitHub Release asset; its SHA-256 is published here, on another host, so a
 * tampered download cannot also change the value people compare it with.
 *
 * Update on every release: build, then `sha256sum app-release.apk`.
 */
export const ANDROID_RELEASE = {
  version: "1.4.0",
  versionCode: 5,
  publishedOn: "2026-12-12",
  fileName: "mediane-1.4.0.apk",
  url: "https://github.com/mehdi-lakhzouri/mediane/releases/download/mobile-v1.4.0/mediane-1.4.0.apk",
  sizeBytes: 86_594_683,
  sha256: "c65129022c6670f6bfc9d772fa117d52505940629a519eebc9e182202c351b6b",
  /** SHA-256 of the signing certificate: the same for every future update. */
  signerSha256:
    "f5acc72070d18859823e6f3e871da77fbdb6c844b1838beb9c6a3fefa5a9aa00",
  minAndroid: "7.0",
} as const;
