import os
import uuid
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from providers.colab.workspace_transfer import _REMOTE, capture, restore


class ColabUserEnvironmentTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop environment")
    def test_user_environment_roundtrips_at_the_same_home_path(self):
        # Run the transfer script in an isolated directory, without changing UID.
        script = _REMOTE[:_REMOTE.index("root = pathlib.Path")] + _REMOTE[
            _REMOTE.index("os.umask"):]
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder) / "home"
            home.mkdir()
            venv = home / ".venvs" / "persistent"
            # Match the guest's system interpreter. CI's host venv often points
            # into a runner-private path that must never be restored on Colab.
            guest_python = next(path for path in ("/usr/bin/python3", "/usr/local/bin/python3")
                                if Path(path).is_file())
            subprocess.run(
                [guest_python, "-m", "venv", "--without-pip", str(venv)], check=True,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            python = venv / "bin" / "python3"
            interpreter = python.resolve()

            module_dir = home / ".local" / "lib" / "custom_editable"
            package = module_dir / "custom_editable"
            package.mkdir(parents=True)
            module = package / "__init__.py"
            module.write_text("def value(): return 'before-restore'\n")
            purelib = subprocess.check_output(
                [str(python), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                text=True,
            ).strip()
            pth = Path(purelib) / "custom_editable.pth"
            pth.write_text(str(module_dir) + "\n")

            bin_dir = home / "node_modules" / ".bin"
            bin_dir.mkdir(parents=True)
            command_link = bin_dir / "persistent-python"
            command = venv / "bin" / "demo"
            command.write_text(f"#!{python}\nimport custom_editable; print(custom_editable.value())\n")
            command.chmod(0o755)
            command_link.symlink_to("../../.venvs/persistent/bin/demo")
            bashrc = home / ".bashrc"
            bashrc.write_text('export PATH="$HOME/.venvs/persistent/bin:$PATH"\n')

            def ssh(_broker, _record, action, *, stdin=None, stdout=None):
                return subprocess.run(
                    [sys.executable, "-c", script, action, "test"],
                    cwd=home, stdin=stdin,
                    stdout=stdout or subprocess.PIPE,
                    stderr=subprocess.PIPE, check=True,
                )

            archive = Path(folder) / "environment.wsenc"
            args = (None, {}, archive, b"k" * 32, str(uuid.uuid4()))
            with patch("providers.colab.workspace_transfer._ssh", side_effect=ssh):
                capture(*args)
                # Remove the user environment, then restore it into the same stable home.
                for child in list(home.iterdir()):
                    if child.is_dir() and not child.is_symlink():
                        shutil.rmtree(child)
                    else:
                        child.unlink()
                restore(*args)

            self.assertEqual(python.resolve(), interpreter)
            self.assertTrue(python.is_symlink())
            self.assertEqual(os.readlink(command_link), "../../.venvs/persistent/bin/demo")
            self.assertTrue(command_link.is_symlink())
            self.assertEqual(bashrc.read_text(), 'export PATH="$HOME/.venvs/persistent/bin:$PATH"\n')
            self.assertTrue((home / ".venvs" / "persistent").is_dir())
            self.assertEqual(
                subprocess.check_output(
                    [str(command_link)],
                    text=True,
                ).strip(),
                "before-restore",
            )

            # Editing the restored source is visible through the persisted editable path.
            module.write_text("def value(): return 'edited-after-restore'\n")
            self.assertEqual(
                subprocess.check_output(
                    [str(python), "-c", "import custom_editable; print(custom_editable.value())"],
                    text=True,
                ).strip(),
                "edited-after-restore",
            )
            env = os.environ.copy()
            env["HOME"] = str(home)
            env["PATH"] = "/usr/bin:/bin"
            restored_path = subprocess.check_output(
                ["bash", "-c", 'source "$HOME/.bashrc"; command -v python3'],
                cwd=home, env=env, text=True,
            ).strip()
            self.assertEqual(restored_path, str(venv / "bin" / "python3"))


if __name__ == "__main__":
    unittest.main()
