"""Generate a session-scoped desktop bootstrap for an approved Colab runtime.

Rendering has no side effects. Execution requires an authorized Linux runtime
with apt and root access. Transport must forward only 127.0.0.1:5901.
"""
import base64
import re
from pathlib import Path

VNC_HOST = "127.0.0.1"
VNC_PORT = 5901
_SOURCE = Path(__file__).with_name("desktop-supervisor.py")
_SESSION = re.compile(r"[a-z0-9][a-z0-9-]{7,63}\Z")


def render_bootstrap(session_id: str, *, prepare_only: bool = False) -> str:
    """Return shell text to install dependencies and start a managed desktop."""
    if not _SESSION.fullmatch(session_id):
        raise ValueError("invalid desktop session identifier")
    source = base64.b64encode(_SOURCE.read_bytes()).decode("ascii")
    return f"""#!/bin/bash
set -euo pipefail
test "$(id -u)" = 0
export DEBIAN_FRONTEND=noninteractive LC_ALL=C
apt-get update
apt-get install -y --no-install-recommends tigervnc-standalone-server dbus-x11 xfce4-session xfce4-panel xfdesktop4 xfwm4 xfce4-settings xfce4-terminal xfce4-appfinder thunar mousepad x11-utils xauth fonts-dejavu-core python3 python3-venv python3-pip pipx git build-essential pkg-config ca-certificates xdg-utils sensible-utils curl wget nano
# Mozilla's native Firefox works with this runtime's restricted namespaces.
# An Ubuntu snap launcher can exist without a working snap daemon.
if ! test -x /usr/lib/firefox/firefox && ! test -x /usr/lib/firefox-esr/firefox-esr; then
  if apt-cache policy firefox-esr | grep -Eq "^[[:space:]]*Candidate: [^ (]"; then
    apt-get install -y --no-install-recommends firefox-esr
  else
    apt-get install -y --no-install-recommends curl xz-utils libgtk-3-0t64 libdbus-glib-1-2 libasound2t64
    browser_tmp=$(mktemp -d)
    trap 'rm -rf "$browser_tmp"' EXIT
    curl --proto '=https' --proto-redir '=https' --fail --location --retry 2 --max-time 110 'https://download.mozilla.org/?product=firefox-latest-ssl&os=linux64&lang=en-US' -o "$browser_tmp/firefox.tar.xz"
    tar -xJf "$browser_tmp/firefox.tar.xz" -C "$browser_tmp"
    install -d /opt/apsis-browser /usr/local/share/applications
    mv "$browser_tmp/firefox" /opt/apsis-browser/firefox
    ln -s /opt/apsis-browser/firefox/firefox /usr/local/bin/firefox
    update-alternatives --install /usr/bin/x-www-browser x-www-browser /usr/local/bin/firefox 100
    cat >/usr/local/share/applications/apsis-firefox.desktop <<'DESKTOP'
[Desktop Entry]
Name=Firefox
Exec=/usr/local/bin/firefox %u
Icon=/opt/apsis-browser/firefox/browser/chrome/icons/default/default128.png
Type=Application
Categories=Network;WebBrowser;
MimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;
DESKTOP
  fi
fi
# XFCE's Web Browser button uses its helper registry, independently of MIME.
# Set only the system default so restored per-user preferences still win.
test -r /usr/share/xfce4/helpers/firefox.desktop
install -d /etc/xdg/xfce4
touch /etc/xdg/xfce4/helpers.rc
sed -i 's/^WebBrowser=.*/WebBrowser=firefox/' /etc/xdg/xfce4/helpers.rc
grep -qx 'WebBrowser=firefox' /etc/xdg/xfce4/helpers.rc ||
  echo 'WebBrowser=firefox' >> /etc/xdg/xfce4/helpers.rc
umask 077
mkdir -m 711 /tmp/apsis-desktop-{session_id}
printf '%s' '{source}' | base64 -d > /tmp/apsis-desktop-{session_id}/supervisor.py
python3 /tmp/apsis-desktop-{session_id}/supervisor.py {"prepare" if prepare_only else "start"} {session_id}
"""


def render_stop(session_id: str) -> str:
    """Return shell text to stop only the specified managed desktop."""
    if not _SESSION.fullmatch(session_id):
        raise ValueError("invalid desktop session identifier")
    return f"python3 /tmp/apsis-desktop-{session_id}/supervisor.py stop {session_id}\n"
