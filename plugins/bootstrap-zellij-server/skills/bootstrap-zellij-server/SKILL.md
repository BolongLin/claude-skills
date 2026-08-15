---
name: bootstrap-zellij-server
description: Install, configure, and operate a persistent multi-pane Zellij workspace on a Linux server. Use when Codex needs to initialize Zellij on a fresh or remote Linux host, reproduce this server's compact terminal-multiplexing setup, create a background parallel-work session, add a systemd user service, diagnose a Zellij installation, or customize the session name, workspace directory, shell, layout, binary version, or startup behavior.
---

# Bootstrap a Zellij server

Use the bundled Bash script as the deterministic entry point. It installs a
pinned official Zellij release with checksum verification, preserves replaced
files as timestamped backups, installs a compact configuration and parallel
workspace layout, and starts a named background session. It uses a systemd user
unit when the user bus is available and falls back to Zellij's native detached
session mode otherwise.

## 1. Inspect before changing

Resolve this skill's directory and run the non-mutating preflight:

```bash
SKILL_ROOT=/absolute/path/to/bootstrap-zellij-server
bash "$SKILL_ROOT/scripts/bootstrap-zellij.sh" doctor
```

Also inspect an existing `${XDG_CONFIG_HOME:-$HOME/.config}/zellij/config.kdl`
and `zellij list-sessions`. Do not kill or replace live sessions. The installer
backs up a different config before replacing it, but mention the backup when an
existing personalized config is present.

## 2. Select the target

Default to session `parallel`, work directory `$HOME`, an automatically detected
`zsh`/`bash`/`sh`, Zellij `0.44.3`, and `$HOME/.local/bin/zellij`. Override only
what the task requires:

```bash
export ZELLIJ_BOOTSTRAP_SESSION_NAME=project
export ZELLIJ_WORKDIR=/srv/project
export ZELLIJ_DEFAULT_SHELL=/bin/bash
```

Read [references/options.md](references/options.md) for all supported variables,
service behavior, shortcuts, and troubleshooting. Keep the bundled web server
disabled unless the user separately requests remote browser access and accepts
the authentication and TLS implications.

## 3. Install and start

Run:

```bash
bash "$SKILL_ROOT/scripts/bootstrap-zellij.sh" install
```

The install is rootless and idempotent. It downloads only an official Linux
musl release, verifies its published SHA-256 file, writes the config and layout,
installs `zellij-parallel.service`, and starts the session when
`ZELLIJ_START_SESSION=1`.

If `systemctl --user` has no bus, accept the native-background fallback. Do not
try to repair a missing login session with `sudo`. For boot startup before the
first login, present `sudo loginctl enable-linger "$USER"` as an explicit,
optional administrator action.

## 4. Verify

Require all of these checks to succeed:

```bash
bash "$SKILL_ROOT/scripts/bootstrap-zellij.sh" status
"$HOME/.local/bin/zellij" --config-dir "${XDG_CONFIG_HOME:-$HOME/.config}/zellij" setup --check
"$HOME/.local/bin/zellij" --session "${ZELLIJ_BOOTSTRAP_SESSION_NAME:-parallel}" action list-tabs --all --json
```

If a custom `ZELLIJ_BIN_PATH` or `ZELLIJ_CONFIG_DIR` was used, substitute those
paths. Verify that the workspace contains `work` and `monitor` tabs after the
background session has initialized. Attach only when an interactive terminal is
available:

```bash
bash "$SKILL_ROOT/scripts/bootstrap-zellij.sh" attach
```

Report the installed version, binary/config/layout paths, session name, startup
mode (`systemd-user` or `native-background`), validation results, and any backup
paths printed by the installer.

## Operations

Use the same environment overrides for every operation:

```bash
bash "$SKILL_ROOT/scripts/bootstrap-zellij.sh" start
bash "$SKILL_ROOT/scripts/bootstrap-zellij.sh" status
bash "$SKILL_ROOT/scripts/bootstrap-zellij.sh" stop
```

`stop` intentionally terminates the named session and its pane processes. Run it
only when the user explicitly asks to stop that workspace.
