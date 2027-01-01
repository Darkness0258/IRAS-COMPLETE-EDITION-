# IRAS

**A permissioned, cross-platform AI agent and personal operating layer.**

IRAS brings conversational AI, voice interaction, desktop and browser automation, engineering workflows, persistent goals, and connected clients into one system. It is designed to help users move from an instruction to a verified outcome while keeping consequential actions behind explicit authorization and local security controls.

[![Project status](https://img.shields.io/badge/Project-Completed-2ea44f)](https://github.com/Darkness0258/IRAS-COMPLETE-EDITION-)
[![Release](https://img.shields.io/badge/Release-5.0.0--rc12-orange)](https://github.com/Darkness0258/IRAS-COMPLETE-EDITION-/tree/main)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)](https://www.python.org/)
[![Remote protocol](https://img.shields.io/badge/Remote%20Protocol-1-59636e)](docs/REMOTE_WINDOWS_ACCESS_V4.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Project completion and versioning:** The project is marked completed by its author. The repository's current implementation snapshot identifies itself as **5.0.0-rc12**; this is a release-candidate version string, not a claim that a stable `5.0.0` release has been published. Remote Protocol remains at `1`.

---

## Overview

IRAS is more than a chat interface. It combines an AI agent runtime with a permissioned tool system, persistent state, device connectivity, and multiple user interfaces.

The current v5 architecture documents **37 operating-layer feature families** and **206 model-facing tools**. These capabilities sit on top of the established permissioned agent and Windows-control core. The exact feature surface and security boundaries are described in the architecture and release-audit documents.

### Core capabilities

| Area | What IRAS provides |
|---|---|
| **Conversational agent** | Chat-based interaction, provider routing, tool use, and persistent conversations. |
| **Voice** | Speech input and output across supported Windows, web, and Android clients, with multilingual routing and fallback paths. |
| **Desktop and device control** | Windows app, window, process, clipboard, screen, and device operations through the paired local bridge. |
| **Browser automation** | Browser navigation and bounded semantic interaction through the browser tool layer. |
| **File and engineering tools** | Project discovery, bounded file operations, Git inspection, test execution, and verified engineering workflows. |
| **Coding agent** | Project-aware inspect → implement → test → repair → review workflows with explicit completion checks. |
| **Research agent** | A source-oriented research workflow designed to retrieve and cross-check public information using read-only worker capabilities. |
| **Software lifecycle** | Package discovery and permission-gated installation, update, and uninstall workflows. |
| **Persistent autonomy** | Goals, schedules, monitors, workflow history, checkpoints, and restart-aware continuation. |
| **Memory and personalization** | Persistent state and preferences using the configured local or cloud database backend. |
| **Cross-platform clients** | Windows CLI/desktop, web/PWA, Android companion, and a deployable cloud API. |

Capabilities depend on configured providers, operating system, connected device, permissions, and optional components. A feature being present in the codebase does not mean every external provider or physical device is configured automatically.

## Client and service architecture

IRAS separates the user-facing clients, cloud conversation service, and local device authority.

```text
       Windows CLI / Desktop       Web / PWA       Android
                 \                   |               /
                  \                  |              /
                   +---------- HTTPS / API --------+
                                  |
                           IRAS Cloud Service
                                  |
                    Goals / Memory / Orchestration
                                  |
                         Permissioned Tool Layer
                                  |
                      Authenticated Device Bridge
                                  |
                       Windows Local Environment
                                  |
                  Local Policy / Approval / UAC /
                       Audit / Emergency Stop
```

The cloud service coordinates conversations and authorized work. The paired Windows bridge makes local device capabilities available through an authenticated, outbound connection. The cloud does not replace the laptop's local policy or operating-system security boundary.

### Security model

IRAS is built around controlled tool execution rather than direct execution of model-generated instructions:

- Tools are registered and schema-validated before execution.
- Permission levels distinguish read operations from state-changing and critical operations.
- Remote actions require authenticated sessions and remain subject to the Windows machine's local policy.
- Emergency Stop, configured filesystem roots, audit logging, and Windows/UAC remain part of the enforcement path.
- Critical actions require the relevant explicit authorization; voice approval is an input convenience, **not** biometric speaker authentication.
- Research workers are restricted to public retrieval capabilities and do not inherit Windows mutation authority.
- Goal continuity records evidence and checkpoints; a restart does not automatically replay a previous side effect.
- Retrieved web, API, and other external content is treated as untrusted input.

These controls reduce risk but do not make arbitrary automation inherently safe. Review requested permissions and understand the effect of an operation before approving it.

## Technology

The repository includes:

- **Runtime:** Python 3.11+, setuptools, Rich, HTTPX, FastAPI, and Uvicorn.
- **Persistence:** SQLite for local state, with PostgreSQL support when configured.
- **Voice and media:** Edge TTS, optional Whisper/audio dependencies, and platform-native speech fallbacks.
- **Browser:** Playwright-based browser automation.
- **Windows integration:** PowerShell setup, launch, repair, validation, and device-bridge scripts.
- **Cloud deployment:** Docker and Render configuration.
- **Clients:** Web/PWA and native Android client sources, alongside Windows CLI and desktop entry points.

Optional dependencies are separated in `pyproject.toml`. The `all` and `cloud` extras install the broader local and cloud dependency sets.

## Getting started

### Prerequisites

For the complete local Windows experience:

- Windows with PowerShell.
- Python **3.11 or newer** available as `python`.
- Git.
- Internet access for package, browser-runtime, and vision-component setup.
- Credentials for the AI provider(s) you intend to use.

Cloud deployment and Android builds have additional requirements; see the deployment and full-stack guides below.

### Install on Windows

Clone the repository and run the included installer from its root:

```powershell
git clone https://github.com/Darkness0258/IRAS-COMPLETE-EDITION-.git
cd IRAS-COMPLETE-EDITION-

Set-ExecutionPolicy -Scope Process Bypass
.\install.ps1
```

The installer creates or reuses `.venv`, installs the `.[all,cloud]` extras, installs the Playwright Chromium runtime, creates `.env` from `.env.example` when needed, provisions the IRAS-managed vision runtime, and runs the local doctor check.

### Configure providers

Open `.env` and configure the provider and credentials you intend to use. The repository's `.env.example` is the configuration reference.

```powershell
notepad .env
```

Keep `.env`, API keys, access tokens, database URLs, and other secrets private. Do not commit them or place them in client-side source code. The repository's `.gitignore` excludes local environment and runtime files.

### Run IRAS

Start the local/device-first runtime:

```powershell
.\run-iras.ps1
```

Useful diagnostics:

```powershell
.\.venv\Scripts\iras.exe --doctor
.\.venv\Scripts\iras.exe --remote-status
.\.venv\Scripts\iras.exe --vision-status
```

The native desktop entry point is:

```powershell
.\.venv\Scripts\iras-desktop.exe
```

To run the cloud API locally in a separate PowerShell session:

```powershell
.\run-cloud-local.ps1
```

The local cloud helper starts the service on `http://127.0.0.1:8765`. Configure the required provider and access-token settings before exposing a service beyond the local machine.

### Connect web, Android, and a Windows device

The web/PWA and Android clients connect to an IRAS Cloud deployment. A Windows PC can be paired through the outbound Remote Windows Agent. Remote access is not enabled merely by installing the clients: it requires pairing, a configured server URL, authentication, and the appropriate local permissions.

Follow the [full-stack run guide](docs/RUN_IRAS_FULL_STACK.md) for the complete PC + Cloud + Web + Android setup, including bridge pairing, Android build notes, and troubleshooting.

## Validation and tests

The repository includes a broad automated test suite and an integrated release validation script.

On the configured Windows development machine, run:

```powershell
.\run-v500-validation.ps1
```

The validation gate performs clean-tree checks, integrated v5 validation, Python compilation, and the full pytest suite. It requires the project's configured `.venv` and can remove generated Python caches/build artifacts as part of its cleanup.

To run pytest directly from an activated project environment:

```powershell
python -m pytest -q
```

The repository also contains a real-device smoke-test script. Automated tests cannot fully validate physical microphone/speaker behavior, every Windows configuration, external provider availability, third-party UI changes, or an actual Android installation. Use the [Remote acceptance checklist](docs/REMOTE_ACCEPTANCE_CHECKLIST_V4.md) for the relevant last-mile checks.

## Repository map

```text
.
├── clients/
│   ├── android/          # Native Android companion
│   └── web/              # Web / progressive web client
├── docs/                 # Architecture, setup, audits, and release notes
├── scripts/              # Integrated validators and project utilities
├── src/iras/             # Python runtime and agent implementation
├── tests/                # Automated unit and integration tests
├── .env.example          # Configuration template (no live secrets)
├── ARCHITECTURE.md       # Current high-level architecture
├── Dockerfile            # Cloud container build
├── pyproject.toml        # Package metadata and dependency groups
├── render.yaml           # Render service configuration
├── install.ps1           # Windows setup
├── run-iras.ps1          # Local runtime launcher
└── run-v500-validation.ps1
```

## Documentation

| Document | Description |
|---|---|
| [Architecture](ARCHITECTURE.md) | System layers, subsystem boundaries, and current v5 architecture. |
| [RC12 release notes](docs/V5_0_RC12_NOTES.md) | Goal Continuity Ledger, restart handling, and compatibility contract. |
| [RC12 full audit](docs/RC12_FULL_AUDIT_REPORT.md) | Audit scope, release identity, historical validation evidence, and limitations. |
| [RC11 perception and deliberate repair](docs/V5_0_RC11_PERCEPTION_DELIBERATION.md) | Desktop context, temporal perception, and recovery behavior. |
| [Universal terminal and voice permissions](docs/RC12_UNIVERSAL_TERMINAL_VOICE_PERMISSIONS.md) | Terminal capabilities and voice-approval boundaries. |
| [Human voice and adaptive UI](docs/RC12_HUMAN_VOICE_ADAPTIVE_UI.md) | Voice profiles and client behavior. |
| [Remote Windows access](docs/REMOTE_WINDOWS_ACCESS_V4.md) | Pairing, sessions, local policy, and remote-control security. |
| [Remote acceptance checklist](docs/REMOTE_ACCEPTANCE_CHECKLIST_V4.md) | Real-device and cloud acceptance checks. |
| [Full-stack run guide](docs/RUN_IRAS_FULL_STACK.md) | Windows, Cloud, Web, Android, and troubleshooting. |
| [Render + Supabase deployment](docs/RENDER_SUPABASE_DEPLOY.md) | Cloud deployment and persistent PostgreSQL setup. |
| [Production readiness](docs/PRODUCTION_READINESS_V4.md) | Reliability and security expectations from the v4 foundation. |

The `docs/` directory also contains historical release notes and feature matrices for earlier milestones.

## Contributing

Bug reports, reproducible issues, and focused pull requests are welcome. Before proposing a change:

1. Read [ARCHITECTURE.md](ARCHITECTURE.md) and the relevant subsystem documentation.
2. Preserve the permission, Remote Protocol, local-policy, and Emergency Stop boundaries.
3. Add or update tests for behavioral changes.
4. Run the relevant validation before submitting the change.
5. Never include secrets, private runtime state, or user data in commits or issue reports.

## License

IRAS is distributed under the [MIT License](LICENSE). Third-party packages and components remain subject to their respective licenses and notices.

---

**Maintainer:** [DARKNESS](https://github.com/Darkness0258)  
**Repository:** [Darkness0258/IRAS-COMPLETE-EDITION-](https://github.com/Darkness0258/IRAS-COMPLETE-EDITION-)
