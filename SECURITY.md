# Security Policy

## Supported Versions

IRAS is currently in release-candidate development:

| Version | Supported |
| --- | --- |
| `5.0.0-rc12` | Yes |
| Earlier release candidates | No |

## Security Model

IRAS is designed around layered, fail-closed enforcement:

- **No raw LLM execution:** Every action passes through a named, schema-validated tool in `ToolRegistry`.
- **Layered remote authorization:** Remote sessions are short-lived, bound to one paired device, capped server-side (`0=READ` to `3=CRITICAL`), and finally restricted by the local `RemoteAccessPolicy`.
- **Emergency stop:** `EmergencyStop` blocks `DeviceExecutor` below planning and can only be cleared locally.
- **Secrets protection:** Real secrets belong only in `.env`, Windows DPAPI, or the encrypted vault (`IRAS_VAULT_MASTER_KEY`). Audit logs redact credentials.
- **Untrusted external content:** Web, API, and browser responses are framed as untrusted data; network fetches block private and link-local addresses.

## Reporting a Vulnerability

If you discover a security vulnerability, please **do not** open a public issue with exploit details.

Instead, report it privately via GitHub Security Advisories on the repository:
`https://github.com/Darkness0258/IRAS-COMPLETE-EDITION-/security/advisories/new`

Please include:
- A clear description of the issue and affected component.
- Steps to reproduce or a minimal proof of concept.
- Potential impact and any suggested mitigation.

We will acknowledge receipt and work on a fix or mitigation as quickly as possible.
