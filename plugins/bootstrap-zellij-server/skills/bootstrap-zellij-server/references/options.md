# Options and operations

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `ZELLIJ_VERSION` | `0.44.3` | Pinned official release to install |
| `ZELLIJ_BIN_PATH` | `$HOME/.local/bin/zellij` | Managed binary path |
| `ZELLIJ_CONFIG_DIR` | `${XDG_CONFIG_HOME:-$HOME/.config}/zellij` | Config and layout directory |
| `ZELLIJ_BOOTSTRAP_SESSION_NAME` | `parallel` | Background session and service label; avoids Zellij's reserved `ZELLIJ_SESSION_NAME` |
| `ZELLIJ_WORKDIR` | `$HOME` | Initial cwd for every layout pane |
| `ZELLIJ_DEFAULT_SHELL` | detected `zsh`, `bash`, then `sh` | Shell used for new panes |
| `ZELLIJ_ENABLE_SERVICE` | `1` | Install/use the systemd user unit when possible |
| `ZELLIJ_START_SESSION` | `1` | Start the workspace after installation |
| `ZELLIJ_SERVICE_NAME` | `zellij-parallel.service` | User-unit filename |

Use the same variable values for `install`, `start`, `status`, `attach`, and
`stop`; the script deliberately does not persist arbitrary environment
overrides. The generated unit does persist the values selected during install.

## Startup modes

- `systemd-user`: selected when `systemctl --user show-environment` succeeds.
  The installer enables the unit for the user's `default.target` and starts it.
- `native-background`: selected when no user bus exists or services are
  disabled. Zellij's `attach --create-background` creates the named session.
- Boot before login requires lingering on most systemd hosts. Enabling it is an
  administrator decision: `sudo loginctl enable-linger "$USER"`.

The unit is `Type=oneshot` with `RemainAfterExit=yes` because Zellij daemonizes
its session server. Use the script's `status` command for actual session health;
an active unit alone is not sufficient evidence.

## Layout and shortcuts

The installed `parallel-workspace.kdl` contains a `work` tab with one main pane
and two worker panes, plus a single-pane `monitor` tab. All panes start in
`ZELLIJ_WORKDIR` and run the detected default shell.

The config relies on Zellij 0.44.x defaults, matching the source server:

- `Ctrl-p`, then `n`/`r`/`d`: pane mode; create automatic/right/down pane.
- `Ctrl-p`, then `h`/`j`/`k`/`l`: focus panes; `x`: close focused pane.
- `Ctrl-t`, then `n`: new tab; `r`: rename; `s`: synchronize pane input.
- `Alt-h`/`j`/`k`/`l`: move focus directly; `Alt-n`: create a pane.
- `Ctrl-o`, then `w`: session manager; `d`: detach.
- `Ctrl-q`: quit the client/session according to current Zellij behavior.

## Troubleshooting

- `systemctl --user` reports no bus: use the native-background fallback. A
  normal SSH/PAM login or linger-enabled user manager can provide the bus later.
- Session exists but tabs are briefly empty: background creation is
  asynchronous; wait one second and rerun `status`.
- Existing session has a different layout: do not kill it implicitly. Pick a
  new `ZELLIJ_BOOTSTRAP_SESSION_NAME`, or stop the old session only with user
  approval.
- Config check fails: restore the printed `.bak.<UTC timestamp>` file, then run
  `zellij --config-dir DIR setup --check` before retrying.
- `$HOME/.local/bin` is absent from `PATH`: call the binary by its absolute path
  or add that directory to the user's shell profile separately.
