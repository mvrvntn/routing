"""OpenAI network allowlist coverage (help.openai.com/en/articles/9247338)."""

import json
import unittest
from pathlib import Path

import yaml

from tools.openwrt.build_openwrt_lists import resolve_domain_file
from tools.shadowrocket.generate_shadowrocket import resolve_data_file_rules


ROOT = Path(__file__).resolve().parents[1]
# Official allowlist checked 2026-12-11. Keep wildcard coverage, not just roots.
SUFFIXES = """
auth.openai.com chatgpt.com ct.sendgrid.net intercom.io intercomcdn.com
oaistatic.com oaiusercontent.com openai.com oaistatsig.com
""".split()
HOSTS = """
android.chat.openai.com auth0.openai.com cdn.openaimerge.com
cdn.platform.openai.com cdn.workos.com challenges.cloudflare.com chat.openai.com
desktop.chat.openai.com forwarder.workos.com frontend-apps-multi-region.workos.com
humb.apple.com images.workoscdn.com ios.chat.openai.com js.intercomcdn.com
js.stripe.com o207216.ingest.sentry.io o33249.ingest.sentry.io
rum.browser-intake-datadoghq.com setup.auth.openai.com setup.workos.com
tcr9i.chat.openai.com workos.imgix.net ws.chatgpt.com files.oaiusercontent.com
register.appattest.apple.com
""".split()


def matches(host, rules):
    for rule in rules:
        kind, value = rule.split(",", 1)
        if kind == "DOMAIN" and host == value:
            return True
        if kind == "DOMAIN-SUFFIX" and (host == value or host.endswith("." + value)):
            return True
        if kind == "DOMAIN-KEYWORD" and value in host:
            return True
    return False


class TestOpenAIRouting(unittest.TestCase):
    def test_official_domains_are_in_shared_ai_category(self):
        rules = resolve_data_file_rules(ROOT / "data/ai")
        for host in HOSTS + SUFFIXES + ["probe." + suffix for suffix in SUFFIXES]:
            with self.subTest(host=host):
                self.assertTrue(matches(host, rules), f"{host} missing from ai")

    def test_official_domains_are_not_blocked(self):
        for category in ("category-ads", "win-spy", "torrent"):
            rules = resolve_data_file_rules(ROOT / "data" / category)
            for host in HOSTS + SUFFIXES + ["probe." + suffix for suffix in SUFFIXES]:
                with self.subTest(category=category, host=host):
                    self.assertFalse(matches(host, rules))

    def test_shared_category_does_not_proxy_entire_service_providers(self):
        rules = resolve_data_file_rules(ROOT / "data/ai")
        for host in ("apple.com", "api.push.apple.com", "smp-payment.apple.com",
                     "stripe.com", "workos.com", "sendgrid.net"):
            with self.subTest(host=host):
                self.assertFalse(matches(host, rules))

    def test_generated_ai_lists_match_shared_source(self):
        shadowrocket = (ROOT / "SHADOWROCKET/rules/ai.list").read_text(encoding="utf-8")
        actual = [line for line in shadowrocket.splitlines() if line and not line.startswith("#")]
        self.assertEqual(actual, list(dict.fromkeys(resolve_data_file_rules(ROOT / "data/ai"))))
        openwrt = (ROOT / "OPENWRT/domains/koridor_ai.lst").read_text(encoding="utf-8")
        actual_domains = [line for line in openwrt.splitlines() if line and not line.startswith("#")]
        self.assertEqual(actual_domains, sorted(resolve_domain_file(ROOT / "data/ai")))

    def test_standard_profiles_proxy_ai_before_apple_direct(self):
        for client in ("HAPP", "INCY"):
            profile = json.loads((ROOT / client / "DEFAULT.JSON").read_text(encoding="utf-8"))
            self.assertEqual(profile["RouteOrder"], "block-proxy-direct")
            self.assertIn("geosite:ai", profile["ProxySites"])
        for name in ("default.yaml", "template_remnawave.yaml", "template_3x-ui.yaml"):
            profile = yaml.safe_load((ROOT / "MIHOMO" / name).read_text(encoding="utf-8"))
            rules = profile["rules"]
            self.assertLess(rules.index("RULE-SET,ai,PROXY"), rules.index("RULE-SET,apple,DIRECT"))
        profile = json.loads(
            (ROOT / "ADDON_AUTOROUTING/Remnawave/singbox_subscription_template.json")
            .read_text(encoding="utf-8")
        )
        rules = profile["route"]["rules"]
        ai = next(i for i, rule in enumerate(rules) if "ai" in rule.get("rule_set", []))
        apple = next(i for i, rule in enumerate(rules) if "apple" in rule.get("rule_set", []))
        self.assertNotEqual(rules[ai]["outbound"], "direct")
        self.assertLess(ai, apple)
        rules = (ROOT / "SHADOWROCKET/DEFAULT.CONF").read_text(encoding="utf-8")
        self.assertIn("rules/ai.list,PROXY", rules)
        self.assertIn("rules/apple.list,DIRECT", rules)
        self.assertLess(rules.index("rules/ai.list,PROXY"), rules.index("rules/apple.list,DIRECT"))


if __name__ == "__main__":
    unittest.main()
