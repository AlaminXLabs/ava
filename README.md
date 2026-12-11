# AVA

![AVA logo](assets/logo.png)

A modular autonomous AI agent that runs on Android Termux and on Linux/macOS
laptops. Inspired by Hermes Agent and OpenClaw. All code here is original
and protected by copyright. No code from Hermes Agent or OpenClaw is included.

## Features

- Chat in the terminal (OpenRouter, free models supported), English or Bengali
- Autonomous tool loop: shell, files, web, GitHub, Telegram, Discord, scheduler
- Command approval: safe commands run, risky ones ask, destructive ones are blocked
- Skills and toolsets; AVA can build and test its own tools
- Self-improvement: learns reusable skills from its own work
- Persistent memory: facts, past talk, tasks, mistakes and solutions

### Useful commands

    ava-evolve               what AVA taught itself (also: list, check, test, undo <name>)
    ava-memory list          saved facts
    ava-memory work [words]  past tasks, mistakes and solutions
    ava-skills list          saved skills
    ava-tools list           tools and toolsets

## Install

### Android Termux

    pkg update -y && pkg install -y curl
    curl -fsSL https://raw.githubusercontent.com/AlaminXLabs/ava/main/install.sh | sh
    ava setup

### Linux (Debian/Ubuntu) or macOS (needs Homebrew)

    curl -fsSL https://raw.githubusercontent.com/AlaminXLabs/ava/main/install.sh | sh
    ava setup

If `ava` is not found, add the folder printed by the installer to your PATH.

### Windows

Use WSL (Ubuntu) and follow the Linux steps. Native Windows is not supported
because the shell tool needs `sh`.

### Alternative: pip

    pip install git+https://github.com/AlaminXLabs/ava.git

## First run

1. Create a free key at https://openrouter.ai/keys
2. Run `ava setup`, paste the key (hidden), choose a free model
3. Run `ava chat`

## Commands

    ava setup [--reset]      set OpenRouter key and model
    ava chat                 interactive chat (inside: /clear /lang bn|en /model /exit)
    ava ask "question"       one question
    ava github               connect a GitHub classic token (hidden input)
    ava lang bn|en           reply language
    ava forget               delete saved conversation
    ava models               list free OpenRouter models
    ava status               show configuration

## Safety

- Keys are stored in ~/.ava/config.json (permissions 600), never in this repo.
- Shell commands outside a small read-only list need your approval.
- Destructive patterns (like deleting your home folder) are blocked.
- For GitHub use a classic token with only the `repo` scope and an expiry date.
- Free models are sometimes unreliable at tool calling; try another model if so.

## License

All rights reserved. This is source-available, NOT open source. Using, copying or modifying the code requires written permission from the owner. See LICENSE.
