"""First matching name/process rule for TCP 443, without an IP override."""

import json
import re
import unittest
from functools import cache
from pathlib import Path

import yaml

from tests.test_openai_routing import matches
from tools.shadowrocket.generate_shadowrocket import resolve_data_file_rules

ROOT = Path(__file__).resolve().parents[1]
# uklans/cache-domains: origin.txt and epicgames.txt
EA = "cdn-patch.swtor.com lvlt.cdn.ea.com origin-a.akamaihd.net".split()
EPIC = """
cdn.unrealengine.com cdn1.epicgames.com cdn1.unrealengine.com cdn2.epicgames.com
cdn2.unrealengine.com cdn3.unrealengine.com cloudflare.epicgamescdn.com
download.epicgames.com download2.epicgames.com download3.epicgames.com
download4.epicgames.com egdownload.fastly-edge.com egs-cloudfront-chunks.epicgamescdn.com
epicgames-download1.akamaized.net fastly-download.epicgames.com
""".split()
OTHER = """other.akamaized.net other.fastly-edge.com other.akamaihd.net
other.epicgames-download1.akamaized.net other.egdownload.fastly-edge.com""".split()
ACCOUNTS = ["accounts.ea.com", "myaccount.ea.com"]
GAMES = ["store.epicgames.com", "easports.com", "steampowered.com", "riotgames.com",
         "escapefromtarkov.com", "faceit.com"]
STEAM = "cdn.steamcontent.com"
GAME_PROCESSES = yaml.safe_load((ROOT / "MIHOMO/games.yaml").read_bytes())["payload"]


@cache
def in_category(name, host):
    return matches(host, resolve_data_file_rules(ROOT / "data" / name))


def first_site(profile, host):
    for action in profile["RouteOrder"].split("-"):
        for site in profile[action.title() + "Sites"]:
            kind, value = site.split(":", 1)
            if kind == "geosite":
                if in_category(value, host):
                    return action
            elif matches(host, [("DOMAIN," if kind == "full" else "DOMAIN-SUFFIX,") + value]):
                return action


def first_mihomo(config, host, process):
    for rule in config["rules"]:
        kind, value, *target = rule.split(",")
        if kind == "MATCH":
            return value
        if kind == "RULE-SET":
            provider = config["rule-providers"][value]
            if provider["behavior"] == "domain":
                if in_category(Path(provider["url"]).stem, host):
                    return target[0]
            elif value == "games" and f"PROCESS-NAME,{process}" in GAME_PROCESSES:
                return target[0]
        elif kind == "PROCESS-NAME-REGEX" and re.search(value, process):
            return target[0]
        elif kind.startswith("DOMAIN") and matches(host, [f"{kind},{value}"]):
            return target[0]


class TestGameDownloads(unittest.TestCase):
    def test_standalone_defaults(self):
        for client in ("HAPP", "INCY"):
            profile = json.loads((ROOT / client / "DEFAULT.JSON").read_bytes())
            self.assertEqual(profile["GlobalProxy"], "true")
            for host in EA + EPIC + ACCOUNTS + GAMES + [STEAM] + OTHER:
                with self.subTest(client=client, host=host):
                    self.assertEqual(first_site(profile, host), None if host in OTHER else "direct")

    def test_downloads_bypass_only_the_game_selector(self):
        for name in ("default", "template_remnawave", "template_3x-ui"):
            config = yaml.safe_load((ROOT / f"MIHOMO/{name}.yaml").read_bytes())
            groups = {g["name"]: g["proxies"] for g in config["proxy-groups"] if "proxies" in g}
            direct, vpn = groups["🎮 Игры"][:2]
            self.assertEqual(groups[direct], ["DIRECT"])
            for selection in (direct, vpn):
                def route(host, process=""):
                    action = first_mihomo(config, host, process)
                    return selection if action == "🎮 Игры" else action

                with self.subTest(name=name, selection=selection):
                    for hosts, launcher in ((EA, "EADesktop.exe"), (EPIC, "EpicGamesLauncher.exe"),
                                            ([STEAM], "cs2.exe")):
                        for host in hosts:
                            with self.subTest(host=host):
                                self.assertEqual(route(host, launcher), "DIRECT")
                                self.assertEqual(route(host), "DIRECT")
                    for host in ACCOUNTS:
                        self.assertEqual(route(host), "DIRECT")
                        self.assertEqual(route(host, "EADesktop.exe"), selection)
                    for host in GAMES:
                        self.assertEqual(route(host), selection, host)
                    for host in OTHER:
                        self.assertEqual(route(host), "PROXY")
                        self.assertEqual(route(host, "cs2.exe"), selection)

    def test_download_dns(self):
        for name in ("default", "template_remnawave"):
            dns = yaml.safe_load((ROOT / f"MIHOMO/{name}.yaml").read_bytes())["dns"]
            policy = dns["nameserver-policy"]
            self.assertEqual(policy["rule-set:private-domains,category-ru,whitelist"],
                             dns["direct-nameserver"])
            for host in EA + EPIC:
                if not in_category("category-ru", host):
                    self.assertEqual(policy.get(host), dns["direct-nameserver"], (name, host))
            for domain in ("akamaized.net", "fastly-edge.com", "akamaihd.net"):
                self.assertNotIn("+." + domain, policy)
