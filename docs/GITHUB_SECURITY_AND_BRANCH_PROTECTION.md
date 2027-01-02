# GitHub Security & Branch Protection Configuration

This guide records the **verified current state** of repository security settings on `Darkness0258/IRAS-COMPLETE-EDITION-` and the exact manual configuration steps required in GitHub Settings.

> **Status note:** Changing repository settings requires manual GitHub account action (or explicit approval to call the GitHub Admin API). Nothing in this guide implies a disabled setting has already been enabled.

## Current Verified State

| Setting | Current State | Verification Source |
| --- | --- | --- |
| Dependabot security updates | **Enabled** | GitHub API (`security_and_analysis`) |
| Dependabot version updates | **Enabled** (`pip`, `gradle`, `docker`, `github-actions`, weekly) | `.github/dependabot.yml` |
| CodeQL workflow | **Active & Passing** (`python`, `javascript-typescript`) | `.github/workflows/codeql.yml` |
| GitHub Actions permissions | **Least-privilege** explicit `permissions:` in all 5 workflows | `.github/workflows/*.yml` |
| Secret scanning | **Enabled** (provider patterns) | GitHub API (`security_and_analysis`) |
| Secret scanning push protection | **Enabled** | GitHub API (`security_and_analysis`) |
| Non-provider patterns / validity checks | **Disabled** (plan/tier limited) | GitHub API (`security_and_analysis`) |
| Private vulnerability reporting | **Enabled** | GitHub API (`private-vulnerability-reporting`) |
| `main` branch protection | **Enabled** (`strict: true`, 6 required checks, `required_conversation_resolution: true`, no force pushes, no deletions, `required_approving_review_count: 0`, `enforce_admins: false`) | GitHub API (`branches/main/protection`) |
| Repository rulesets | **None** (`[]`) | GitHub API (`rulesets`) |

## 1. Secret Scanning & Push Protection

Path: **Settings → Code security and analysis**

Enable:
- **Secret scanning** (`Enabled`)
- **Push protection** (`Enabled`) — blocks pushes containing detected provider tokens/keys before they enter git history.
- *(Optional, if available on plan)* **Non-provider patterns** and **Validity checks**.

## 2. Private Vulnerability Reporting

Path: **Settings → Code security and analysis → Private vulnerability reporting**

Enable **Private vulnerability reporting**.

> **Important:** `SECURITY.md` already directs security researchers to `https://github.com/Darkness0258/IRAS-COMPLETE-EDITION-/security/advisories/new`. Until this toggle is enabled, that link cannot accept private advisories.

## 3. Main Branch Protection / Ruleset

Path: **Settings → Branches → Add branch protection rule** (or **Settings → Rules → Rulesets → New branch ruleset** targeting default branch `main`)

Recommended configuration for `main`:
- **Require a pull request before merging** (`Enabled`)
  - Require approvals: `1` (or `0` when working solo with PR review + CI gating).
  - Dismiss stale pull request approvals when new commits are pushed.
- **Require status checks to pass before merging** (`Enabled`)
  - Require branches to be up to date before merging (`Enabled`).
  - Required check names (exact names emitted by current workflows):
    - `Analyze (python)`
    - `Analyze (javascript-typescript)`
    - `test-windows`
    - `test (3.11)`
    - `test (3.12)`
    - `test (3.13)`
- **Require linear history** *(optional)*
- **Block force pushes** (`Enabled` — default on rulesets)
- **Restrict deletions** (`Enabled` — default on rulesets)
- **Do not allow bypassing the above settings** *(recommended once solo workflow is comfortable with PR merges)*

> **Note:** Enable required checks for `test (3.11)` and `test (3.12)` **after** PR #19 (`fix: ensure unique computer-use observation IDs on Windows`) is merged into `main`.

## 4. Workflow Hardening (Future Optional Follow-ups)

- Pin third-party GitHub Actions to full commit SHAs instead of mutable major tags (e.g., `@v4`, `@v5`).
- Add `pull_request` triggers to `build-windows-exe.yml` and `build-android-apk.yml` (path-filtered) so Dependabot PRs that touch those workflows are actually exercised before merge.
- Consider adding `java-kotlin` to CodeQL if Android client code in `clients/android/` grows beyond its current minimal wrapper.
