#!/usr/bin/env bash
set -Eeuo pipefail

readonly SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly SKILL_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
readonly ASSET_DIR="$SKILL_DIR/assets"

readonly ZELLIJ_VERSION="${ZELLIJ_VERSION:-0.44.3}"
readonly ZELLIJ_BIN_PATH="${ZELLIJ_BIN_PATH:-$HOME/.local/bin/zellij}"
readonly ZELLIJ_CONFIG_DIR="${ZELLIJ_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/zellij}"
readonly ZELLIJ_LAYOUT_PATH="$ZELLIJ_CONFIG_DIR/layouts/parallel-workspace.kdl"
readonly SESSION_NAME="${ZELLIJ_BOOTSTRAP_SESSION_NAME:-parallel}"
readonly ZELLIJ_WORKDIR="${ZELLIJ_WORKDIR:-$HOME}"
readonly ZELLIJ_ENABLE_SERVICE="${ZELLIJ_ENABLE_SERVICE:-1}"
readonly ZELLIJ_START_SESSION="${ZELLIJ_START_SESSION:-1}"
readonly ZELLIJ_SERVICE_NAME="${ZELLIJ_SERVICE_NAME:-zellij-parallel.service}"
readonly SYSTEMD_USER_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
readonly SYSTEMD_UNIT_PATH="$SYSTEMD_USER_DIR/$ZELLIJ_SERVICE_NAME"

TEMP_DIR=""
BACKUP_STAMP=""

log() {
    printf '[zellij-bootstrap] %s\n' "$*"
}

warn() {
    printf '[zellij-bootstrap] WARNING: %s\n' "$*" >&2
}

die() {
    printf '[zellij-bootstrap] ERROR: %s\n' "$*" >&2
    exit 1
}

cleanup() {
    if [[ -n "$TEMP_DIR" && -d "$TEMP_DIR" ]]; then
        rm -rf -- "$TEMP_DIR"
    fi
}
trap cleanup EXIT

