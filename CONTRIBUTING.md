# Contributing to IRAS

Thank you for your interest in contributing to IRAS!

## Getting Started

1. Fork the repository and clone your fork.
2. Create a Python 3.11+ virtual environment and install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[all]"
```

3. Copy `.env.example` to `.env` for local development. **Never commit `.env` or real API keys/tokens.**

## Making Changes

- Create a feature or fix branch from `main`.
- Keep changes focused and preserve the existing permissioned `ToolRegistry`, `RemoteAccessPolicy`, and `EmergencyStop` security boundaries.
- Update relevant documentation in `docs/` or `ARCHITECTURE.md` when behavior or configuration changes.

## Testing & Verification

Before opening a pull request, run:

```powershell
pytest
```

For Windows/device-bridge changes, also run the relevant validation script:

```powershell
.\run-v500-validation.ps1
```

## Pull Requests

- Provide a clear summary of what changed and why.
- Include the commands you ran and their results.
- Do not include secrets, personal data, or unverified claims about stability.
