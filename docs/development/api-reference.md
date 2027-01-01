# API Reference

Routes are defined in `src/iras/api.py` (local API) and `src/iras/cloud_api.py` (cloud API).

When the local API is running, FastAPI exposes its generated OpenAPI schema at `/openapi.json` (e.g., `http://127.0.0.1:8765/openapi.json` when configured on port `8765`).

> **Security:** Never publish real authentication tokens in examples or requests.

## Local API (`src/iras/api.py`)

| Method | Endpoint | Purpose | Authentication |
| --- | --- | --- | --- |
| `GET` | `/health` | Local API health check | None |
| `GET` | `/tools` | List available registered tools | Local |
| `POST` | `/chat` | Submit a chat turn to the local runtime | Local |

## Cloud API (`src/iras/cloud_api.py`)

| Method | Endpoint | Purpose | Authentication |
| --- | --- | --- | --- |
| `GET` | `/health` | Cloud service health check | None |
| `GET` | `/ready` | Cloud readiness and DB status | None |
| `GET` | `/v1/providers/status` | Provider availability and cooldown status | `_authorized` (`IRAS_API_TOKEN`) |
| `GET` | `/v1/agent/status` | Agent runtime status | `_authorized` (`IRAS_API_TOKEN`) |
| `GET` | `/v1/tools` | List model-facing tools | `_authorized` (`IRAS_API_TOKEN`) |
| `POST` | `/v1/chat/stream` | Stream chat responses | `_authorized` (`IRAS_API_TOKEN`) |
| `POST` | `/v1/multitask/runs` | Start a bounded parallel multitask run | `_authorized` + remote session |
| `GET` | `/v1/multitask/runs/{run_id}` | Inspect a multitask run | `_authorized` |
| `DELETE` | `/v1/multitask/runs/{run_id}` | Cancel a multitask run | `_authorized` |
| `GET` | `/v1/coding-agent/status` | Coding Agent status | `_authorized` |
| `GET` | `/v1/coding-agent/projects` | List discovered Windows projects | `_authorized` + remote session |
| `POST` | `/v1/coding-agent/project` | Select active Windows project | `_authorized` + remote session |
| `POST` | `/v1/coding-agent/runs` | Start a Coding Agent DAG run | `_authorized` + remote session |
| `GET` | `/v1/coding-agent/runs/{run_id}` | Get Coding Agent run status | `_authorized` |
| `GET` | `/v1/coding-agent/runs/{run_id}/diff` | Get Coding Agent diff | `_authorized` |
| `POST` | `/v1/coding-agent/runs/{run_id}/pause` | Pause Coding Agent run | `_authorized` |
| `POST` | `/v1/coding-agent/runs/{run_id}/resume` | Resume Coding Agent run | `_authorized` |
| `POST` | `/v1/coding-agent/runs/{run_id}/cancel` | Cancel Coding Agent run | `_authorized` |
| `GET` | `/v1/research-agent/status` | Research Agent status | `_authorized` |
| `POST` | `/v1/research-agent/runs` | Start a read-only Research Agent run | `_authorized` |
| `GET` | `/v1/research-agent/runs/{run_id}` | Get Research Agent run status | `_authorized` |
| `GET` | `/v1/software-installer/status` | Software Installer Agent status | `_authorized` |
| `GET` | `/v1/software-installer/search` | Search WinGet packages | `_authorized` |
| `POST` | `/v1/software-installer/runs` | Start an installer/lifecycle run | `_authorized` + remote session |
| `POST` | `/v1/orchestration/runs` | Start a multi-agent DAG run | `_authorized` |
| `GET` | `/v1/orchestration/runs` | List orchestration runs | `_authorized` |
| `GET` | `/v1/orchestration/runs/{run_id}` | Get orchestration run details | `_authorized` |
| `POST` | `/v1/orchestration/runs/{run_id}/pause` | Pause orchestration run | `_authorized` |
| `POST` | `/v1/orchestration/runs/{run_id}/resume` | Resume orchestration run | `_authorized` |
| `POST` | `/v1/orchestration/runs/{run_id}/retry` | Retry orchestration run | `_authorized` |
| `POST` | `/v1/orchestration/runs/{run_id}/rollback` | Roll back orchestration run | `_authorized` |
| `DELETE` | `/v1/orchestration/runs/{run_id}` | Cancel/delete orchestration run | `_authorized` |
| `GET` | `/v1/voice/catalog` | List available voices | `_authorized` |
| `GET` | `/v1/voice/profiles` | List voice profiles | `_authorized` |
| `POST` | `/v1/voice/resolve` | Resolve voice settings | `_authorized` |
| `GET` | `/v1/voice/health` | Voice synthesis health | `_authorized` |
| `POST` | `/v1/tts` | Synthesize speech audio | `_authorized` |
| `POST` | `/v1/devices/pair` | Pair a Windows device bridge | `_authorized` |
| `GET` | `/v1/devices` | List paired devices | `_authorized` |
| `GET` | `/v1/device/commands/next` | Long-poll next command for paired device | `_device_authorized` |
| `GET` | `/v1/remote/policy` | Read remote policy ceiling | `_authorized` |
| `POST` | `/v1/remote/sessions` | Mint a short-lived remote session | `_authorized` |
| `GET` | `/v1/remote/sessions` | List active remote sessions | `_authorized` |
| `DELETE` | `/v1/remote/sessions/{session_id}` | Revoke a remote session | `_authorized` |
| `POST` | `/v1/remote/invoke` | Invoke a remote device command | `_authorized` + remote session |
| `GET` | `/v1/v5/status` | v5 operating-layer status | `_authorized` |
| `GET` | `/v1/v5/features` | List v5 feature families | `_authorized` |
| `GET` | `/v1/v5/migrations` | List v5 migration status | `_authorized` |
| `GET` | `/v1/v5/goals` | List v5 goals | `_authorized` |
| `POST` | `/v1/v5/goals` | Create a v5 goal | `_authorized` |
| `GET` | `/v1/v5/schedules` | List v5 schedules | `_authorized` |
| `POST` | `/v1/v5/schedules` | Create a v5 schedule | `_authorized` |
| `DELETE` | `/v1/v5/schedules/{job_id}` | Delete a v5 schedule | `_authorized` |
