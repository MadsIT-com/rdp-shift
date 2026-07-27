#!/bin/sh

set -eu

PROJECT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
INSTALL_PREFIX=${PREFIX:-"$HOME/.local"}
BIN_DIR="$INSTALL_PREFIX/bin"
DATA_ROOT=${XDG_DATA_HOME:-"$HOME/.local/share"}
APPLICATIONS_DIR="$DATA_ROOT/applications"
LAUNCHER_PATH="$BIN_DIR/rdp-shift"
DESKTOP_PATH="$APPLICATIONS_DIR/rdp-shift.desktop"
DESKTOP_TEMP=$(mktemp "${TMPDIR:-/tmp}/rdp-shift.desktop.XXXXXX")
trap 'rm -f "$DESKTOP_TEMP"' EXIT HUP INT TERM

missing=""
for command_name in python3 xfreerdp3; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        missing="$missing $command_name"
    fi
done

if ! /usr/bin/python3 -c 'import dbus; import cryptography; import PyQt6' >/dev/null 2>&1; then
    missing="$missing python3-dbus/python3-cryptography/python3-pyqt6"
fi

if [ -n "$missing" ]; then
    printf 'Missing dependencies:%s\n' "$missing" >&2
    printf '%s\n' 'On Debian 13: sudo apt install freerdp3-x11 python3-dbus python3-cryptography python3-pyqt6' >&2
    exit 1
fi

install -d -m 755 "$BIN_DIR" "$APPLICATIONS_DIR"
install -m 755 "$PROJECT_DIR/rdp-shift" "$LAUNCHER_PATH"

/usr/bin/python3 - "$PROJECT_DIR/rdp-shift.desktop.in" "$DESKTOP_TEMP" "$LAUNCHER_PATH" <<'PY'
from pathlib import Path
import sys

template = Path(sys.argv[1]).read_text(encoding="utf-8")
launcher = sys.argv[3]
escaped = launcher.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
Path(sys.argv[2]).write_text(
    template.replace("@RDP_SHIFT_EXEC@", f'"{escaped}"'),
    encoding="utf-8",
)
PY

install -m 644 "$DESKTOP_TEMP" "$DESKTOP_PATH"

# Remove launcher files left by pre-RDPShift development builds.
rm -f -- "$BIN_DIR/quick-rdp" "$APPLICATIONS_DIR/quick-rdp.desktop"

if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$DESKTOP_PATH"
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPLICATIONS_DIR"
fi
if command -v kbuildsycoca6 >/dev/null 2>&1; then
    kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
fi

printf 'Installed RDPShift to %s\n' "$LAUNCHER_PATH"