validate_inputs() {
    [[ "$(uname -s)" == "Linux" ]] || die "only Linux is supported"
    [[ "$ZELLIJ_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "invalid ZELLIJ_VERSION: $ZELLIJ_VERSION"
    [[ "$SESSION_NAME" =~ ^[A-Za-z0-9._-]+$ ]] || die "session name may contain only letters, digits, dot, underscore, and hyphen"
    [[ "$ZELLIJ_SERVICE_NAME" =~ ^[A-Za-z0-9_.@-]+\.service$ ]] || die "invalid systemd service name: $ZELLIJ_SERVICE_NAME"
    [[ "$ZELLIJ_BIN_PATH" == /* ]] || die "ZELLIJ_BIN_PATH must be absolute: $ZELLIJ_BIN_PATH"
    [[ "$ZELLIJ_CONFIG_DIR" == /* ]] || die "ZELLIJ_CONFIG_DIR must be absolute: $ZELLIJ_CONFIG_DIR"
    [[ "$ZELLIJ_WORKDIR" == /* ]] || die "ZELLIJ_WORKDIR must be absolute: $ZELLIJ_WORKDIR"
    [[ "$ZELLIJ_BIN_PATH$ZELLIJ_CONFIG_DIR$ZELLIJ_WORKDIR" != *$'\n'* ]] || die "paths must not contain newlines"
    [[ "$ZELLIJ_BIN_PATH$ZELLIJ_CONFIG_DIR$ZELLIJ_WORKDIR" != *$'\r'* ]] || die "paths must not contain carriage returns"
    [[ "$ZELLIJ_BIN_PATH$ZELLIJ_CONFIG_DIR$ZELLIJ_WORKDIR" != *$'\t'* ]] || die "paths must not contain tabs"
    [[ -d "$ZELLIJ_WORKDIR" ]] || die "work directory does not exist: $ZELLIJ_WORKDIR"
    [[ "$ZELLIJ_ENABLE_SERVICE" == "0" || "$ZELLIJ_ENABLE_SERVICE" == "1" ]] || die "ZELLIJ_ENABLE_SERVICE must be 0 or 1"
    [[ "$ZELLIJ_START_SESSION" == "0" || "$ZELLIJ_START_SESSION" == "1" ]] || die "ZELLIJ_START_SESSION must be 0 or 1"
    [[ -f "$ASSET_DIR/config.kdl" ]] || die "missing asset: $ASSET_DIR/config.kdl"
    [[ -f "$ASSET_DIR/parallel-workspace.kdl" ]] || die "missing asset: $ASSET_DIR/parallel-workspace.kdl"
}

require_commands() {
    local command_name
    for command_name in awk cmp cp curl date dirname env install mkdir mktemp rm sha256sum sleep tar uname; do
        command -v "$command_name" >/dev/null 2>&1 || die "required command is missing: $command_name"
    done
}

detect_arch() {
    case "$(uname -m)" in
        x86_64|amd64) printf 'x86_64\n' ;;
        aarch64|arm64) printf 'aarch64\n' ;;
        *) die "unsupported Linux architecture: $(uname -m)" ;;
    esac
}

detect_shell() {
    local requested candidate
    requested="${ZELLIJ_DEFAULT_SHELL:-}"
    if [[ -n "$requested" ]]; then
        [[ "$requested" != *$'\n'* && "$requested" != *$'\r'* && "$requested" != *$'\t'* ]] || die "ZELLIJ_DEFAULT_SHELL contains a control character"
        if [[ "$requested" == */* ]]; then
            [[ -x "$requested" ]] || die "ZELLIJ_DEFAULT_SHELL is not executable: $requested"
            printf '%s\n' "$requested"
        else
            command -v "$requested" 2>/dev/null || die "ZELLIJ_DEFAULT_SHELL is not on PATH: $requested"
        fi
        return
    fi
    for candidate in zsh bash sh; do
        if command -v "$candidate" >/dev/null 2>&1; then
            command -v "$candidate"
            return
        fi
    done
    die "no supported shell found (zsh, bash, or sh)"
}

backup_stamp() {
    if [[ -z "$BACKUP_STAMP" ]]; then
        BACKUP_STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
    fi
    printf '%s\n' "$BACKUP_STAMP"
}

install_managed_file() {
    local source_file="$1" target_file="$2" mode="$3" backup_path
    install -d -m 0755 "$(dirname -- "$target_file")"
    if [[ -f "$target_file" ]] && cmp -s -- "$source_file" "$target_file"; then
        log "unchanged: $target_file"
        return
    fi
    if [[ -e "$target_file" ]]; then
        backup_path="$target_file.bak.$(backup_stamp)"
        cp -a -- "$target_file" "$backup_path"
        log "backup: $backup_path"
    fi
    install -m "$mode" -- "$source_file" "$target_file"
    log "installed: $target_file"
}

run_zellij() {
    env -u ZELLIJ -u ZELLIJ_PANE_ID -u ZELLIJ_SESSION_NAME "$ZELLIJ_BIN_PATH" "$@"
}

installed_version() {
    if [[ -x "$ZELLIJ_BIN_PATH" ]]; then
        run_zellij --version 2>/dev/null | awk '{print $2}'
    fi
}

install_zellij() {
    local current_version arch asset_base asset base_url checksum_file archive_file extract_dir
    current_version="$(installed_version)"
    if [[ "$current_version" == "$ZELLIJ_VERSION" ]]; then
        log "zellij $ZELLIJ_VERSION already installed: $ZELLIJ_BIN_PATH"
        return
    fi

    arch="$(detect_arch)"
    asset_base="zellij-${arch}-unknown-linux-musl"
    asset="$asset_base.tar.gz"
    base_url="https://github.com/zellij-org/zellij/releases/download/v${ZELLIJ_VERSION}"
    TEMP_DIR="$(mktemp -d)"
    archive_file="$TEMP_DIR/$asset"
    checksum_file="$TEMP_DIR/$asset_base.sha256sum"
    extract_dir="$TEMP_DIR/extract"

    log "downloading official zellij v$ZELLIJ_VERSION ($arch)"
    curl --fail --location --retry 3 --connect-timeout 20 --max-time 600 \
        --show-error --progress-bar "$base_url/$asset" --output "$archive_file"
    curl --fail --location --retry 3 --connect-timeout 20 --max-time 120 \
        --silent --show-error "$base_url/$asset_base.sha256sum" --output "$checksum_file"
    (cd -- "$TEMP_DIR" && sha256sum --check "$(basename -- "$checksum_file")")

    mkdir -p -- "$extract_dir"
    tar -xzf "$archive_file" -C "$extract_dir"
    [[ -f "$extract_dir/zellij" ]] || die "release archive did not contain the zellij binary"
    install_managed_file "$extract_dir/zellij" "$ZELLIJ_BIN_PATH" 0755
    [[ "$(installed_version)" == "$ZELLIJ_VERSION" ]] || die "installed zellij version verification failed"

    rm -rf -- "$TEMP_DIR"
    TEMP_DIR=""
}

kdl_escape() {
    local value="$1"
    value="${value//\\/\\\\}"
    value="${value//\"/\\\"}"
    printf '%s\n' "$value"
}

install_config() {
    local default_shell escaped_shell escaped_workdir rendered_config rendered_layout
    default_shell="$(detect_shell)"
    escaped_shell="$(kdl_escape "$default_shell")"
    escaped_workdir="$(kdl_escape "$ZELLIJ_WORKDIR")"
    TEMP_DIR="$(mktemp -d)"
    rendered_config="$TEMP_DIR/config.kdl"
    rendered_layout="$TEMP_DIR/parallel-workspace.kdl"
    while IFS= read -r line || [[ -n "$line" ]]; do
        if [[ "$line" == 'default_shell "__ZELLIJ_DEFAULT_SHELL__"' ]]; then
            printf 'default_shell "%s"\n' "$escaped_shell"
        else
            printf '%s\n' "$line"
        fi
    done < "$ASSET_DIR/config.kdl" > "$rendered_config"
    while IFS= read -r line || [[ -n "$line" ]]; do
        if [[ "$line" == '    cwd "__ZELLIJ_WORKDIR__"' ]]; then
            printf '    cwd "%s"\n' "$escaped_workdir"
        else
            printf '%s\n' "$line"
        fi
    done < "$ASSET_DIR/parallel-workspace.kdl" > "$rendered_layout"
    install_managed_file "$rendered_config" "$ZELLIJ_CONFIG_DIR/config.kdl" 0644
    install_managed_file "$rendered_layout" "$ZELLIJ_LAYOUT_PATH" 0644
    rm -rf -- "$TEMP_DIR"
    TEMP_DIR=""

    run_zellij --config-dir "$ZELLIJ_CONFIG_DIR" setup --check >/dev/null
    log "config validation passed"
}

systemd_escape_value() {
    local value="$1"
    value="${value//\\/\\\\}"
    value="${value//%/%%}"
    value="${value//\"/\\\"}"
    printf '"%s"' "$value"
}

systemd_escape_path_directive() {
    local value="$1"
    value="${value//\\/\\x5c}"
    value="${value// /\\x20}"
    value="${value//\"/\\x22}"
    value="${value//\'/\\x27}"
    value="${value//%/%%}"
    printf '%s' "$value"
}

render_systemd_unit() {
    local target_file="$1" quoted_bin quoted_config quoted_session quoted_layout quoted_workdir directive_workdir
    quoted_bin="$(systemd_escape_value "$ZELLIJ_BIN_PATH")"
    quoted_config="$(systemd_escape_value "$ZELLIJ_CONFIG_DIR")"
    quoted_session="$(systemd_escape_value "$SESSION_NAME")"
    quoted_layout="$(systemd_escape_value "$ZELLIJ_LAYOUT_PATH")"
    quoted_workdir="$(systemd_escape_value "$ZELLIJ_WORKDIR")"
    directive_workdir="$(systemd_escape_path_directive "$ZELLIJ_WORKDIR")"
    {
        printf '%s\n' '[Unit]'
        printf 'Description=Persistent Zellij parallel workspace (%s)\n' "$SESSION_NAME"
        printf '%s\n\n' 'Documentation=https://zellij.dev/documentation/'
        printf '%s\n' '[Service]'
        printf '%s\n' 'Type=oneshot' 'RemainAfterExit=yes'
        printf 'WorkingDirectory=%s\n' "$directive_workdir"
        printf 'ExecStart=%s --config-dir %s attach --create-background %s options --default-layout %s --default-cwd %s\n' "$quoted_bin" "$quoted_config" "$quoted_session" "$quoted_layout" "$quoted_workdir"
        printf 'ExecStop=-%s kill-session %s\n\n' "$quoted_bin" "$quoted_session"
        printf '%s\n' '[Install]' 'WantedBy=default.target'
    } > "$target_file"
}

systemd_user_available() {
    command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1
}

install_service() {
    local rendered_unit
    if [[ "$ZELLIJ_ENABLE_SERVICE" != "1" ]]; then
        log "systemd user unit installation disabled"
        return 0
    fi
    TEMP_DIR="$(mktemp -d)"
    rendered_unit="$TEMP_DIR/$ZELLIJ_SERVICE_NAME"
    render_systemd_unit "$rendered_unit"
    install_managed_file "$rendered_unit" "$SYSTEMD_UNIT_PATH" 0644
    rm -rf -- "$TEMP_DIR"
    TEMP_DIR=""

    if systemd_user_available; then
        systemctl --user daemon-reload
        systemctl --user enable "$ZELLIJ_SERVICE_NAME" >/dev/null
        log "enabled systemd user unit: $ZELLIJ_SERVICE_NAME"
    else
        warn "systemd user bus unavailable; unit installed but native-background mode will be used"
    fi
}

session_tabs_json() {
    local output
    output="$(run_zellij --session "$SESSION_NAME" action list-tabs --all --json 2>/dev/null)" || return 1
    [[ "$output" == \[* ]] || return 1
    printf '%s\n' "$output"
}

session_alive() {
    session_tabs_json >/dev/null
}

session_layout_ready() {
    local tabs_output panes_output
    tabs_output="$(session_tabs_json)" || return 1
    panes_output="$(run_zellij --session "$SESSION_NAME" action list-panes --json 2>/dev/null)" || return 1
    [[ "$tabs_output" != "[]" && "$panes_output" == \[* && "$panes_output" != "[]" ]]
}

wait_for_layout() {
    local attempt
    for attempt in {1..100}; do
        session_layout_ready && return
        sleep 0.1
    done
    die "session layout did not become ready: $SESSION_NAME"
}

start_native_session() {
    if session_alive; then
        wait_for_layout
        log "session already running: $SESSION_NAME"
        return
    fi
    run_zellij --config-dir "$ZELLIJ_CONFIG_DIR" \
        attach --create-background "$SESSION_NAME" options \
        --default-layout "$ZELLIJ_LAYOUT_PATH" --default-cwd "$ZELLIJ_WORKDIR"
    wait_for_layout
    log "started native background session: $SESSION_NAME"
}

start_session() {
    if [[ "$ZELLIJ_ENABLE_SERVICE" == "1" ]] && systemd_user_available && [[ -f "$SYSTEMD_UNIT_PATH" ]]; then
        if session_alive; then
            wait_for_layout
            log "session already running: $SESSION_NAME"
            return
        fi
        if systemctl --user is-active --quiet "$ZELLIJ_SERVICE_NAME"; then
            systemctl --user restart "$ZELLIJ_SERVICE_NAME"
        else
            systemctl --user start "$ZELLIJ_SERVICE_NAME"
        fi
        wait_for_layout
        log "started with systemd user unit: $ZELLIJ_SERVICE_NAME"
    else
        start_native_session
    fi
}

stop_session() {
    if [[ "$ZELLIJ_ENABLE_SERVICE" == "1" ]] && systemd_user_available && [[ -f "$SYSTEMD_UNIT_PATH" ]]; then
        systemctl --user stop "$ZELLIJ_SERVICE_NAME" || true
    fi
    if session_alive; then
        run_zellij kill-session "$SESSION_NAME"
        log "stopped session: $SESSION_NAME"
    else
        log "session is not running: $SESSION_NAME"
    fi
}

show_status() {
    [[ -x "$ZELLIJ_BIN_PATH" ]] || die "zellij is not installed at $ZELLIJ_BIN_PATH"
    log "version: $(run_zellij --version)"
    log "binary: $ZELLIJ_BIN_PATH"
    log "config: $ZELLIJ_CONFIG_DIR/config.kdl"
    log "layout: $ZELLIJ_LAYOUT_PATH"
    log "session: $SESSION_NAME"
    if systemd_user_available && [[ -f "$SYSTEMD_UNIT_PATH" ]]; then
        log "startup mode: systemd-user"
        systemctl --user is-enabled "$ZELLIJ_SERVICE_NAME" 2>/dev/null || true
    else
        log "startup mode: native-background"
    fi
    if session_alive; then
        session_tabs_json
    else
        die "session is not running: $SESSION_NAME"
    fi
}

doctor() {
    validate_inputs
    require_commands
    log "platform: Linux $(detect_arch)"
    log "target version: $ZELLIJ_VERSION"
    log "target binary: $ZELLIJ_BIN_PATH"
    log "target config: $ZELLIJ_CONFIG_DIR/config.kdl"
    log "target layout: $ZELLIJ_LAYOUT_PATH"
    log "session: $SESSION_NAME"
    log "work directory: $ZELLIJ_WORKDIR"
    log "default shell: $(detect_shell)"
    if systemd_user_available; then
        log "startup capability: systemd-user"
    else
        log "startup capability: native-background (systemd user bus unavailable)"
    fi
}

install_all() {
    doctor
    install_zellij
    install_config
    install_service
    if [[ "$ZELLIJ_START_SESSION" == "1" ]]; then
        start_session
        show_status
    else
        log "installation complete; session start skipped"
    fi
}

attach_session() {
    [[ -x "$ZELLIJ_BIN_PATH" ]] || die "zellij is not installed at $ZELLIJ_BIN_PATH"
    exec env -u ZELLIJ -u ZELLIJ_PANE_ID -u ZELLIJ_SESSION_NAME \
        "$ZELLIJ_BIN_PATH" --config-dir "$ZELLIJ_CONFIG_DIR" attach "$SESSION_NAME"
}

usage() {
    printf 'Usage: %s {doctor|install|start|status|attach|stop}\n' "$0"
}

main() {
    local action="${1:-install}"
    case "$action" in
        doctor) doctor ;;
        install) install_all ;;
        start) validate_inputs; start_session ;;
        status) validate_inputs; show_status ;;
        attach) validate_inputs; attach_session ;;
        stop) validate_inputs; stop_session ;;
        -h|--help|help) usage ;;
        *) usage >&2; die "unknown action: $action" ;;
    esac
}

main "$@"
