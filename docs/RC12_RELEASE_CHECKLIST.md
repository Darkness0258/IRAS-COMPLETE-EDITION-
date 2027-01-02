# IRAS v5.0.0-rc12 Release Package Checklist

This checklist prepares the `5.0.0-rc12` release candidate without publishing a tag or GitHub release.

## Current Baseline
- **Version alignment verified (`5.0.0-rc12`):**
  - `pyproject.toml` (`version = "5.0.0-rc12"`)
  - `src/iras/__init__.py` (`__version__ = "5.0.0-rc12"`)
  - `clients/android/app/build.gradle` (`versionCode 50012`, `versionName '5.0.0-rc12'`)
  - `README.md`
  - `SECURITY.md`
- **Current GitHub `Latest` release:** `v3.6.0` (published `2026-09-15`).
- **Pre-release status:** Mark `v5.0.0-rc12` as a **pre-release** on GitHub (not `Latest`).

## 1. Gate Before Tagging
- [ ] Merge PR #19 (`fix: ensure unique computer-use observation IDs on Windows`).
- [ ] Verify all `main` workflow runs pass on the merge commit:
  - [ ] `CodeQL` (`Analyze (python)`, `Analyze (javascript-typescript)`)
  - [ ] `Python Compatibility` (`test (3.11)`, `test (3.12)`, `test (3.13)`)
  - [ ] `IRAS v5.0 RC12 mega-integration validation` (`test-windows`)
  - [ ] `Build Windows EXE` (`IRAS-Windows-EXE`)
  - [ ] `Build Android APK` (`IRAS-Android-APK`)

## 2. Build Artifacts & Labelling
- [ ] **Windows executable (`IRAS.exe`)**
  - Latest verified CI artifact on `main` (`b252120`): run `53205665736`, artifact `IRAS-Windows-EXE` (`126,693,813` bytes, 30-day retention).
  - Re-download from the post-PR-#19 `main` commit before release.
  - Smoke-test launch on a clean Windows 10/11 machine without a local dev venv.
- [ ] **Android APK (`app-debug.apk`)**
  - Latest verified CI artifact on `main` (`b252120`): run `53205665626`, artifact `IRAS-Android-APK` (`2,054,602` bytes, 30-day retention).
  - **Label explicitly as a DEBUG build** (`IRAS-5.0.0-rc12-android-debug.apk`) unless a release keystore is configured and `assembleRelease` is verified.
  - Do **not** present a debug APK as a production-signed release APK.

## 3. Checksums (`SHA256SUMS.txt`)
After downloading final artifacts from the release commit, generate and attach SHA-256 checksums:

```powershell
Get-FileHash -Algorithm SHA256 .\IRAS.exe, .\app-debug.apk |
  ForEach-Object { "$($_.Hash.ToLower())  $([System.IO.Path]::GetFileName($_.Path))" } |
  Out-File -Encoding ascii .\SHA256SUMS.txt
```

Verify with:

```powershell
Get-Content .\SHA256SUMS.txt
```

## 4. Release Notes Content
Base the release notes on [V5_0_RC12_NOTES.md](V5_0_RC12_NOTES.md) and include:
- Summary of RC12 (Goal Continuity Ledger, restart-safe `run_key`, freshness-aware resume, secret redaction).
- Windows `observation_id` uniqueness fix (PR #19).
- Installation instructions:
  - Windows source install (`.\install.ps1` or `pip install -e ".[all]"` on Python 3.11+).
  - Windows standalone `IRAS.exe` note.
  - Android debug APK sideload warning (requires enabling unknown-source installation; debug-signed).
  - Cloud deployment pointer (`docs/RENDER_SUPABASE_DEPLOY.md`).
- Known limitations:
  - Release candidate (`5.0.0-rc12`), not yet a stable `5.0.0` release.
  - Universal Windows computer control is Windows-only.
  - Android APK from CI is currently a debug build (`assembleDebug`), not release-signed.
  - Local OmniParser runtime requires initial model/weight provisioning on Windows.
  - Docker base image remains `python:3.13-slim` (Python 3.15 is not yet in the CI matrix).

## 5. Real-Device Hardware Validation
- [ ] Run `.\run-v500-real-device-smoke.ps1` on target Windows hardware.
- [ ] Verify microphone/STT (`.\voice-doctor.ps1`) and TTS playback/fallback.
- [ ] Verify authorized desktop observation, action, and `EmergencyStop` behavior.
- [ ] Verify Android companion pairing, chat, voice input/output, and cloud connectivity against the target server.
- [ ] Confirm `.env` and credentials are never included in release artifacts.
