import base64
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts.audit_ru_apps import candidates, catalog, chami_catalog
from scripts.sync_ru_apps import parse_policy, sync


ROOT = Path(__file__).resolve().parents[1]


class TestAndroidPolicy(unittest.TestCase):
    def test_process_only_and_exclusions(self):
        source = yaml.safe_load((ROOT / "MIHOMO/ru-apps.yaml").read_text(encoding="utf-8"))
        processes = {rule.removeprefix("PROCESS-NAME,") for rule in source["payload"]}
        incy = (ROOT / "INCY/ru-apps.txt").read_text(encoding="utf-8").splitlines()
        template = yaml.safe_load((ROOT / "MIHOMO/template_remnawave.yaml").read_text(encoding="utf-8"))
        self.assertEqual(incy, template["tun"]["exclude-package"])
        self.assertTrue(set(incy) < processes)
        self.assertTrue({
            "com.yandex.browser.corp", "com.yandex.searchapp", "ru.yandex.searchplugin",
            "com.sdkit.search.app", "ru.mail.search.electroscope",
        } <= processes - set(incy))
        self.assertFalse(processes & {
            "com.yandex.browser", "com.yandex.browser.lite", "ru.max.messenger",
            "io.github.dovecoteescapee.byedpi", "ru.yoo.sdk.kassa.payments.example.release",
        })

    def test_reviewed_packages(self):
        apps = (ROOT / "INCY/ru-apps.txt").read_text(encoding="utf-8").splitlines()
        for package in (
            "ru.oneme.app", "ru.pyaterochka.app.browser", "com.yandex.browser.tv",
            "com.bank.domrf.v2", "com.idamobile.android.LockoBank", "ru.wildberries.bank",
            "ru.gosuslugi.goscan", "ru.sitesoft.fssp", "ru.gorparkovki.federal",
            "ru.ingos.ingomobile", "ru.gpbmobile.lk", "com.licard.b2b",
        ):
            with self.subTest(package=package):
                self.assertTrue(package in apps, package)

    def test_bad_boundary_or_package_rejected(self):
        source = "payload:\n  - PROCESS-NAME,ru.bank\n"
        marker = "  # PROCESS-ONLY\n"
        for extra in ("", marker * 2, marker + "  - PROCESS-NAME,ru.bank\n",
                      marker + "  - PROCESS-NAME,ru.*\n", marker + "  - MATCH,DIRECT\n"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                parse_policy(source + extra)

    def test_bad_template_does_not_replace_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "MIHOMO").mkdir()
            (root / "INCY").mkdir()
            (root / "MIHOMO/ru-apps.yaml").write_text(
                "payload:\n  - PROCESS-NAME,ru.bank\n  # PROCESS-ONLY\n  - PROCESS-NAME,ru.search\n"
            )
            template = root / "MIHOMO/template_remnawave.yaml"
            template.write_bytes(b"tun: {}")
            output = root / "INCY/ru-apps.txt"
            output.write_bytes(b"ru.prev\n")
            with self.assertRaises(ValueError):
                sync(root)
            self.assertEqual(template.read_bytes(), b"tun: {}")
            self.assertEqual(output.read_bytes(), b"ru.prev\n")


class TestCatalogAudit(unittest.TestCase):
    def test_two_sources_minimum_without_known_or_unsafe_packages(self):
        apps = {"ru.bank", "ru.school", "com.yandex.browser", "ru.Existing", "com.google.android.gms",
                "ru.max.messenger", "org.vpn.app", "ru.pay.example", "org.torproject.android"}
        self.assertEqual(candidates(["ru.existing"], {
            "a": apps | {"ru.single"}, "b": apps, "c": {"ru.school"},
        }), [("ru.school", ["a", "b", "c"]), ("ru.bank", ["a", "b"])])

    def test_invalid_catalog_rejected(self):
        packages = [f"ru.app{i}" for i in range(100)]
        for items in ([], packages[:-1], packages + ["ru.app1"], packages + ["ru.*"],
                      packages + ["ru.pkg\n# Bad"], packages + [None]):
            with self.assertRaises(ValueError):
                catalog(items)

    @patch("scripts.audit_ru_apps.fetch")
    @patch("scripts.audit_ru_apps.subprocess.run")
    def test_chami_checks_signature_before_fetching_and_checks_digest(self, verify, fetch):
        data = b"".join(f"ru.app{i}\t{'a' * 64}\n".encode() for i in range(100))
        meta = {"format": "chami-routing-v1", "version": 2026121303, "packages": 100,
                "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        manifest = json.dumps({"payload": base64.b64encode(json.dumps(meta).encode()).decode(),
                               "signature": "AA=="})
        fetch.side_effect = [manifest, manifest, data.replace(b"ru.app0", b"ru.appX"), manifest, data]
        verify.side_effect = subprocess.CalledProcessError(1, "openssl")
        with self.assertRaises(subprocess.CalledProcessError):
            chami_catalog()
        fetch.assert_called_once()
        verify.side_effect = None
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            chami_catalog()
        self.assertEqual(len(chami_catalog()), 100)
