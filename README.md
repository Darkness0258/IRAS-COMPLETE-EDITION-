# IRAS

> An Intelligent Operating Layer for Your Digital World.

![IRAS Banner](screenshots/iras-banner.png)

[![CI](https://github.com/Darkness0258/IRAS-COMPLETE-EDITION-/actions/workflows/ci.yml/badge.svg)](https://github.com/Darkness0258/IRAS-COMPLETE-EDITION-/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Version](https://img.shields.io/badge/Version-5.0.0--rc12-orange)](pyproject.toml)

> **Status:** `5.0.0-rc12` (Release Candidate) — feature milestones are implemented and under continued validation; this is not yet a final stable release.

## Overview

**IRAS** (`iras-agent`) is a persistent, permissioned autonomous personal operating layer built in Python. It coordinates long-lived goals, schedules, memory, voice, browser automation, research, coding workflows, and authorized Windows desktop control behind a unified permissioned tool boundary.

It is designed for developers, power users, and operators who want AI agents that can work across local machines, web services, and paired clients (web and Android) without bypassing OS security, explicit user approvals, or auditability.

IRAS solves three core problems:
- **Fragmented execution:** Connects voice, web, desktop, and mobile interfaces to a single Goal + Schedule layer and multi-agent runtime.
- **Unbounded AI actions:** Enforces a `ToolRegistry` permission engine, local `RemoteAccessPolicy`, emergency stop, and fresh-observation verification before external actions run.
- **Lost context across sessions:** Uses a persistent Goal Continuity Ledger and memory layer so interrupted work resumes from fresh evidence without replaying side effects.

## Features

| System | Description |
| --- | --- |
| **Agent Runtime** | Permissioned AI agent execution with `ToolRegistry` schema validation, bounded multitasking, and dependency-aware multi-agent DAG orchestration (`orchestration.py`, `multitasking.py`, `execution_router.py`). |
| **Memory** | Persistent information management with local SQLite or cloud PostgreSQL state, durable facts, and cross-app workflow memory (`memory/`, `cloud_state.py`). |
| **Voice** | Speech input and output with local Faster-Whisper STT, Edge TTS (with Windows SAPI / browser `SpeechSynthesis` / Android `TextToSpeech` fallbacks), and multilingual English/Urdu/Roman Urdu support (`voice/`). |
| **Computer Control** | Authorized Windows desktop automation using UI Automation first, bounded OmniParser/EasyOCR visual grounding when needed, fresh-observation bindings, and `EmergencyStop` (`device_bridge/`, `vision/`). |
| **Browser Agent** | Authorized web operator and browser interactions via Playwright with configurable navigation/action timeouts and download limits (`browser/`). |
| **Coding Agent** | Engineering workflows that resolve a verified Windows project root, use isolated Git worktrees (no automatic merge), and expose bounded search/edit/test tools (`coding_agent.py`). |
| **Research Agent** | Read-only public-web research and evidence collection using `web_search`, `http_get`, and `api_request` with SSRF protection and untrusted-data framing (`research_agent.py`). |
| **Mobile Companion** | Android client integration (`clients/`) using platform `SpeechRecognizer`, authenticated cloud TTS, and native `TextToSpeech` fallback. |
| **Cloud Layer** | Connected clients and services via `iras-cloud` (FastAPI/Uvicorn), outbound-only Windows device bridge (`iras-device`), and PostgreSQL-backed deployments (e.g., Render + Supabase). |
| **Goal Continuity** | Persistent task execution context (`5.0.0-rc12` Goal Continuity Ledger) recording observations, actions, verification, failures, and blockers so interrupted tasks can resume safely. |

## Screenshots

### Web Command Center

<img src="screenshots/command-center.png" alt="IRAS Command Center" width="800">

### AI Agents

<img src="screenshots/agents.png" alt="IRAS Agents" width="800">

### Memory System

<img src="screenshots/memory.png" alt="IRAS Memory" width="800">

### Automation

<img src="screenshots/automation.png" alt="IRAS Automation" width="800">

### Settings

<img src="screenshots/settings.png" alt="IRAS Settings" width="800">

## Architecture

```text
User / Voice / Mobile / Web
          |
   V5 Goal + Schedule Layer
          |
  +-------+-----------------------------+
  |       |        |         |          |
Memory  Monitor  Research  Coding    Workflow
  |       |        |       Worktrees   Recorder
  +-------+--------+---------+----------+
          |
     V4.4 Agent Core
          |
 Permissioned ToolRegistry
          |
 Remote session / Local policy / Emergency stop
          |
 Windows bridge / Browser / Files / Git / Connectors
```

### Trust & Security Model

1. **No raw LLM execution:** Every capability is a named tool with a JSON schema validated before authorization and execution.
2. **Layered remote authorization:** Remote sessions are short-lived, bound to one paired device, capped by server permission level (`0=READ` to `3=CRITICAL`), and finally gated by the laptop-local `RemoteAccessPolicy`.
3. **Emergency stop:** `EmergencyStop` blocks `DeviceExecutor` below model/tool planning and can only be cleared locally.
4. **Fresh-observation grounding:** State-changing desktop inputs consume their observation binding and are never automatically replayed.
5. **Secrets & redaction:** Symbolic vault references only (DPAPI on Windows or `IRAS_VAULT_MASTER_KEY` AES-GCM on non-Windows); credentials are redacted from audit logs.
6. **Untrusted external data:** Web, API, and browser content is wrapped as untrusted data, and network fetches reject private/link-local destinations.

For full architectural details, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Technology Stack

- **Core Runtime:** Python 3.11+, FastAPI, Uvicorn, HTTPX, Rich, Pillow
- **Storage:** SQLite (local), PostgreSQL via `psycopg[binary]` (cloud / Supabase)
- **Voice:** `faster-whisper`, `sounddevice`, `soundfile`, `edge-tts`, Windows SAPI / browser / Android fallbacks
- **Vision & Grounding:** Windows UI Automation, optional local OmniParser / EasyOCR bridge, `numpy`, `onnxruntime`, `opencv-python-headless`
- **Browser Automation:** Playwright
- **Artifacts & Calendar:** `python-docx`, `reportlab`, `openpyxl`, `python-pptx`, `icalendar`, `recurring-ical-events`
- **Security & Crypto:** `cryptography` (AES-GCM vault), Windows DPAPI
- **Packaging & Testing:** Setuptools, PyInstaller, Pytest

## Installation

### Windows Local Install

```powershell
# Run the Windows installer script
.\install.ps1
```

Or install manually with Python 3.11+:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[all]"
```

Available optional extras in [pyproject.toml](pyproject.toml): `identity`, `calendar`, `voice`, `browser`, `cloud`, `packaging`, `artifacts`, `crypto`, `dev`, `all`.

### Running IRAS

```powershell
# Launch IRAS CLI / full stack helpers
.\run-iras.ps1

# Or use installed entry points
iras
iras-desktop
iras-api
iras-cloud
iras-cloud-client
iras-device
iras-scheduler
iras-remote
iras-node
```

### Cloud Setup (Render + Supabase)

1. Deploy `iras-cloud` using [render.yaml](render.yaml) or [Dockerfile](Dockerfile).
2. Configure `DATABASE_URL` with your PostgreSQL **Session pooler** connection string (port `5432`, not the IPv6-only direct connection string).
3. Generate and set strong random values for `IRAS_API_TOKEN`, `IRAS_NODE_TOKEN`, and `IRAS_VAULT_MASTER_KEY`.
4. Pair your Windows device using the outbound-only bridge:

```powershell
.\setup-remote-windows.ps1
.\run-iras-cloud-client.ps1
```

See [docs/RENDER_SUPABASE_DEPLOY.md](docs/RENDER_SUPABASE_DEPLOY.md) and [docs/CLOUD_DEPLOY.md](docs/CLOUD_DEPLOY.md) for step-by-step cloud deployment instructions.

## Configuration

Copy `.env.example` to `.env` and fill in your secrets (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

Key environment variables:

| Variable | Default / Example | Purpose |
| --- | --- | --- |
| `IRAS_PROVIDER` | `multi` | LLM provider routing (`groq,cerebras,cloudflare,gemini,openrouter,ollama`) |
| `OPENROUTER_API_KEY` / `GROQ_API_KEY` / `GEMINI_API_KEY` | *(empty)* | API keys for configured cloud model providers |
| `IRAS_API_TOKEN` | *(required)* | Master token (32+ random bytes) for remote/cloud API access |
| `IRAS_NODE_TOKEN` | *(required)* | Authentication token for paired IRAS nodes |
| `IRAS_VAULT_MASTER_KEY` | *(empty)* | URL-safe base64 32-byte key for non-Windows vault encryption |
| `DATABASE_URL` | *(empty)* | PostgreSQL connection string for cloud deployments |
| `IRAS_TTS_PROVIDER` / `IRAS_STT_PROVIDER` | `edge` / `whisper_local` | Voice synthesis and speech-to-text providers |
| `IRAS_OMNIPARSER_AUTOSTART` | `true` | Automatically start local OmniParser bridge when needed |
| `IRAS_REMOTE_SESSION_MAX_PERMISSION_LEVEL` | `3` | Server-side ceiling for short-lived remote sessions (`0`–`3`) |
| `IRAS_V5_SCHEDULER_ENABLED` | `true` | Enable the v5 background scheduler |

### Troubleshooting

- **Voice issues:** Run `.\voice-doctor.ps1` and check `IRAS_MIC_DEVICE` / `IRAS_MIC_ENERGY_THRESHOLD` in `.env`.
- **Broken local install:** Run `.\repair-local-install.ps1` or `.\install-v4-windows.ps1`.
- **OmniParser setup:** Run `.\setup-omniparser.ps1` and see [docs/OMNIPARSER_IRAS_SETUP.md](docs/OMNIPARSER_IRAS_SETUP.md).
- **Database unreachable on cloud startup:** Set `IRAS_DATABASE_REQUIRED=true` to fail fast instead of falling back to temporary local storage.
- **Additional notes:** See [FIX-STEPS.md](FIX-STEPS.md) and [RUN_IRAS_FULL_STACK.md](RUN_IRAS_FULL_STACK.md).

## Testing

Run the test suite with Pytest:

```powershell
pytest
```

Run the v5.0 validation and smoke scripts:

```powershell
.\run-v500-validation.ps1
.\run-v500-real-device-smoke.ps1
```

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — Integrated system architecture and trust model
- [docs/V5_0_RC12_NOTES.md](docs/V5_0_RC12_NOTES.md) — Current `5.0.0-rc12` release candidate notes
- [docs/RC12_RELEASE_CHECKLIST.md](docs/RC12_RELEASE_CHECKLIST.md) — RC12 release package & hardware validation checklist
- [docs/RC12_FULL_AUDIT_REPORT.md](docs/RC12_FULL_AUDIT_REPORT.md) — RC12 audit report
- [docs/GITHUB_SECURITY_AND_BRANCH_PROTECTION.md](docs/GITHUB_SECURITY_AND_BRANCH_PROTECTION.md) — Verified GitHub security & branch protection settings
- [docs/REMOTE_WINDOWS_ACCESS_V4.md](docs/REMOTE_WINDOWS_ACCESS_V4.md) — Outbound-only Windows remote access & security
- [docs/CLOUD_ARCHITECTURE.md](docs/CLOUD_ARCHITECTURE.md) — Cloud and paired-device architecture
- [docs/CLOUD_DEPLOY.md](docs/CLOUD_DEPLOY.md) — Cloud deployment guide
- [docs/RENDER_SUPABASE_DEPLOY.md](docs/RENDER_SUPABASE_DEPLOY.md) — Render + Supabase deployment guide
- [docs/OMNIPARSER_IRAS_SETUP.md](docs/OMNIPARSER_IRAS_SETUP.md) — Local OmniParser setup
- [docs/BUILD_APPS.md](docs/BUILD_APPS.md) — Client build notes
- [docs/README.md](docs/README.md) — Full documentation index

## Roadmap

- Complete `5.0.0-rc12` release-candidate validation and promote to a stable `5.0.0` release.
- Expand cross-device voice and mobile companion reliability across Android, desktop, and web clients.
- Continue hardening multi-agent orchestration, project-aware coding workflows, and evidence-verified recovery.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.

## Security

See [SECURITY.md](SECURITY.md) for security policies and vulnerability reporting.

## License

MIT License. See [LICENSE](LICENSE) for details.
