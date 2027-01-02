# IRAS Documentation

Welcome to the IRAS technical documentation.

The current repository implementation identifies itself as
IRAS 5.0.0-rc12.

This documentation covers the current architecture,
installation, configuration, development, security,
deployment, and historical releases.

## Documentation Sections

- Getting Started
- System Architecture
- Development
- Security
- Deployment
- API Reference
- Release History

## Current Release

See [RC12 Release Notes](V5_0_RC12_NOTES.md).

See [RC12 Release Checklist](RC12_RELEASE_CHECKLIST.md).

See [RC12 Full Audit](RC12_FULL_AUDIT_REPORT.md).

See [System Architecture](../ARCHITECTURE.md).

## Getting Started

- [RUN_IRAS_FULL_STACK.md](RUN_IRAS_FULL_STACK.md) — Running the full IRAS stack locally.
- [BUILD_APPS.md](BUILD_APPS.md) — Client build notes.
- [OMNIPARSER_IRAS_SETUP.md](OMNIPARSER_IRAS_SETUP.md) — Local OmniParser setup and on-demand lifecycle.
- [HUMAN_SPEECH.md](HUMAN_SPEECH.md) — Spoken-output preprocessing.
- [RC12_HUMAN_VOICE_ADAPTIVE_UI.md](RC12_HUMAN_VOICE_ADAPTIVE_UI.md) — RC12 human voice and adaptive UI notes.
- [RC12_VOICE_HOTFIX.md](RC12_VOICE_HOTFIX.md) — RC12 voice reliability hotfix notes.
- [ROLEPLAY_GUIDE.md](ROLEPLAY_GUIDE.md) / [SELF_ADAPTING_PERSONALITY.md](SELF_ADAPTING_PERSONALITY.md) — Bounded persona behavior.

## System Architecture

- [System Architecture](../ARCHITECTURE.md) — Integrated system architecture and trust model.
- [CLOUD_ARCHITECTURE.md](CLOUD_ARCHITECTURE.md) — Cloud and paired-device architecture.
- [MULTIMODAL_GROUNDING_V3.7.0.md](MULTIMODAL_GROUNDING_V3.7.0.md) — Scene graph, confidence, WebView grounding, and ROI perception foundation.
- [CROSS_APP_WORKFLOW_MEMORY_V3.6.0.md](CROSS_APP_WORKFLOW_MEMORY_V3.6.0.md) — Verified cross-app ephemeral context.
- [AUTONOMOUS_DECISION_LAYER_V3.6.0.md](AUTONOMOUS_DECISION_LAYER_V3.6.0.md) — Bounded autonomous decision policy.

## Development

- [CODING_AGENT_RC3.md](CODING_AGENT_RC3.md) — Coding Agent workflow notes.
- [CLOUD_AI_AGENT_RC3.md](CLOUD_AI_AGENT_RC3.md) — Cloud AI agent notes.
- [CLOUD_WORKSPACE_RC3.md](CLOUD_WORKSPACE_RC3.md) — Cloud workspace notes.
- [UI_UX_PROFESSIONAL_RC3.md](UI_UX_PROFESSIONAL_RC3.md) — Web UI/UX notes.
- [CONTRIBUTING.md](../CONTRIBUTING.md) — Contributing guidelines.

## Security

- [SECURITY.md](../SECURITY.md) — Security policy and vulnerability reporting.
- [GITHUB_SECURITY_AND_BRANCH_PROTECTION.md](GITHUB_SECURITY_AND_BRANCH_PROTECTION.md) — Verified GitHub security and `main` branch protection settings.
- [REMOTE_WINDOWS_ACCESS_V4.md](REMOTE_WINDOWS_ACCESS_V4.md) — Outbound-only Windows access, sessions, DPAPI, local policy, emergency stop, and setup/uninstall.
- [RC12_UNIVERSAL_TERMINAL_VOICE_PERMISSIONS.md](RC12_UNIVERSAL_TERMINAL_VOICE_PERMISSIONS.md) — RC12 terminal and voice permission boundaries.
- [MASTER_CONTROL_RC3.md](MASTER_CONTROL_RC3.md) — Master control execution boundaries.
- [EMERGENCY_MASTER_EXECUTION.md](EMERGENCY_MASTER_EXECUTION.md) — Emergency master execution notes.

## Deployment

- [CLOUD_DEPLOY.md](CLOUD_DEPLOY.md) — Cloud deployment guide.
- [RENDER_SUPABASE_DEPLOY.md](RENDER_SUPABASE_DEPLOY.md) — Render + persistent PostgreSQL (Supabase) deployment.
- [PRODUCTION_READINESS_V4.md](PRODUCTION_READINESS_V4.md) — v4 reliability, perception, verification, provider, voice, observability, and acceptance contract.
- [REMOTE_ACCEPTANCE_CHECKLIST_V4.md](REMOTE_ACCEPTANCE_CHECKLIST_V4.md) — Real-device/cloud acceptance checklist.

## Release History

### v5.0 Release Candidates
- [V5_0_RC12_NOTES.md](V5_0_RC12_NOTES.md) — Current release candidate (`5.0.0-rc12`).
- [V5_0_RC11_PERCEPTION_DELIBERATION.md](V5_0_RC11_PERCEPTION_DELIBERATION.md)
- [V5_0_RC10_FULL_WEB_ACCESS.md](V5_0_RC10_FULL_WEB_ACCESS.md)
- [V5_0_RC9_MULTILINGUAL_VOICE.md](V5_0_RC9_MULTILINGUAL_VOICE.md)
- [V5_0_RC8_STRENGTHENING.md](V5_0_RC8_STRENGTHENING.md)
- [V5_0_RC7_COGNITIVE_CORE.md](V5_0_RC7_COGNITIVE_CORE.md)
- [V5_0_RC6_AUTOMATION_VOICE.md](V5_0_RC6_AUTOMATION_VOICE.md)
- [V5_0_RC5_NOTES.md](V5_0_RC5_NOTES.md)
- [V5_0_RC4_NOTES.md](V5_0_RC4_NOTES.md)
- [V5_0_RC3_NOTES.md](V5_0_RC3_NOTES.md) / [V5_0_RC3_ARCHITECTURE.md](V5_0_RC3_ARCHITECTURE.md)
- [V5_0_RC2_NOTES.md](V5_0_RC2_NOTES.md)

### v4.x Historical Notes
- [V4_4_FINAL_NOTES.md](V4_4_FINAL_NOTES.md), [V4_4_RC2_NOTES.md](V4_4_RC2_NOTES.md), [V4_4_RC1_NOTES.md](V4_4_RC1_NOTES.md)
- [V4_3_AUDIT_REPORT.md](V4_3_AUDIT_REPORT.md), [V4_3_RC8_NOTES.md](V4_3_RC8_NOTES.md)–[V4_3_RC1_NOTES.md](V4_3_RC1_NOTES.md)
- [V4_2_RC6_NOTES.md](V4_2_RC6_NOTES.md)–[V4_2_RC1_NOTES.md](V4_2_RC1_NOTES.md)
- [V4_1_RC1_NOTES.md](V4_1_RC1_NOTES.md)
- [V4_FINAL_NOTES.md](V4_FINAL_NOTES.md), [V4_RC2_NOTES.md](V4_RC2_NOTES.md)
