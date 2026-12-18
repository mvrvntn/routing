"""Static name checks for standalone DEFAULT profiles, not runtime IP routing."""

import json
import re
import unittest
from functools import cache
from pathlib import Path

from scripts.update_geoblock import EXPLICIT_PROXY_OVERRIDES

ROOT = Path(__file__).resolve().parents[1]


@cache
def expanded(site):
    if not site.startswith("geosite:"):
        return [site]
    result = []
    source = ROOT / "data" / site.split(":", 1)[1]
    for line in source.read_text(encoding="utf-8").splitlines():
        entry = line.partition("#")[0].strip()
        if entry.startswith("include:"):
            result.extend(expanded("geosite:" + entry[8:]))
        elif entry:
            result.append(entry.split()[0])
    return result


def matches(site, host):
    for entry in expanded(site):
        kind, sep, value = entry.partition(":")
        if not sep or kind == "domain":
            suffix = value if sep else entry
            if host == suffix or host.endswith("." + suffix):
                return True
        elif kind == "full" and host == value:
            return True
        elif kind == "keyword" and value in host:
            return True
        elif kind == "regexp" and re.search(value, host):
            return True
    return False


def first_site(profile, host):
    for action in profile["RouteOrder"].split("-"):
        for site in profile[action.title() + "Sites"]:
            if matches(site, host):
                return action
    return None


class TestDefaultRoutes(unittest.TestCase):
    def test_protected_suffixes_in_proxy_sources(self):
        profile = json.loads((ROOT / "HAPP/DEFAULT.JSON").read_bytes())
        for site in profile["ProxySites"]:
            for entry in expanded(site):
                host = entry.split(":", 1)[-1]
                if host.split(".")[-1] in {"ru", "su", "xn--p1ai", "рф"}:
                    with self.subTest(site=site, host=host):
                        self.assertEqual(site, "geosite:category-geoblock-ru")
                        self.assertIn(host, EXPLICIT_PROXY_OVERRIDES)

    def test_first_site_matches(self):
        direct = """youtube.ru www.youtube.ru tlgrm.ru voice.vivox.com api.ipify.org
                    ipinfo.io checkip.amazonaws.com 2ip.ru api.push.apple.com
                    fcm-xmpp.googleapis.com ea.com cdn.steamcontent.com
                    smotreshka.sequoia-api.lfstrm.tv auth.avs.io www.wildberries.uz
                    tbank.global sentry.i.kefir.games volna.top srv.volna.top hls.volna.top""".split()
        proxy = """copilot.microsoft.com accounts.google.com humb.apple.com
                   auth.openai.com ws.chatgpt.com api.anthropic.com claude.ai
                   platform.claude.com bridge.claudeusercontent.com gemini.google.com
                   generativelanguage.googleapis.com youtube.com telegram.org""".split()
        for client in ("HAPP", "INCY"):
            profile = json.loads((ROOT / client / "DEFAULT.JSON").read_bytes())
            self.assertEqual(profile["GlobalProxy"], "true")
            self.assertEqual(first_site(profile, "unknown.example"), "direct")  # private TLD
            self.assertIsNone(first_site(profile, "unknown.example.com"))
            for expected, hosts in (("direct", direct), ("proxy", proxy)):
                for host in hosts:
                    with self.subTest(client=client, host=host):
                        self.assertEqual(first_site(profile, host), expected)

    def test_gemini_children_in_both_categories(self):
        for tag in ("ai", "google-deepmind"):
            for host in ("android.apis.google.com", "alkalimakersuite-pa.clients6.google.com"):
                self.assertTrue(matches("geosite:" + tag, host), (tag, host))

    def test_vivox_before_geoblock(self):
        rules = (ROOT / "SHADOWROCKET/DEFAULT.CONF").read_text(encoding="utf-8")
        self.assertIn("DOMAIN-SUFFIX,vivox.com,DIRECT", rules.splitlines())
        self.assertLess(rules.index("DOMAIN-SUFFIX,vivox.com,DIRECT"),
                        rules.index("rules/category-geoblock-ru.list,PROXY"))
        template = ROOT / "ADDON_AUTOROUTING/Remnawave/singbox_subscription_template.json"
        rules = json.loads(template.read_bytes())["route"]["rules"]
        for rule in rules:
            if "category-geoblock-ru" in rule.get("rule_set", []):
                break
            if "vivox.com" in rule.get("domain_suffix", []):
                self.assertEqual(rule["outbound"], "direct")
                return
        self.fail("No direct Vivox rule before geoblock in sing-box")
