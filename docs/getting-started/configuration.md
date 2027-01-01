# Configuring IRAS

Copy `.env.example` to `.env` before running IRAS. **Never commit `.env` or real API keys to Git.**

## Core Variables

| Variable | Purpose | Required? | Example |
| --- | --- | --- | --- |
| `IRAS_PROVIDER` | AI provider routing mode | Depends | `multi` |
| `IRAS_MODEL` | Selected AI model | Depends | `openrouter/free` |
| `IRAS_API_TOKEN` | Master API authentication token (32+ random bytes) | For configured API access | *Secret* |
| `IRAS_NODE_TOKEN` | Authentication token for paired IRAS nodes | When using node access | *Secret* |
| `IRAS_VOICE_PROFILE` | Voice profile selection | No | `iras_human` |
| `IRAS_TTS_PROVIDER` | Text-to-speech provider | No | `edge` |
| `IRAS_STT_PROVIDER` | Speech-to-text provider | No | `whisper_local` |
| `IRAS_WHISPER_MODEL` | Faster-Whisper model size | No | `base` |
| `DATABASE_URL` | PostgreSQL connection string (Supabase Session pooler, port 5432) | Cloud deployments | *Secret* |
| `IRAS_VAULT_MASTER_KEY` | URL-safe base64 32-byte key for non-Windows AES-GCM vault | Non-Windows vault | *Secret* |
| `IRAS_REMOTE_SESSION_MAX_PERMISSION_LEVEL` | Server-side ceiling for short-lived remote sessions (`0`–`3`) | No | `3` |
| `IRAS_OMNIPARSER_AUTOSTART` | Auto-start local OmniParser bridge when needed | No | `true` |
| `IRAS_V5_SCHEDULER_ENABLED` | Enable the v5 background scheduler | No | `true` |
| `IRAS_AUTONOMOUS_EXECUTION` | Enable automatic chat execution routing | No | `true` |

## Provider Keys

Configure any subset when `IRAS_PROVIDER=multi` (failover order is controlled by `IRAS_PROVIDER_ORDER`):
- `OPENROUTER_API_KEY`
- `GROQ_API_KEY`
- `CEREBRAS_API_KEY`
- `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`
- `GEMINI_API_KEY`
- Optional local fallback: `IRAS_OLLAMA_FALLBACK=true` (`IRAS_OLLAMA_BASE_URL`, `IRAS_OLLAMA_MODEL`)
