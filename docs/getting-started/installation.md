# Installing IRAS

## Supported Environments

- **Windows 10 / 11** (primary desktop and device-bridge target)
- **Linux / Cloud containers** (for `iras-cloud` server deployments via `Dockerfile` / `render.yaml`)

## Prerequisites

- **Python 3.11+** (`requires-python = ">=3.11"` in `pyproject.toml`)
- **Git** (for cloning and Coding Agent worktree support)
- **PowerShell** (for Windows installer and helper scripts)

## Windows Installation

```powershell
git clone https://github.com/Darkness0258/IRAS-COMPLETE-EDITION-.git

cd IRAS-COMPLETE-EDITION-

Set-ExecutionPolicy -Scope Process Bypass

.\install.ps1
```

## Python Environment

To install manually in a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[all]"
```

## Dependencies

Core dependencies defined in `pyproject.toml` include `rich`, `httpx`, `fastapi`, `uvicorn`, `pillow`, and `edge-tts`.

Optional dependency extras:
- `identity` (`numpy`, `onnxruntime`, `opencv-python-headless`)
- `calendar` (`icalendar`, `recurring-ical-events`)
- `voice` (`numpy`, `sounddevice`, `soundfile`, `faster-whisper`)
- `browser` (`playwright`)
- `cloud` (`psycopg[binary]`)
- `packaging` (`pyinstaller`)
- `artifacts` (`python-docx`, `reportlab`, `openpyxl`, `python-pptx`)
- `crypto` (`cryptography`)
- `dev` (`pytest`)
- `all`

## Configuration

Copy `.env.example` to `.env` and set your provider keys and tokens. See [configuration.md](configuration.md) for details.

```powershell
Copy-Item .env.example .env
```

## Running IRAS

```powershell
.\run-iras.ps1
```

Installed CLI entry points include `iras`, `iras-desktop`, `iras-api`, `iras-node`, `iras-scheduler`, `iras-cloud`, `iras-cloud-client`, `iras-remote`, and `iras-device`.

## Verifying Installation

```powershell
pytest
.\run-v500-validation.ps1
```

For voice diagnostics:

```powershell
.\voice-doctor.ps1
```

## Troubleshooting

- **PowerShell execution policy blocks `install.ps1`:** Run `Set-ExecutionPolicy -Scope Process Bypass` first.
- **Broken or partial local install:** Run `.\repair-local-install.ps1` or `.\install-v4-windows.ps1`.
- **OmniParser not running:** Run `.\setup-omniparser.ps1` and check [OMNIPARSER_IRAS_SETUP.md](../OMNIPARSER_IRAS_SETUP.md).
- **Voice input/output issues:** Run `.\voice-doctor.ps1` and verify `IRAS_MIC_DEVICE` in `.env`.
