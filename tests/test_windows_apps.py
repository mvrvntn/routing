import re
import unittest
from pathlib import Path, PureWindowsPath

import yaml


ROOT = Path(__file__).resolve().parents[1]
MIHOMO = ROOT / "MIHOMO"


class TestWindowsApps(unittest.TestCase):
    def test_direct_after_domain_rules(self):
        for name in ("default.yaml", "template_remnawave.yaml", "template_3x-ui.yaml"):
            with self.subTest(profile=name):
                config = yaml.safe_load((MIHOMO / name).read_text(encoding="utf-8"))
                providers = config["rule-providers"]
                expected = providers["ru-apps"].copy()
                for key in ("url", "path"):
                    expected[key] = expected[key].replace("ru-apps.yaml", "ru-apps-windows.yaml")
                self.assertEqual(providers.get("ru-apps-windows"), expected)
                rules = config["rules"]
                index = rules.index("RULE-SET,ru-apps-windows,DIRECT")
                self.assertLess(rules.index("RULE-SET,ru-apps,DIRECT"), index)
                self.assertLess(index, rules.index("RULE-SET,direct-ips,DIRECT"))

    def test_only_named_clients_and_specific_paths(self):
        provider = MIHOMO / "ru-apps-windows.yaml"
        self.assertTrue(provider.is_file())
        payload = yaml.safe_load(provider.read_text(encoding="utf-8"))["payload"]
        self.assertEqual(len(payload), len(set(rule.casefold() for rule in payload)))

        def matches(path):
            for rule in payload:
                kind, pattern = rule.split(",", 1)
                if kind == "PROCESS-NAME":
                    if PureWindowsPath(path).name.casefold() == pattern.casefold():
                        return True
                else:
                    self.assertEqual(kind, "PROCESS-PATH-REGEX")
                    if re.search(pattern, path, re.IGNORECASE):
                        return True
            return False

        for client in (
            r"C:\Users\Test\AppData\Roaming\MAX\max.exe",
            r"C:\Users\Test\AppData\Roaming\MAX\max-service\max-service.exe",
            "VK Мессенджер.exe", r"C:\Program Files\VK\vk.exe",
            "YandexDisk2.exe", "YandexDisk.exe", "Яндекс Музыка.exe", "YandexTelemost.exe",
            r"C:\Users\Test\AppData\Local\GameCenter\GameCenter.exe",
            r"D:\VK Play\GameCenter.exe",
            r"C:\ProgramData\Lesta\GameCenter\lgc.exe",
            "Kontur.Plugin.Host.exe", "sbis3plugin.exe", "1cestart.exe", "1cv8.exe", "1cv8c.exe",
        ):
            self.assertTrue(matches(client), client)
        for other in (
            "browser.exe", "msedgewebview2.exe", "updater.exe", "svchost.exe", "service.exe",
            r"D:\Other\max.exe", r"D:\Other\GameCenter.exe", r"D:\Other\lgc.exe",
            r"D:\Other\vk.exe", r"C:\ProgramData\Lesta\GameCenter\lgc.exe.bak",
        ):
            self.assertFalse(matches(other), other)
