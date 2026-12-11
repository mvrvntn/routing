import ipaddress
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts.update_telegram import merge_cidrs
from tools.openwrt.build_openwrt_lists import build_ips


ROOT = Path(__file__).resolve().parents[1]


class TestTelegramUpdate(unittest.TestCase):
    def test_merge_preserves_custom_ranges_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "telegram.txt"
            downloaded = Path(tmp) / "feed.txt"
            original = "# Custom ranges\n95.161.64.0/20\n91.108.4.0/22\n"
            source.write_text(original, encoding="utf-8", newline="\n")
            downloaded.write_text(
                "# Official ranges\n91.108.4.0/22\n91.108.56.0/22\n"
                "2001:67c:4e8::/48\n91.108.56.0/22\n",
                encoding="utf-8",
            )
            self.assertEqual(merge_cidrs(source, downloaded), 2)
            expected = (original + "91.108.56.0/22\n2001:67c:4e8::/48\n").encode()
            self.assertEqual(source.read_bytes(), expected)
            with patch.object(Path, "replace") as replace:
                self.assertEqual(merge_cidrs(source, downloaded), 0)
                replace.assert_not_called()
            self.assertEqual(source.read_bytes(), expected)

    def test_invalid_or_missing_download_keeps_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "telegram.txt"
            downloaded = Path(tmp) / "feed.txt"
            original = b"# Last good source\r\n91.108.4.0/22\r\n"
            source.write_bytes(original)
            for content in (
                b"", b"# no ranges\n", b"<html>error</html>",
                b"91.108.56.0/22\ninvalid", b"91.108.56.1/22",
                b"0.0.0.0/0", b"::/0", b"10.0.0.0/8", b"fc00::/7",
                b"91.108.56.0", b"\xff",
            ):
                with self.subTest(content=content):
                    downloaded.write_bytes(content)
                    with self.assertRaises((ValueError, UnicodeError)):
                        merge_cidrs(source, downloaded)
                    self.assertEqual(source.read_bytes(), original)
            downloaded.unlink()
            with self.assertRaises(FileNotFoundError):
                merge_cidrs(source, downloaded)
            self.assertEqual(source.read_bytes(), original)

    def test_failed_replace_keeps_source_and_cleans_temporary(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "telegram.txt"
            downloaded = Path(tmp) / "feed.txt"
            source.write_bytes(b"91.108.4.0/22\n")
            downloaded.write_bytes(b"91.108.56.0/22\n")
            with patch.object(Path, "replace", side_effect=OSError("disk failure")):
                with self.assertRaises(OSError):
                    merge_cidrs(source, downloaded)
            self.assertEqual(source.read_bytes(), b"91.108.4.0/22\n")
            self.assertEqual(set(Path(tmp).iterdir()), {source, downloaded})

    def test_workflow_updates_openwrt_source(self):
        workflow = yaml.safe_load(
            (ROOT / ".github/workflows/update-configs.yml").read_text(encoding="utf-8")
        )
        download = next(
            step for step in workflow["jobs"]["build"]["steps"]
            if step.get("name") == "Download IP lists and Geobases"
        )["run"]
        command = next(
            line.strip() for line in download.splitlines()
            if line.strip().startswith("python3 ")
        ).split(" || ", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ("geoip", "geoip_src", "scripts"):
                (root / directory).mkdir()
            original = "# Keep custom ranges\n91.108.4.0/22\n95.161.64.0/20\n"
            source = root / "geoip/telegram.txt"
            source.write_text(original, encoding="utf-8")
            (root / "geoip_src/telegram.txt").write_text(original, encoding="utf-8")
            feed = root / "feed.txt"
            feed.write_text("91.108.56.0/22\n2001:67c:4e8::/48\n", encoding="utf-8")
            script = ROOT / "scripts/update_telegram.py"
            if script.exists():
                shutil.copy2(script, root / "scripts/update_telegram.py")
            args = shlex.split(command)
            args = [arg.replace("/tmp/telegram_cidr.txt", feed.as_posix()) for arg in args]
            result = subprocess.run(
                [sys.executable, *args[1:]], cwd=root / "geoip_src",
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("91.108.56.0/22", source.read_text(encoding="utf-8"))
            self.assertIn("95.161.64.0/20", source.read_text(encoding="utf-8"))
            build_ips(root / "geoip", root / "out")
            networks = [
                ipaddress.ip_network(line)
                for line in (root / "out/koridor_telegram.lst").read_text(
                    encoding="utf-8"
                ).splitlines() if line and not line.startswith("#")
            ]
            for cidr in ("91.108.56.0/22", "2001:67c:4e8::/48", "95.161.64.0/20"):
                expected = ipaddress.ip_network(cidr)
                self.assertTrue(any(
                    expected.version == net.version and expected.subnet_of(net)
                    for net in networks
                ), cidr)

    def test_workflow_persists_source_and_rebuilds_changed_binary(self):
        workflow = yaml.safe_load(
            (ROOT / ".github/workflows/update-configs.yml").read_text(encoding="utf-8")
        )
        steps = {step["name"]: step for step in workflow["jobs"]["build"]["steps"]}
        self.assertIn(
            "cp -f ../geoip/telegram.txt telegram.txt",
            steps["Download IP lists and Geobases"]["run"],
        )
        commit = steps["Commit and push changes to main"]["run"]
        add = next(line for line in commit.splitlines() if line.startswith("git add "))
        self.assertIn("geoip/telegram.txt", shlex.split(add))
        self.assertIn(
            "git -C .. diff --quiet -- geoip/telegram.txt",
            steps["Build geoip.dat"]["run"],
        )


if __name__ == "__main__":
    unittest.main()
