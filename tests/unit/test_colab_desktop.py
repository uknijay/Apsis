import base64
import re
import subprocess
import unittest

from providers.colab.desktop import VNC_HOST, VNC_PORT, render_bootstrap, render_stop


class DesktopBootstrapTests(unittest.TestCase):
    def test_bootstrap_is_valid_shell_and_embeds_supervisor(self):
        script = render_bootstrap("test-session-01")
        subprocess.run(["bash", "-n"], input=script, text=True, check=True)
        encoded = re.search(r"printf '%s' '([^']+)'", script).group(1)
        source = base64.b64decode(encoded).decode()
        compile(source, "supervisor.py", "exec")
        self.assertIn('"-localhost",\n                        "yes"', source)
        self.assertIn('"-rfbport", "5901"', source)
        self.assertIn('apt-cache policy firefox-esr', script)
        self.assertIn("download.mozilla.org/?product=firefox-latest-ssl", script)
        self.assertIn('test -x /usr/lib/firefox/firefox', script)
        self.assertIn('test -x /usr/lib/firefox-esr/firefox-esr', script)
        self.assertIn('update-alternatives --install /usr/bin/x-www-browser', script)
        self.assertIn('env["PIPX_HOME"] = "/home/apsis/.local/share/pipx"', source)
        self.assertIn('env["PIPX_BIN_DIR"] = "/home/apsis/.local/bin"', source)
        self.assertIn('/usr/local/share/applications/apsis-firefox.desktop', script)
        self.assertIn('Exec=/usr/local/bin/firefox %u', script)
        self.assertIn('env["SHELL"] = "/bin/bash"', source)
        self.assertIn('env["UV_LINK_MODE"] = "copy"', source)
        self.assertIn('env["NPM_CONFIG_PREFIX"] = "/home/apsis/.local"', source)
        self.assertIn('cwd=env["HOME"]', source)
        self.assertIn('user=entry.pw_uid', source)
        self.assertIn('extra_groups=[]', source)
        self.assertIn('xdg-mime', source)
        self.assertIn('apsis-firefox.desktop', source)
        self.assertIn('"text/html", "x-scheme-handler/http", "x-scheme-handler/https"', source)
        self.assertIn('"useradd", "--system"', source)
        self.assertIn('"--home-dir", "/home/apsis"', source)
        self.assertIn('stable_home = Path("/home/apsis")', source)
        self.assertIn('stable_home.mkdir(mode=0o700)', source)
        self.assertIn('os.symlink(stable_home, home)', source)
        self.assertIn('stable desktop home path already exists', source)
        self.assertIn('env["HOME"] = "/home/apsis"', source)
        self.assertIn('env["XDG_CONFIG_HOME"] = "/home/apsis/.config"', source)
        self.assertIn('env["PATH"] += ":/home/apsis/.local/bin"', source)
        self.assertIn('home = root / "home"', source)
        self.assertIn('"userdel", account', source)
        self.assertNotIn('no-sandbox', script)
        self.assertNotIn('--no-sandbox', source)
        self.assertNotIn('MOZ_DISABLE_CONTENT_SANDBOX', script + source)
        self.assertEqual(VNC_HOST, "127.0.0.1")
        self.assertEqual(VNC_PORT, 5901)
        subprocess.run(["bash", "-n"], input=render_stop("test-session-01"), text=True, check=True)

    def test_browser_and_user_install_defaults(self):
        script = render_bootstrap("test-browser-01")
        self.assertIn("/usr/share/xfce4/helpers/firefox.desktop", script)
        self.assertIn("WebBrowser=firefox", script)
        self.assertIn("/etc/xdg/xfce4/helpers.rc", script)
        self.assertIn("xdg-utils", script)
        self.assertIn("pipx", script)
        self.assertNotIn(" sudo ", script)

    def test_rejects_unsafe_session_ids(self):
        for ident in ("", "../escape", "a;touch /tmp/x", "UPPERCASE", "a" * 65):
            with self.subTest(ident=ident):
                with self.assertRaises(ValueError):
                    render_bootstrap(ident)
                with self.assertRaises(ValueError):
                    render_stop(ident)
