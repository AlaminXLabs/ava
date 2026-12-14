# AUTONEX - PROGRESS

Env: Android Termux, Python 3. Path: ~/autonex
License: MIT (own code). Hermes Agent / OpenClaw are only inspiration;
if any of their code is ever copied, keep their original license notices.

## Rules
- One feature at a time. Test before next. Fix errors first.
- Each step: complete files, exact Termux commands.

## Done
- [x] Step 1: folders, LICENSE, PROGRESS.md

## Todo (in order)
- [x] 2 Config + secure key storage (done, tested)
- [x] 3 OpenRouter provider (done, tested). Other providers later
- [ ] 4 Core agent loop + CLI chat
- [ ] 5 Permissions + command approval
- [ ] 6 Shell tool
- [ ] 7 File + coding tools
- [ ] 8 Task planning
- [ ] 9 Persistent memory + recall
- [ ] 10 Web research + browser automation
- [ ] 11 Skills (auto create/improve)
- [ ] 12 Multi-agent / specialists
- [ ] 13 MCP + plugins
- [ ] 14 Scheduler / background
- [ ] 15 Telegram, Discord, WhatsApp
- [ ] 16 Voice
- [ ] 17 Install script + README
- Terminal output must be English (Bengali breaks in Termux)
- Step 4 chat written. Step 5 (tool loop + shell + approval) written, testing
- Step 4 chat written. Step 5 (tool loop + shell + approval) written, testing
- Step 5.1: persistent history (~/.autonex/history.json) + language bn/en written, testing
- Step 5.1: persistent history (~/.autonex/history.json) + language bn/en written, testing
- Step 5.2: parser accepts <function=...> format too; prompt says memory is automatic
- Step 6: github tool + autonex github command added (cli patched)
- Step 6.1: autonex publish + github tool publish_project (uploads source + README/install.sh to PUBLIC repo)
- Step 7: Telegram bot (autonex telegram setup | run | remove) written, testing

## Queue (user requests, in order)
1. Telegram (step 7, in progress)
2. Rename to AUTONEX (script: package dir, command, ~/.autonex config folder, README, pyproject)
3. License: change to proprietary all-rights-reserved (user wants permission required; do NOT run autonex publish before)
4. Many API keys + auto-switch when a free limit ends + pick model per task (providers beyond OpenRouter)
5. Multi-agent + self-improving loop
6. GitHub: any action the token allows (generic API action, approval for writes)
7. Add features by asking the agent in chat (plugins, with approval)
8. One-command full setup
9. WhatsApp (Baileys, pairing code), web research, skills, MCP, scheduler, voice
- Step 8: renamed to AUTONEX (folder ~/autonex, command autonex, config ~/.autonex). Old ~/xlab-agent and ~/.xlab kept as backup until confirmed
- Step 9: license changed to AUTONEX Source-Available (All Rights Reserved), README/pyproject updated, banner added, logo in assets/logo.png (if found)
- Step 10: provider pool (providers/compat.py, pool.py), provider_cmd.py (autonex provider add|list|test|model|tag|enable|disable|remove), /addkey in chat+Telegram, auto-switch on limits, simple per-task tags

## Queue update (user changed the order)
11. Self-improving loop (lessons + skills saved to disk, used next time)
12. GitHub: any action the token allows
13. WhatsApp, Discord, Slack, Email
14. Image generation (any capable model explains, agent executes)
Later: autonex run (all services in one command), multi-agent, add features via chat, one-command install, web research, MCP, scheduler, voice

## Queue update (user changed the order)
11. Self-improving loop (lessons + skills saved to disk, used next time)
12. GitHub: any action the token allows
13. WhatsApp, Discord, Slack, Email
14. Image generation (any capable model explains, agent executes)
Later: autonex run (all services in one command), multi-agent, add features via chat, one-command install, web research, MCP, scheduler, voice

## AVA upgrade (Hermes + OpenClaw ideas) - started 2026-12-12
Rules: one phase at a time, test before next, never touch ~/.ava data,
never change provider/model/keys, no code copied from upstream.
Baseline before changes: 24 tests OK; ava-doctor 13 pass, 4 FAIL, 1 skip
(OpenRouter free limit x3, provider "openrouter" model field holds its key).
Backups: ~/ava-source-backup-20261212-0504.tar.gz, ~/ava-data-backup-20261212-0502.tar.gz

### Phase 0 - audit: DONE
### Phase 1 - unified core: DONE (42 tests OK)
- ava/core/interfaces.py: ToolSpec, ToolResult, list_specs, run_tool (additive)
- ava/core/settings.py: read-only config view, defaults, secret masking, check()
- tests/test_core_interfaces.py, test_core_settings.py, test_cli_regression.py
### Phase 2 - skills engine: TODO

### Phase 2 - skills engine: DONE (64 tests OK)
- ava/core/codescan.py (static scan), loader gate in ava/tools/__init__.py
- ava/core/skillpack.py + ava/skillpack_cmd.py: pack / inspect-pack / install-pack
### Phase 3 - custom tool builder: DONE (73 tests OK)
- ava/core/toolkit.py: validate, versions, rollback, duplicates, docs, run log
- ava/toolkit_cmd.py: tool-check, tool-doc, tool-versions, tool-rollback, tool-log
- maketool keeps history before overwrite/delete (backup: maketool.py.before_toolkit)
### Phase 4 - web research: TODO
