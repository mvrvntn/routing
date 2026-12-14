import unittest
import os
import sys

# Add project root to sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from tools.streisand.generate_streisand_link import convert_to_v2, generate_link
from tools.v2rayNG.generate_v2rayng_routing_qr import convert_to_v2rayng_rules
from tools.v2rayNG.generate_geoasset_qr import get_urls
from tools.singbox.generate_singbox_rules import build_rules
from tools.openwrt.build_openwrt_lists import (
    clean_domain,
    is_valid_domain,
    resolve_domain_file,
    clean_ip_file,
    build_domains,
    build_ips,
)

mock_config = {
    "Name": "TestVPN",
    "BlockSites": ["geosite:win-spy", "domain:tracker.com"],
    "BlockIp": [],
    "ProxySites": ["geosite:youtube", "keyword:proxy", "geosite:discord"],
    "ProxyIp": ["geoip:telegram"],
    "DirectSites": ["geosite:category-ru"],
    "DirectIp": ["geoip:direct"],
    "Geoipurl": "https://custom.cdn/geoip.dat",
    "Geositeurl": "https://custom.cdn/geosite.dat"
}


class TestToolsSuite(unittest.TestCase):

    def test_streisand_conversion(self):
        v2 = convert_to_v2(mock_config)
        self.assertEqual(v2["name"], "TestVPN")
        self.assertEqual(v2["domainStrategy"], "IPIfNonMatch")
        self.assertEqual(v2["domainMatcher"], "hybrid")
        self.assertTrue("uuid" in v2)
        self.assertEqual(len(v2["rules"]), 3)

        block_rule = next(r for r in v2["rules"] if r["outboundTag"] == "block")
        self.assertIn("geosite:win-spy", block_rule["domain"])

        proxy_rule = next(r for r in v2["rules"] if r["outboundTag"] == "proxy")
        self.assertIn("geosite:youtube", proxy_rule["domain"])
        self.assertIn("geoip:telegram", proxy_rule["ip"])

        link = generate_link(v2)
        self.assertTrue(link.startswith("streisand://"))

    def test_v2rayng_conversion(self):
        rules = convert_to_v2rayng_rules(mock_config)
        self.assertEqual(len(rules), 3)

        block_rule = rules[0]
        self.assertEqual(block_rule["outboundTag"], "block")
        self.assertTrue(block_rule["enabled"])
        self.assertIn("geosite:win-spy", block_rule["domain"])

        proxy_rule = rules[1]
        self.assertEqual(proxy_rule["outboundTag"], "proxy")
        self.assertIn("geosite:discord", proxy_rule["domain"])
        self.assertIn("geoip:telegram", proxy_rule["ip"])

    def test_singbox_conversion(self):
        rules = build_rules(mock_config)
        self.assertEqual(len(rules), 4)

        self.assertEqual(rules[0]["action"], "hijack-dns")
        self.assertEqual(rules[0]["protocol"], "dns")

        block_rule = next(r for r in rules if r.get("action") == "reject")
        self.assertIn("domain_suffix", block_rule)
        self.assertIn("tracker.com", block_rule["domain_suffix"])

        proxy_rule = next(r for r in rules if r.get("outbound") == "proxy")
        self.assertEqual(proxy_rule["action"], "route")
        self.assertIn("domain_keyword", proxy_rule)
        self.assertIn("proxy", proxy_rule["domain_keyword"])

    def test_geoasset_urls(self):
        cdn_urls = get_urls("cdn")
        self.assertIn("mvrvntn/routing", cdn_urls["geosite.dat"])
        self.assertIn("mvrvntn/routing", cdn_urls["geoip.dat"])

        rel_urls = get_urls("releases")
        self.assertIn("github.com/mvrvntn/routing", rel_urls["geosite.dat"])
        self.assertIn("releases/latest/download", rel_urls["geoip.dat"])

    def test_singbox_ip_entries_use_ip_rule_sets(self):
        config = {
            "ProxySites": ["geosite:telegram"],
            "ProxyIp": ["geoip:telegram", "geoip:discord"],
        }
        rules = build_rules(config)
        proxy = next(r for r in rules if r.get("outbound") == "proxy")
        self.assertIn(
            "https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/sing-box/telegram-ip.srs",
            proxy["rule_set"],
        )
        self.assertIn(
            "https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/sing-box/discord-ip.srs",
            proxy["rule_set"],
        )
        self.assertEqual(len(proxy["rule_set"]), len(set(proxy["rule_set"])))

    def test_singbox_epicgames_srs(self):
        config = {
            "DirectSites": ["geosite:epicgames"],
        }
        rules = build_rules(config)
        direct = next(r for r in rules if r.get("outbound") == "direct")
        self.assertIn(
            "https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/sing-box/epicgames.srs",
            direct["rule_set"],
        )
        self.assertNotIn("epic-games.srs", direct["rule_set"][0])

    def test_configs_tag_integrity(self):
        import glob
        import json
        data_files = {os.path.basename(p) for p in glob.glob(os.path.join(BASE_DIR, "data", "*"))}
        with open(os.path.join(BASE_DIR, "geoip", "config.json"), "r", encoding="utf-8") as f:
            cfg = json.load(f)
        geoip_tags = set()
        for item in cfg.get("input", []):
            args = item.get("args", {})
            if "name" in args:
                geoip_tags.add(args["name"].lower())
            if "wantedList" in args:
                for k in args["wantedList"]:
                    geoip_tags.add(k.lower())

        json_paths = glob.glob(os.path.join(BASE_DIR, "HAPP", "*.JSON")) + \
                     glob.glob(os.path.join(BASE_DIR, "INCY", "*.JSON")) + \
                     glob.glob(os.path.join(BASE_DIR, "RELOCANT", "*.JSON"))

        for jp in json_paths:
            with open(jp, "r", encoding="utf-8") as jf:
                data = json.load(jf)
            for k in ("DirectSites", "ProxySites", "BlockSites"):
                for entry in data.get(k, []):
                    if entry.startswith("geosite:"):
                        tag = entry.split(":", 1)[1]
                        self.assertIn(tag, data_files, f"Unknown geosite tag '{tag}' in {jp}")
            for k in ("DirectIp", "ProxyIp", "BlockIp"):
                for entry in data.get(k, []):
                    if entry.startswith("geoip:"):
                        tag = entry.split(":", 1)[1].lower()
                        self.assertIn(tag, geoip_tags, f"Unknown geoip tag '{tag}' in {jp}")

    def test_data_no_duplicates(self):
        import glob
        for p in glob.glob(os.path.join(BASE_DIR, "data", "*")):
            with open(p, "r", encoding="utf-8") as f:
                lines = [l.strip().lower() for l in f if l.strip() and not l.strip().startswith("#")]
            self.assertTrue(lines, f"Empty GeoSite source: {p}")
            seen = set()
            for l in lines:
                self.assertNotIn(l, seen, f"Duplicate entry '{l}' found in {os.path.basename(p)}")
                seen.add(l)

    def test_deeplink_and_autorouting_integrity(self):
        import glob
        import base64
        import json
        deeplink_files = glob.glob(os.path.join(BASE_DIR, "*", "*.DEEPLINK"))
        for dlf in deeplink_files:
            with open(dlf, "r", encoding="utf-8") as f:
                content = f.read().strip()
            self.assertTrue(content.startswith("happ://") or content.startswith("incy://"))
            prefix = "routing/onadd/"
            idx = content.find(prefix)
            self.assertNotEqual(idx, -1, f"Missing {prefix} in {dlf}")
            b64 = content[idx + len(prefix):]
            pad = len(b64) % 4
            if pad:
                b64 += "=" * (4 - pad)
            decoded_obj = json.loads(base64.b64decode(b64).decode("utf-8"))
            
            # Find matching JSON file
            dirname, fname = os.path.split(dlf)
            base_name = os.path.splitext(fname)[0]
            json_path = os.path.join(dirname, f"{base_name}.JSON")
            self.assertTrue(os.path.exists(json_path), f"Missing JSON pair for {dlf}")
            with open(json_path, "r", encoding="utf-8") as jf:
                source_obj = json.load(jf)
            self.assertEqual(decoded_obj, source_obj, f"Mismatch between {dlf} and {json_path}")

        autorouting_files = glob.glob(os.path.join(BASE_DIR, "*", "*.AUTOROUTING"))
        for arf in autorouting_files:
            with open(arf, "r", encoding="utf-8") as f:
                content = f.read().strip()
            self.assertTrue(content.startswith("incy://autorouting/onadd/https://cdn.jsdelivr.net/"))

    def test_remnawave_templates_integrity(self):
        import json
        sb_path = os.path.join(BASE_DIR, "ADDON_AUTOROUTING", "Remnawave", "singbox_subscription_template.json")
        with open(sb_path, "r", encoding="utf-8") as f:
            sb = json.load(f)
        self.assertIn("route", sb)
        self.assertIn("rules", sb["route"])
        self.assertIn("rule_set", sb["route"])
        rule_set_tags = {r["tag"] for r in sb["route"]["rule_set"]}
        self.assertIn("discord", rule_set_tags)
        self.assertIn("discord-ip", rule_set_tags)
        self.assertIn("ai", rule_set_tags)

        xray_path = os.path.join(BASE_DIR, "ADDON_AUTOROUTING", "Remnawave", "xray_location_template.json")
        if os.path.exists(xray_path):
            with open(xray_path, "r", encoding="utf-8") as f:
                xray = json.load(f)
            self.assertIn("routing", xray)
            self.assertIn("rules", xray["routing"])
            proxy_rules = [r for r in xray["routing"]["rules"] if r.get("outboundTag") == "proxy"]
            proxy_domains = set()
            proxy_ips = set()
            for r in proxy_rules:
                if "domain" in r:
                    proxy_domains.update(r["domain"])
                if "ip" in r:
                    proxy_ips.update(r["ip"])
            self.assertIn("geosite:discord", proxy_domains)
            self.assertIn("geosite:ai", proxy_domains)
            self.assertIn("geoip:discord", proxy_ips)
            self.assertIn("geoip:telegram", proxy_ips)

    def test_mihomo_yaml_syntax_and_providers(self):
        import glob
        try:
            import yaml
        except ImportError:
            return
        yaml_files = glob.glob(os.path.join(BASE_DIR, "MIHOMO", "*.yaml")) + \
                     glob.glob(os.path.join(BASE_DIR, "RELOCANT", "*.yaml"))
        for yf in yaml_files:
            with open(yf, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            self.assertIsInstance(data, dict, f"Root not dict in {yf}")
            if "rule-providers" in data:
                for name, provider in data["rule-providers"].items():
                    url = provider.get("url", "")
                    self.assertTrue(url.startswith("https://cdn.jsdelivr.net/"), f"Invalid provider URL in {yf}: {url}")

    def test_dns_configurations_and_eof_prevention(self):
        import glob
        import json
        for folder in ("HAPP", "INCY", "RELOCANT"):
            for p in glob.glob(os.path.join(BASE_DIR, folder, "*.JSON")):
                with open(p, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                self.assertNotIn("common.dot.dns.yandex.net", str(cfg), f"Dead DoT endpoint in {p}")
                if "77.88.8.8" in cfg.get("DomesticDns", ""):
                    self.assertEqual(
                        cfg.get("DomesticDNSType"),
                        "DoU",
                        f"{p} has 77.88.8.8 with DomesticDNSType='{cfg.get('DomesticDNSType')}' (must be 'DoU' to prevent iOS EOF)",
                    )
                    self.assertEqual(
                        cfg.get("DomesticDNSDomain", ""),
                        "",
                        f"{p} should have empty DomesticDNSDomain for DoU",
                    )
                if cfg.get("RemoteDns") == "8.8.8.8" and cfg.get("RemoteDNSType") == "DoH":
                    self.assertEqual(
                        cfg.get("RemoteDNSDomain"),
                        "https://8.8.8.8/dns-query",
                        f"{p} must use IP-based DoH URL to avoid bootstrap deadlock",
                    )

    def test_connectivity_check_domains_and_whitelist_route_order(self):
        import json
        expected_latency_domains = [
            "domain:cp.cloudflare.com",
            "domain:connectivitycheck.gstatic.com",
            "domain:connectivitycheck.android.com",
            "domain:clients3.google.com",
            "domain:msftconnecttest.com",
            "domain:detectportal.firefox.com",
        ]
        for folder in ("HAPP", "INCY"):
            def_path = os.path.join(BASE_DIR, folder, "DEFAULT.JSON")
            with open(def_path, "r", encoding="utf-8") as f:
                def_cfg = json.load(f)
            self.assertEqual(def_cfg.get("RouteOrder"), "block-proxy-direct")
            for dom in expected_latency_domains:
                self.assertIn(dom, def_cfg.get("ProxySites", []), f"Missing {dom} in {def_path} ProxySites")

            wl_path = os.path.join(BASE_DIR, folder, "WHITELIST.JSON")
            with open(wl_path, "r", encoding="utf-8") as f:
                wl_cfg = json.load(f)
            self.assertEqual(
                wl_cfg.get("RouteOrder"),
                "block-direct-proxy",
                f"{wl_path} must have RouteOrder block-direct-proxy so non-whitelist traffic proxies",
            )

        for client in ("HAPP", "INCY"):
            rel_path = os.path.join(BASE_DIR, "RELOCANT", f"{client}.JSON")
            with open(rel_path, "r", encoding="utf-8") as f:
                rel_cfg = json.load(f)
            self.assertEqual(rel_cfg.get("RouteOrder"), "block-proxy-direct")
            for dom in expected_latency_domains:
                self.assertIn(dom, rel_cfg.get("ProxySites", []), f"Missing {dom} in {rel_path} ProxySites")

    def test_data_includes_integrity(self):
        import glob
        data_files = {os.path.basename(p) for p in glob.glob(os.path.join(BASE_DIR, "data", "*"))}
        for p in glob.glob(os.path.join(BASE_DIR, "data", "*")):
            with open(p, "r", encoding="utf-8") as f:
                for line_no, line in enumerate(f, 1):
                    line = line.strip()
                    if line.startswith("include:"):
                        target = line.split(":", 1)[1].strip()
                        self.assertIn(
                            target,
                            data_files,
                            f"Missing include target '{target}' at {p}:{line_no}",
                        )

    def test_geoip_cidrs_validity(self):
        import glob
        import ipaddress
        for p in glob.glob(os.path.join(BASE_DIR, "geoip", "*.txt")):
            with open(p, "r", encoding="utf-8") as f:
                for line_no, line in enumerate(f, 1):
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    try:
                        ipaddress.ip_network(line, strict=False)
                    except ValueError as e:
                        self.fail(f"Invalid CIDR '{line}' at {p}:{line_no}: {e}")

    def test_remnawave_singbox_rulesets_coherence(self):
        import json
        sb_path = os.path.join(BASE_DIR, "ADDON_AUTOROUTING", "Remnawave", "singbox_subscription_template.json")
        with open(sb_path, "r", encoding="utf-8") as f:
            sb = json.load(f)
        declared_rule_sets = {rs["tag"] for rs in sb.get("route", {}).get("rule_set", [])}
        for idx, rule in enumerate(sb.get("route", {}).get("rules", [])):
            refs = rule.get("rule_set", [])
            if isinstance(refs, str):
                refs = [refs]
            for r in refs:
                self.assertIn(r, declared_rule_sets, f"Rule #{idx} references undeclared rule_set '{r}' in {sb_path}")
        declared_dns = {s["tag"] for s in sb.get("dns", {}).get("servers", [])}
        for idx, dr in enumerate(sb.get("dns", {}).get("rules", [])):
            srv = dr.get("server")
            if srv:
                self.assertIn(srv, declared_dns, f"DNS rule #{idx} references undeclared server '{srv}' in {sb_path}")

        # Verify sing-box 1.13-1.14 compatibility (no legacy DNS/outbound/inbound schema)
        dns_cfg = sb.get("dns", {})
        self.assertNotIn("fakeip", dns_cfg, "Top-level dns.fakeip was removed in sing-box 1.14")
        self.assertIn(dns_cfg.get("final"), declared_dns, "dns.final must reference a declared server")
        for srv in dns_cfg.get("servers", []):
            self.assertIn("type", srv, f"DNS server '{srv.get('tag')}' must use typed format (sing-box 1.12+)")
            self.assertNotIn("address", srv, f"Legacy dns.servers[].address removed in sing-box 1.14: {srv}")
            self.assertNotIn("address_strategy", srv, f"Legacy address_strategy on DNS server: {srv}")
            self.assertNotEqual(srv.get("detour"), "direct", f"detour='direct' is invalid on DNS server in sing-box 1.12+: {srv}")

        route_cfg = sb.get("route", {})
        self.assertIn(route_cfg.get("default_domain_resolver"), declared_dns, "route.default_domain_resolver missing/undeclared")
        rules = route_cfg.get("rules", [])
        self.assertEqual(rules[0].get("action"), "sniff", "First route rule must be sniff action")
        for idx, rule in enumerate(rules):
            self.assertNotEqual(rule.get("outbound"), "block", f"Rule #{idx} uses removed outbound='block'")
        lava_rule = next((r for r in rules if "lava.ru" in r.get("domain_suffix", [])), None)
        self.assertIsNone(lava_rule, "lava.ru must not be forced into proxy")

        self.assertNotIn("whitelist-ip", declared_rule_sets, "Duplicate whitelist-ip must not bloat sing-box RAM")
        self.assertTrue(dns_cfg.get("independent_cache"), "dns.independent_cache must be True for FakeIP isolation")
        cache_file = sb.get("experimental", {}).get("cache_file", {})
        self.assertTrue(cache_file.get("enabled"), "experimental.cache_file.enabled must be True")
        self.assertTrue(cache_file.get("store_fakeip"), "experimental.cache_file.store_fakeip must be True")

        idx_direct_ip = next(
            (i for i, r in enumerate(rules) if "direct-ip" in r.get("rule_set", [])),
            None,
        )
        self.assertIsNotNone(idx_direct_ip, "direct-ip rule missing in sing-box template")
        self.assertGreater(idx_direct_ip, 0)
        self.assertEqual(
            rules[idx_direct_ip - 1].get("action"),
            "resolve",
            "resolve action must immediately precede direct-ip for FakeIP fallback",
        )
        idx_geoblock_sb = next(
            (i for i, r in enumerate(rules) if "category-geoblock-ru" in r.get("rule_set", [])),
            None,
        )
        idx_apns_sb = next(
            (
                i
                for i, r in enumerate(rules)
                if "push.apple.com" in r.get("domain", [])
                or "push.apple.com" in r.get("domain_suffix", [])
            ),
            None,
        )
        self.assertIsNotNone(idx_apns_sb)
        self.assertLess(idx_apns_sb, idx_geoblock_sb, "Apple APNs must precede category-geoblock-ru in sing-box")

        for ib in sb.get("inbounds", []):
            self.assertNotIn("sniff", ib, f"Legacy inbound sniff field in {ib.get('tag')}")
            self.assertNotIn("inet4_address", ib, f"Legacy inet4_address in {ib.get('tag')}")
            self.assertNotIn("inet6_address", ib, f"Legacy inet6_address in {ib.get('tag')}")
            if ib.get("type") == "tun":
                self.assertIsInstance(ib.get("address"), list, "tun inbound must use address array")
                self.assertEqual(ib.get("stack"), "system", "tun stack must be system to fit iPhone 50MB RAM limit")

        for ob in sb.get("outbounds", []):
            self.assertNotIn(ob.get("type"), ("dns", "block"), f"Removed legacy special outbound type={ob.get('type')}")

    def test_apple_wallet_routing_and_priority(self):
        import json
        import glob

        # 1. Verify category-geoblock-ru has critical Apple Pay / Wallet domains
        geoblock_path = os.path.join(BASE_DIR, "data", "category-geoblock-ru")
        with open(geoblock_path, "r", encoding="utf-8") as f:
            geoblock_entries = {line.strip() for line in f if line.strip() and not line.startswith("#")}

        critical_domains = [
            "domain:wallet.apple.com",
            "domain:smp-device.apple.com",
            "domain:smp-device-content.apple.com",
            "domain:apple-pay-gateway.apple.com",
            "domain:paymentpass.apple.com",
            "domain:pass-services.apple.com",
            "domain:applepaycash.net",
            "domain:applewallet.com",
            "domain:pos-device.apple.com",
            "domain:smp-paymentservices.apple.com",
            "domain:applepay.cdn-apple.com",
            "domain:token.americanexpress.com",
            "domain:smoothpebble.apple.com",
            "domain:pds.apple.com",
            "domain:vts.visa.com",
            "domain:mdes.mastercard.com",
        ]
        for d in critical_domains:
            self.assertIn(d, geoblock_entries, f"Missing {d} in data/category-geoblock-ru")

        # 2. Verify HAPP and INCY prioritize ProxySites over DirectSites
        for folder in ("HAPP", "INCY"):
            manifest_path = os.path.join(BASE_DIR, folder, "DEFAULT.JSON")
            with open(manifest_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            self.assertEqual(cfg.get("RouteOrder"), "block-proxy-direct")
            self.assertIn("geosite:category-geoblock-ru", cfg.get("ProxySites", []))
            self.assertIn("geosite:apple", cfg.get("DirectSites", []))

        # 3. Verify Mihomo configs have explicit Apple Wallet proxy rules before apple direct rule
        for yf in [
            os.path.join(BASE_DIR, "MIHOMO", "default.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_remnawave.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_3x-ui.yaml"),
        ]:
            with open(yf, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn("DOMAIN-KEYWORD,smp-device,PROXY", content, f"Missing smp-device keyword rule in {yf}")
            self.assertIn("DOMAIN-KEYWORD,smp-payment,PROXY", content, f"Missing smp-payment keyword rule in {yf}")
            self.assertIn("DOMAIN-KEYWORD,applepay,PROXY", content, f"Missing applepay keyword rule in {yf}")
            self.assertIn("DOMAIN,wallet.apple.com,PROXY", content, f"Missing wallet.apple.com rule in {yf}")
            self.assertIn("DOMAIN,pos-device.apple.com,PROXY", content, f"Missing pos-device rule in {yf}")
            self.assertIn("DOMAIN,smoothpebble.apple.com,PROXY", content, f"Missing smoothpebble rule in {yf}")
            idx_smp = content.find("DOMAIN-KEYWORD,smp-device,PROXY")
            idx_apple = content.find("RULE-SET,apple,DIRECT")
            self.assertGreater(idx_apple, idx_smp, f"Apple Wallet rules must precede RULE-SET,apple,DIRECT in {yf}")

        # 4. Verify Xray template routes category-geoblock-ru DNS to DoH ahead of Yandex DNS (if present)
        xray_path = os.path.join(BASE_DIR, "ADDON_AUTOROUTING", "Remnawave", "xray_location_template.json")
        if os.path.exists(xray_path):
            with open(xray_path, "r", encoding="utf-8") as f:
                xray = json.load(f)
            dns_servers = xray.get("dns", {}).get("servers", [])
            doh_server = next((s for s in dns_servers if isinstance(s, dict) and "geosite:category-geoblock-ru" in s.get("domains", [])), None)
            self.assertIsNotNone(doh_server, "Missing DoH DNS server for category-geoblock-ru in xray_location_template.json")
            self.assertTrue(doh_server.get("address", "").startswith("https://"), "category-geoblock-ru DNS must use secure DoH")

    def test_mihomo_ipv6_direct_precedence(self):
        for yf in [
            os.path.join(BASE_DIR, "MIHOMO", "default.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_remnawave.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_3x-ui.yaml"),
        ]:
            with open(yf, "r", encoding="utf-8") as f:
                content = f.read()
            idx_v6_vk1 = content.find("IP-CIDR,2a00:1148::/32,DIRECT,no-resolve")
            idx_v6_vk2 = content.find("IP-CIDR,2a14:25c6::/32,DIRECT,no-resolve")
            idx_drop = content.find("IP-CIDR,::/0,REJECT-DROP,no-resolve")
            self.assertNotEqual(idx_v6_vk1, -1, f"Missing 2a00:1148::/32 direct rule in {yf}")
            self.assertNotEqual(idx_v6_vk2, -1, f"Missing 2a14:25c6::/32 direct rule in {yf}")
            self.assertNotEqual(idx_drop, -1, f"Missing ::/0 REJECT-DROP rule in {yf}")
            self.assertLess(idx_v6_vk1, idx_drop, f"2a00:1148::/32 must precede ::/0 drop in {yf}")
            self.assertLess(idx_v6_vk2, idx_drop, f"2a14:25c6::/32 must precede ::/0 drop in {yf}")

    def test_data_no_redundant_subdomains(self):
        import glob
        for fpath in glob.glob(os.path.join(BASE_DIR, "data", "*")):
            if os.path.isdir(fpath) or os.path.basename(fpath) == "private":
                continue
            fname = os.path.basename(fpath)
            with open(fpath, "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]
            domains = set()
            for l in lines:
                if l.startswith("domain:"):
                    domains.add(l[7:])
                elif not l.startswith("full:") and not l.startswith("regexp:") and not l.startswith("include:"):
                    domains.add(l)
            for d in domains:
                parts = d.split(".")
                for i in range(1, len(parts)):
                    parent = ".".join(parts[i:])
                    self.assertNotIn(
                        parent,
                        domains,
                        f"Subdomain '{d}' in {fname} is shadowed by parent domain '{parent}'",
                    )

    def test_mihomo_sniffer_apple_protection(self):
        try:
            import yaml
        except ImportError:
            yaml = None

        configs = [
            os.path.join(BASE_DIR, "MIHOMO", "default.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_remnawave.yaml"),
            os.path.join(BASE_DIR, "RELOCANT", "mihomo.yaml"),
        ]
        for cfg_path in configs:
            with open(cfg_path, "r", encoding="utf-8") as f:
                content = f.read()
            if yaml is not None:
                doc = yaml.safe_load(content)
                sniffer = doc.get("sniffer", {})
                self.assertTrue(sniffer.get("enable"), f"Sniffer not enabled in {cfg_path}")
                skip_domain = sniffer.get("skip-domain", [])
                self.assertIn("+.apple.com", skip_domain, f"Missing '+.apple.com' in sniffer.skip-domain of {cfg_path}")
            else:
                self.assertIn("sniffer:", content)
                self.assertIn("enable: true", content)
                self.assertIn("+.apple.com", content)

    def test_mihomo_torrent_clients_no_duplicates(self):
        try:
            import yaml
        except ImportError:
            yaml = None

        tc_path = os.path.join(BASE_DIR, "MIHOMO", "torrent-clients.yaml")
        with open(tc_path, "r", encoding="utf-8") as f:
            content = f.read()
        if yaml is not None:
            data = yaml.safe_load(content)
            payload = data.get("payload", [])
            seen = set()
            for item in payload:
                self.assertNotIn(item, seen, f"Duplicate entry '{item}' in {tc_path}")
                seen.add(item)
        else:
            lines = [l.strip() for l in content.splitlines() if l.strip().startswith("- ")]
            items = [l[2:].strip().strip("'\"") for l in lines]
            self.assertEqual(len(items), len(set(items)), f"Duplicate entries in {tc_path}")

    def test_google_play_fcm_not_proxied(self):
        gp_path = os.path.join(BASE_DIR, "data", "google-play")
        with open(gp_path, "r", encoding="utf-8") as f:
            gp_lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]
        self.assertNotIn("domain:mtalk.google.com", gp_lines, "mtalk.google.com must not be in google-play to avoid proxying FCM")

        ru_path = os.path.join(BASE_DIR, "data", "category-ru")
        with open(ru_path, "r", encoding="utf-8") as f:
            ru_lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]
        self.assertIn("domain:mtalk.google.com", ru_lines, "mtalk.google.com must be in category-ru for direct FCM push")

    def test_category_geoblock_ru_no_torrent_trackers(self):
        def parse_file(fname):
            doms = set()
            with open(os.path.join(BASE_DIR, "data", fname), "r", encoding="utf-8") as f:
                for l in f:
                    l = l.strip()
                    if not l or l.startswith("#") or l.startswith("include:"):
                        continue
                    if l.startswith("domain:"):
                        doms.add(l[7:].strip().lower())
                    elif not l.startswith("full:") and not l.startswith("regexp:"):
                        doms.add(l.strip().lower())
            return doms

        geoblock = parse_file("category-geoblock-ru")
        torrent = parse_file("torrent")
        overlap = geoblock & torrent
        self.assertEqual(overlap, set(), f"Torrent trackers found in category-geoblock-ru: {overlap}")

    def test_mihomo_torrent_priority_and_no_resolve(self):
        configs = [
            os.path.join(BASE_DIR, "MIHOMO", "default.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_remnawave.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_3x-ui.yaml"),
        ]
        for cfg_path in configs:
            with open(cfg_path, "r", encoding="utf-8") as f:
                content = f.read()
            idx_torrent = content.find("RULE-SET,torrent-domains,DIRECT")
            idx_geoblock = content.find("RULE-SET,category-geoblock-ru,PROXY")
            self.assertNotEqual(idx_torrent, -1, f"Missing torrent-domains in {cfg_path}")
            self.assertNotEqual(idx_geoblock, -1, f"Missing category-geoblock-ru in {cfg_path}")
            self.assertLess(
                idx_torrent,
                idx_geoblock,
                f"torrent-domains must precede category-geoblock-ru in {cfg_path} to prevent torrent proxy leaks",
            )
            # Ensure direct-ips resolves unknown FakeIP tail domains (no no-resolve) and no duplicate whitelist-ips
            self.assertIn("RULE-SET,direct-ips,DIRECT", content, f"direct-ips missing in {cfg_path}")
            self.assertNotIn("RULE-SET,direct-ips,DIRECT,no-resolve", content, f"direct-ips must NOT use no-resolve with fake-ip in {cfg_path}")
            self.assertNotIn("whitelist-ips:", content, f"Duplicate whitelist-ips provider must be omitted in {cfg_path}")
            idx_ru_apps = content.find("RULE-SET,ru-apps,DIRECT")
            idx_direct_ips = content.find("RULE-SET,direct-ips,DIRECT")
            self.assertNotEqual(idx_ru_apps, -1, f"Missing ru-apps in {cfg_path}")
            self.assertLess(idx_geoblock, idx_ru_apps, f"ru-apps must stay below domain rules in {cfg_path}")
            self.assertLess(idx_ru_apps, idx_direct_ips, f"ru-apps must precede direct-ips in {cfg_path}")

    def test_shadowrocket_generation_and_rules(self):
        from tools.shadowrocket.generate_shadowrocket import parse_geosite_rule, build_all_shadowrocket
        self.assertEqual(parse_geosite_rule("domain:example.com"), "DOMAIN-SUFFIX,example.com")
        self.assertEqual(parse_geosite_rule("full:example.com @attr"), "DOMAIN,example.com")
        self.assertEqual(parse_geosite_rule("keyword:test # note"), "DOMAIN-KEYWORD,test")
        self.assertIsNone(parse_geosite_rule("regexp:^pattern.*$"))
        self.assertIsNone(parse_geosite_rule("# only comment"))

        stats = build_all_shadowrocket(verbose=False)
        self.assertIn("domain:category-geoblock-ru", stats)
        self.assertIn("ip:discord-ips", stats)
        self.assertIn("ip:whitelist-ips", stats)

        sr_default = os.path.join(BASE_DIR, "SHADOWROCKET", "DEFAULT.CONF")
        self.assertTrue(os.path.exists(sr_default), "SHADOWROCKET/DEFAULT.CONF missing")
        with open(sr_default, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("dns.google", content)
        self.assertIn("8.8.8.8", content)
        self.assertIn("dns.yandex.ru", content)
        self.assertIn("dns-direct-system = true", content)
        self.assertIn("cdn.jsdelivr.net/gh/mvrvntn/routing@main", content)
        self.assertNotIn("raw.githubusercontent.com", content)
        self.assertNotIn("common.dot.dns.yandex.net", content)
        self.assertIn("lkfl2.nalog.ru = 213.24.64.175", content)
        self.assertIn("rules/category-ads.list,REJECT", content)
        self.assertIn("rules/discord.list,PROXY", content)
        self.assertIn("rules/discord-ips.list,PROXY", content)
        self.assertNotIn("whitelist-ips.list", content)
        self.assertIn("GEOIP,BY,DIRECT", content)
        self.assertIn("GEOIP,RU,DIRECT", content)
        self.assertIn("FINAL,PROXY", content)
        self.assertLess(content.find("push.apple.com"), content.find("category-geoblock-ru.list"))
        self.assertLess(content.find("steam.list,DIRECT"), content.find("category-geoblock-ru.list"))

        # Verify include: directive expansion
        ads_all = os.path.join(BASE_DIR, "SHADOWROCKET", "rules", "category-ads-all.list")
        self.assertTrue(os.path.exists(ads_all))
        with open(ads_all, "r", encoding="utf-8") as f:
            ads_content = f.read()
        self.assertIn("DOMAIN-SUFFIX,adfox.yandex.ru", ads_content)
        self.assertGreater(stats.get("domain:category-ads-all", 0), 0)

        ai_list = os.path.join(BASE_DIR, "SHADOWROCKET", "rules", "ai.list")
        self.assertTrue(os.path.exists(ai_list))
        with open(ai_list, "r", encoding="utf-8") as f:
            ai_content = f.read()
        self.assertIn("DOMAIN-SUFFIX,deepmind.google", ai_content)
        self.assertIn("DOMAIN-SUFFIX,openai.com", ai_content)

    def test_marzban_and_marzneshin_subscription_helpers(self):
        """Test version parsing and KoridorResolver caching in ADDON_AUTOROUTING."""
        from unittest.mock import MagicMock, patch

        import sys
        for addon in ("Marzban", "Marzneshin"):
            sub_path = os.path.join(BASE_DIR, "ADDON_AUTOROUTING", addon, "subscription.py")
            self.assertTrue(os.path.exists(sub_path), f"{sub_path} missing")
            with open(sub_path, "r", encoding="utf-8") as f:
                lines = []
                for line in f:
                    if line.startswith("from fastapi") or line.startswith("from app."):
                        break
                    lines.append(line)
            ns = {}
            mock_requests = MagicMock()
            with patch.dict(sys.modules, {"requests": mock_requests}):
                exec("".join(lines), ns)

            # Test version functions if present
            if "_version_tuple" in ns and "_version_at_least" in ns:
                _version_tuple = ns["_version_tuple"]
                _version_at_least = ns["_version_at_least"]
                self.assertEqual(_version_tuple("1.8.29"), (1, 8, 29))
                self.assertEqual(_version_tuple("v2.0.1-beta"), (2, 0, 1, 0))
                self.assertTrue(_version_at_least("1.8.29", "1.8.0"))
                self.assertTrue(_version_at_least("2.0.0", "1.9.9"))
                self.assertFalse(_version_at_least("1.7.9", "1.8.0"))

            # Test _KoridorResolver
            _KoridorResolver = ns["_KoridorResolver"]
            # 1. Custom override via source
            with patch.dict(os.environ, {"KORIDOR_ROUTING_SOURCE": "custom", "KORIDOR_ROUTING_CUSTOM": "happ://custom-url"}):
                resolver = _KoridorResolver("default")
                self.assertEqual(resolver.get(), "happ://custom-url")

            # 2. HTTP fetch and caching
            mock_resp = MagicMock()
            mock_resp.text = "happ://routing/onadd/test-deeplink\n"
            mock_requests.get.reset_mock()
            mock_requests.get.return_value = mock_resp
            with patch.dict(os.environ, {"KORIDOR_ROUTING_SOURCE": "default", "KORIDOR_ROUTING_CUSTOM": ""}):
                resolver = _KoridorResolver("default")
                val1 = resolver.get()
                self.assertEqual(val1, "happ://routing/onadd/test-deeplink")
                # Second call should use cache without HTTP request
                val2 = resolver.get()
                self.assertEqual(val2, "happ://routing/onadd/test-deeplink")
                self.assertEqual(mock_requests.get.call_count, 1)

    def test_check_dead_domains_parser(self):
        from tools.check_dead_domains import clean_domain
        self.assertEqual(clean_domain("domain:example.com"), "example.com")
        self.assertEqual(clean_domain("full:Sub.EXAMPLE.COM @ads # comment"), "sub.example.com")
        self.assertIsNone(clean_domain("keyword:google"))
        self.assertIsNone(clean_domain("regexp:.*google.*"))
        self.assertIsNone(clean_domain("# just comment"))

    def test_discord_bulletproof_routing(self):
        """Verify Discord failsafe rules across Mihomo, Sing-box, Xray, and Shadowrocket."""
        # 1. Mihomo configs
        mihomo_files = [
            os.path.join(BASE_DIR, "MIHOMO", "default.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_remnawave.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_3x-ui.yaml"),
        ]
        for mf in mihomo_files:
            with open(mf, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn("AND,((NETWORK,UDP),(DST-PORT,19294-19344)),💬 Discord", content, f"Missing UDP 19294-19344 in {mf}")
            self.assertIn("webcord", content, f"Missing webcord in {mf}")
            self.assertIn("vesktop", content, f"Missing vesktop in {mf}")

        # 2. Sing-box template
        sb_path = os.path.join(BASE_DIR, "ADDON_AUTOROUTING", "Remnawave", "singbox_subscription_template.json")
        with open(sb_path, "r", encoding="utf-8") as f:
            import json
            sb = json.load(f)
        rules = sb.get("route", {}).get("rules", [])
        has_discord_port = any(
            r.get("network") == "udp" and "19294:19344" in r.get("port_range", []) and r.get("outbound") == "→ Remnawave"
            for r in rules
        )
        self.assertTrue(has_discord_port, "Missing Discord UDP port_range 19294:19344 rule in Sing-box template")

        # 3. Xray template (if present)
        xray_path = os.path.join(BASE_DIR, "ADDON_AUTOROUTING", "Remnawave", "xray_location_template.json")
        if os.path.exists(xray_path):
            with open(xray_path, "r", encoding="utf-8") as f:
                xray = json.load(f)
            xrules = xray.get("routing", {}).get("rules", [])
            has_xray_port = any(
                r.get("network") == "udp" and r.get("port") == "19294-19344" and r.get("outboundTag") == "proxy"
                for r in xrules
            )
            self.assertTrue(has_xray_port, "Missing Discord UDP port 19294-19344 in Xray template")

        # 4. Shadowrocket DEFAULT.CONF has Discord UDP port range (WHITELIST.CONF intentionally omits redundant PROXY rules)
        sr_default_path = os.path.join(BASE_DIR, "SHADOWROCKET", "DEFAULT.CONF")
        with open(sr_default_path, "r", encoding="utf-8") as f:
            self.assertIn("DEST-PORT,19294-19344,PROXY", f.read(), f"Missing DEST-PORT,19294-19344,PROXY in {sr_default_path}")

        # 5. GeoIP CIDR full Cloudflare Anycast edge
        with open(os.path.join(BASE_DIR, "geoip", "discord.txt"), "r", encoding="utf-8") as f:
            discord_cidrs = f.read()
        self.assertIn("162.159.128.0/19", discord_cidrs, "Missing 162.159.128.0/19 in geoip/discord.txt")

    def test_no_cross_action_domain_overlaps(self):
        """Ensure Direct categories do not share exact domains with Proxy or Block categories."""
        def parse_category(fname):
            doms = set()
            with open(os.path.join(BASE_DIR, "data", fname), "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if not s or s.startswith("#") or s.startswith("include:") or s.startswith("regexp:"):
                        continue
                    for pfx in ("domain:", "full:", "keyword:"):
                        if s.startswith(pfx):
                            s = s[len(pfx):]
                            break
                    doms.add(s.strip(". ").lower())
            return doms

        direct_cats = ("category-ru", "whitelist", "epicgames", "steam", "riot", "escapefromtarkov", "origin", "faceit", "microsoft")
        proxy_cats = ("category-geoblock-ru", "google-play", "discord", "telegram", "youtube", "ai", "google-deepmind")
        block_cats = ("category-ads", "win-spy", "torrent")

        direct_union = set().union(*(parse_category(c) for c in direct_cats))
        proxy_union = set().union(*(parse_category(c) for c in proxy_cats))
        block_union = set().union(*(parse_category(c) for c in block_cats))

        self.assertEqual(
            direct_union & proxy_union,
            set(),
            f"Direct and Proxy categories have overlapping domains: {direct_union & proxy_union}",
        )
        self.assertEqual(
            direct_union & block_union,
            set(),
            f"Direct and Block categories have overlapping domains: {direct_union & block_union}",
        )

    def test_mihomo_payload_files_no_duplicates(self):
        """Ensure MIHOMO/games.yaml, ru-apps.yaml, and torrent-clients.yaml have no duplicate entries."""
        for fname in ("games.yaml", "ru-apps.yaml", "torrent-clients.yaml"):
            fpath = os.path.join(BASE_DIR, "MIHOMO", fname)
            items = []
            with open(fpath, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if s.startswith("- "):
                        items.append(s)
            self.assertEqual(len(items), len(set(items)), f"Duplicate entries found in MIHOMO/{fname}")

    def test_mihomo_rule_precedence_no_shadowing(self):
        """Ensure dedicated selector groups (Youtube, Discord, Games), Push, and DNS respect-rules are valid."""
        import yaml
        for fname in ("default.yaml", "template_remnawave.yaml", "template_3x-ui.yaml"):
            fpath = os.path.join(BASE_DIR, "MIHOMO", fname)
            with open(fpath, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            rules = data.get("rules", [])
            self.assertEqual(rules[-1], "MATCH,PROXY")
            for rule in rules:
                if rule.startswith("RULE-SET,"):
                    self.assertIn(rule.split(",")[1], data["rule-providers"], fname)
            idx_yt = next(i for i, r in enumerate(rules) if r.startswith("RULE-SET,youtube,"))
            idx_dc = next(i for i, r in enumerate(rules) if r.startswith("RULE-SET,discord,"))
            idx_steam = next(i for i, r in enumerate(rules) if r.startswith("RULE-SET,steam,"))
            idx_games = next(i for i, r in enumerate(rules) if r.startswith("RULE-SET,games,"))
            idx_fcm = next(i for i, r in enumerate(rules) if r == "DOMAIN-SUFFIX,fcm.googleapis.com,DIRECT")
            idx_fcm_xmpp = next(i for i, r in enumerate(rules) if r == "DOMAIN-SUFFIX,fcm-xmpp.googleapis.com,DIRECT")
            idx_geo = next(i for i, r in enumerate(rules) if r.startswith("RULE-SET,category-geoblock-ru,"))
            self.assertIn("DOMAIN-SUFFIX,vivox.com,DIRECT", rules[:idx_geo], fname)
            self.assertLess(idx_yt, idx_geo, f"youtube rule must precede category-geoblock-ru in {fname}")
            self.assertLess(idx_dc, idx_geo, f"discord rule must precede category-geoblock-ru in {fname}")
            self.assertLess(idx_steam, idx_geo, f"steam rule must precede category-geoblock-ru in {fname}")
            self.assertLess(idx_games, idx_geo, f"games rule must precede category-geoblock-ru in {fname}")
            self.assertLess(idx_fcm, idx_geo, f"FCM push rule must precede category-geoblock-ru in {fname}")
            self.assertLess(idx_fcm_xmpp, idx_geo, f"FCM XMPP push rule must precede category-geoblock-ru in {fname}")

            url_test_groups = [g for g in data.get("proxy-groups", []) if g.get("type") == "url-test"]
            self.assertTrue(url_test_groups, f"Expected url-test group in {fname}")
            for g in url_test_groups:
                self.assertEqual(g.get("interval"), 300, f"url-test interval mismatch in {fname}")
                self.assertEqual(g.get("tolerance"), 150, f"url-test tolerance mismatch in {fname}")

            if fname in ("default.yaml", "template_remnawave.yaml"):
                self.assertEqual(data.get("keep-alive-idle"), 30, f"keep-alive-idle mismatch in {fname}")
                self.assertEqual(data.get("keep-alive-interval"), 30, f"keep-alive-interval mismatch in {fname}")
                dns_cfg = data.get("dns", {})
                self.assertEqual(dns_cfg.get("cache-algorithm"), "arc", f"dns.cache-algorithm mismatch in {fname}")
                self.assertIs(dns_cfg.get("prefer-h3"), False, f"dns.prefer-h3 must be False in {fname}")
                self.assertIs(dns_cfg.get("respect-rules"), True, f"dns.respect-rules must be True in {fname}")
                self.assertEqual(
                    dns_cfg.get("direct-nameserver"),
                    ["77.88.8.8", "77.88.8.1"],
                    f"dns.direct-nameserver mismatch in {fname}",
                )
                self.assertEqual(
                    dns_cfg.get("nameserver"),
                    ["https://8.8.8.8/dns-query", "https://8.8.4.4/dns-query"],
                    f"dns.nameserver mismatch in {fname}",
                )
                fake_ip_filter = dns_cfg.get("fake-ip-filter", [])
                self.assertIn("+.lan", fake_ip_filter, f"Missing +.lan in fake-ip-filter of {fname}")
                self.assertIn("+.local", fake_ip_filter, f"Missing +.local in fake-ip-filter of {fname}")

        wl_yaml_path = os.path.join(BASE_DIR, "MIHOMO", "template_whitelist.yaml")
        with open(wl_yaml_path, "r", encoding="utf-8") as f:
            wl_data = yaml.safe_load(f)
        wl_dns = wl_data.get("dns", {})
        self.assertIs(wl_dns.get("respect-rules"), True, "dns.respect-rules must be True in template_whitelist.yaml")
        self.assertEqual(wl_dns.get("direct-nameserver"), ["77.88.8.8", "77.88.8.1"])
        self.assertEqual(wl_dns.get("nameserver"), ["https://8.8.8.8/dns-query", "https://8.8.4.4/dns-query"])

        rel_path = os.path.join(BASE_DIR, "RELOCANT", "mihomo.yaml")
        with open(rel_path, "r", encoding="utf-8") as f:
            rel_data = yaml.safe_load(f)
        self.assertIn("ru-apps", rel_data.get("rule-providers", {}))
        self.assertIn("RULE-SET,ru-apps,🇷🇺 Прокси РФ", rel_data.get("rules", []))

    def test_shadowrocket_and_xray_consistency(self):
        """Verify RELOCANT/SHADOWROCKET.CONF and Xray rule fields."""
        import json
        sr_rel = os.path.join(BASE_DIR, "RELOCANT", "SHADOWROCKET.CONF")
        self.assertTrue(os.path.isfile(sr_rel), "Missing RELOCANT/SHADOWROCKET.CONF")
        with open(sr_rel, "r", encoding="utf-8") as f:
            rel_text = f.read()
        self.assertIn("GEOIP,RU,PROXY", rel_text)
        self.assertIn("FINAL,DIRECT", rel_text)

        xray_path = os.path.join(BASE_DIR, "ADDON_AUTOROUTING", "Remnawave", "xray_location_template.json")
        if os.path.exists(xray_path):
            with open(xray_path, "r", encoding="utf-8") as f:
                xray = json.load(f)
            for i, r in enumerate(xray.get("routing", {}).get("rules", [])):
                self.assertEqual(r.get("type"), "field", f"Rule #{i} in xray_location_template.json missing type='field'")

    def test_openwrt_domain_cleaning_and_validation(self):
        """Test domain cleaning and FQDN validation logic."""
        self.assertEqual(clean_domain("domain:example.com"), "example.com")
        self.assertEqual(clean_domain("full:sub.domain.org"), "sub.domain.org")
        self.assertEqual(clean_domain("domain:ad.tracker.com @ads"), "ad.tracker.com")
        self.assertEqual(clean_domain("domain:sentry.io # inline comment"), "sentry.io")
        self.assertTrue(is_valid_domain("example.com"))
        self.assertFalse(is_valid_domain("ru"))
        self.assertTrue(is_valid_domain("ru", allow_bare_tld=True))
        self.assertTrue(is_valid_domain("chatgpt.com"))
        self.assertFalse(is_valid_domain("192.168.1.1"))
        self.assertFalse(is_valid_domain("^chatgpt-async-webps-prod-\\S+-\\d+\\.webpubsub\\.azure\\.com$"))
        self.assertFalse(is_valid_domain("^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$"))

    def test_openwrt_build_and_headers(self):
        """Verify OpenWrt domain and IP list generation, naming, and headers."""
        import glob
        from pathlib import Path
        data_dir = Path(BASE_DIR) / "data"
        geoip_dir = Path(BASE_DIR) / "geoip"
        dom_out = Path(BASE_DIR) / "OPENWRT" / "domains"
        ip_out = Path(BASE_DIR) / "OPENWRT" / "ips"

        dom_files = build_domains(data_dir, dom_out)
        ip_files = build_ips(geoip_dir, ip_out)

        self.assertGreaterEqual(len(dom_files), 25)
        self.assertGreaterEqual(len(ip_files), 5)

        for df in dom_files:
            self.assertTrue(df.name.startswith("koridor_"), f"{df.name} must start with koridor_")
            self.assertTrue(df.name.endswith(".lst"), f"{df.name} must end with .lst")
            with open(df, "r", encoding="utf-8") as f:
                lines = [l.rstrip("\r\n") for l in f]
            self.assertGreaterEqual(len(lines), 3)
            self.assertEqual(lines[0], "# Project: «коридор роутинг»")
            self.assertEqual(lines[1], "# Source: https://github.com/mvrvntn/routing")
            self.assertEqual(lines[2], "# Сервис «коридор»: https://tinyurl.com/koridor-start")

        # Verify bare non-FQDN labels like 'youtube' and 'xbox' are stripped
        yt_lst = dom_out / "koridor_youtube.lst"
        with open(yt_lst, "r", encoding="utf-8") as f:
            yt_domains = set(f.read().splitlines())
        self.assertNotIn("youtube", yt_domains)
        self.assertIn("youtube.com", yt_domains)

        ms_lst = dom_out / "koridor_microsoft.lst"
        with open(ms_lst, "r", encoding="utf-8") as f:
            ms_domains = set(f.read().splitlines())
        self.assertNotIn("xbox", ms_domains)
        self.assertIn("microsoft.com", ms_domains)

        # Verify category-ru still preserves ccTLDs
        ru_lst = dom_out / "koridor_category-ru.lst"
        with open(ru_lst, "r", encoding="utf-8") as f:
            ru_domains = set(f.read().splitlines())
        self.assertIn("ru", ru_domains)
        self.assertIn("by", ru_domains)

        for ipf in ip_files:
            self.assertTrue(ipf.name.startswith("koridor_"), f"{ipf.name} must start with koridor_")
            self.assertTrue(ipf.name.endswith(".lst"), f"{ipf.name} must end with .lst")
            with open(ipf, "r", encoding="utf-8") as f:
                lines = [l.rstrip("\r\n") for l in f]
            self.assertGreaterEqual(len(lines), 3)
            self.assertEqual(lines[0], "# Project: «коридор роутинг»")
            self.assertEqual(lines[1], "# Source: https://github.com/mvrvntn/routing")
            self.assertEqual(lines[2], "# Сервис «коридор»: https://tinyurl.com/koridor-start")

    def test_openwrt_ai_domains_complete(self):
        """Verify AI domains in koridor_ai.lst + koridor_ai_extra.lst without data/ pollution or conflicts."""
        from pathlib import Path
        ai_lst_path = Path(BASE_DIR) / "OPENWRT" / "domains" / "koridor_ai.lst"
        ai_extra_lst_path = Path(BASE_DIR) / "OPENWRT" / "domains" / "koridor_ai_extra.lst"
        extra_src_path = Path(BASE_DIR) / "tools" / "openwrt" / "extra_domains" / "ai_extra"

        self.assertTrue(ai_lst_path.is_file(), "Missing koridor_ai.lst")
        self.assertTrue(ai_extra_lst_path.is_file(), "Missing koridor_ai_extra.lst")
        self.assertTrue(extra_src_path.is_file(), "Missing tools/openwrt/extra_domains/ai_extra")
        self.assertFalse((Path(BASE_DIR) / "data" / "ai_extra").exists(), "ai_extra must not live in data/")

        with open(ai_lst_path, "r", encoding="utf-8") as f:
            ai_domains = set(line for line in f.read().splitlines() if line and not line.startswith("#"))

        with open(ai_extra_lst_path, "r", encoding="utf-8") as f:
            extra_lines = f.read().splitlines()
        self.assertGreaterEqual(len(extra_lines), 4)
        self.assertEqual(extra_lines[0], "# Project: «коридор роутинг»")
        self.assertEqual(extra_lines[1], "# Source: https://github.com/mvrvntn/routing")
        self.assertEqual(extra_lines[2], "# Сервис «коридор»: https://tinyurl.com/koridor-start")
        ai_extra_domains = set(line for line in extra_lines if line and not line.startswith("#"))

        self.assertTrue(
            ai_domains.isdisjoint(ai_extra_domains),
            f"koridor_ai.lst and koridor_ai_extra.lst must not overlap: {ai_domains & ai_extra_domains}",
        )

        required_koridor_ai = [
            "challenges.cloudflare.com",
            "arkoselabs.com",
            "tcr9i.chat.openai.com",
            "webpubsub.azure.com",
            "chatgpt.livekit.cloud",
            "chat.com",
            "chatgpt.site",
            "openai.org",
            "openai.fm",
            "oaistatsig.com",
            "openai.com.cdn.cloudflare.net",
            "openaiapi-site.azureedge.net",
            "openaicom.azureedge.net",
            "openaicom-api-bdcpf8c6d2e9atf6.z01.azurefd.net",
            "openaicomproductionae4b.blob.core.windows.net",
            "oaidalleapiprodscus.blob.core.windows.net",
            "openaiassets.blob.core.windows.net",
            "openaicom.imgix.net",
            "ai.com",
            "crixet.com",
            "host.livekit.cloud",
            "turn.livekit.cloud",
            "funcaptcha.com",
            "anthropic.team",
            "ant.dev",
            "antspace.dev",
            "claude.com",
            "claude.app",
            "clau.de",
            "claude.dev",
            "claude.new",
            "claude.site",
            "claudeacademy.com",
            "claudepages.dev",
            "claudestudio.com",
            "claudeusercontent.com",
            "claudemcpclient.com",
            "claudemcpcontent.com",
            "perplexity.com",
            "pplx-res.cloudinary.com",
            "ppl-ai-file-upload.s3.amazonaws.com",
            "cursor.so",
            "cursorapi.com",
            "cursor-cdn.com",
            "cursorvm.com",
            "anysphere.co",
            "anysphere.com",
            "featuregates.org",
            "prodregistryv2.org",
            "statsigapi.net",
            "intercom.io",  # OpenAI's official network allowlist includes *.intercom.io.
            "antigravity-unleash.goog",
            "antigravity.google",
            "antigravity.googleapis.com",
            "apis.google.com",
            "clients6.google.com",
            "colab.google",
            "colab.research.google.com",
            "gemini.gstatic.com",
            "generativeai.google",
            "generativeai.google.com",
            "generativelanguage.googleapis.com",
            "makersuite.google.com",
            "myaccount.google.com",
            "notebooklm.googleapis.com",
            "o.pki.goog",
            "ogs.google.com",
            "oasis.ai",
            "oasis-ai.org",
        ]
        for req_dom in required_koridor_ai:
            self.assertIn(req_dom, ai_domains, f"Missing required AI domain {req_dom} in koridor_ai.lst")

        required_extra_ai = [
            "assetsconfigcdn.org",
            "featureassets.org",
            "livekit.cloud",
            "statsig.com",
            "stripe.com",
            "stripe.network",
            "stripecdn.com",
            "workos.com",
        ]
        self.assertEqual(ai_extra_domains, set(required_extra_ai))

        combined_ai = ai_domains | ai_extra_domains
        forbidden_domains = [
            "stun.l.google.com",
            "stun.cloudflare.com",
            "x.com",
            "twitter.com",
            "twimg.com",
            "datadoghq.com",
            "launchdarkly.com",
            "segment.io",
            "segment.com",
            "auth0.com",
            "cloudflareinsights.com",
            "cloudflare-ech.com",
            "youtube.com",
            "discord.com",
            "t.me",
        ]
        for bad_dom in forbidden_domains:
            self.assertNotIn(bad_dom, combined_ai, f"Conflicting domain {bad_dom} must not be in AI lists")

        geoblock_lst_path = Path(BASE_DIR) / "OPENWRT" / "domains" / "koridor_category-geoblock-ru.lst"
        self.assertTrue(geoblock_lst_path.is_file(), "Missing koridor_category-geoblock-ru.lst")
        with open(geoblock_lst_path, "r", encoding="utf-8") as f:
            geoblock_domains = set(line for line in f.read().splitlines() if line and not line.startswith("#"))
        for expected in ("deepl.com", "notion.site", "notion.so", "4pda.to", "lolz.live", "lolz.guru", "zelenka.guru", "oasis.ai", "oasis-ai.org"):
            self.assertIn(expected, geoblock_domains, f"Missing {expected} in koridor_category-geoblock-ru.lst")
        for dead in ("4pda.ru", "4pda.ws", "i.4pda.ws"):
            self.assertNotIn(dead, geoblock_domains, f"Dead domain {dead} must not be in koridor_category-geoblock-ru.lst")

    def test_openwrt_extra_domains_collision_guard(self):
        """Verify build_domains accepts extra_dir and rejects colliding filenames."""
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d_dir = root / "data"
            e_dir = root / "extra"
            o_dir = root / "out"
            d_dir.mkdir()
            e_dir.mkdir()
            (d_dir / "ai").write_text("domain:openai.com\n", encoding="utf-8")
            (e_dir / "ai_extra").write_text("domain:workos.com\n", encoding="utf-8")

            built = build_domains(d_dir, o_dir, e_dir)
            self.assertEqual([p.name for p in built], ["koridor_ai.lst", "koridor_ai_extra.lst"])

            (e_dir / "ai").write_text("domain:conflict.example\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                build_domains(d_dir, o_dir, e_dir)

    def test_curated_domain_additions_and_ads_split(self):
        """Verify curated whitelist, category-ru, geoblock, Apple Push, and ads split additions."""
        from pathlib import Path

        def read_openwrt_set(name: str) -> set[str]:
            p = Path(BASE_DIR) / "OPENWRT" / "domains" / f"koridor_{name}.lst"
            return {line for line in p.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")}

        critical_non_ru = {
            "tinkoff.com", "tinkoff-group.com", "t-tech.dev", "t.finance",
            "t-static-online.com", "f6.security", "selcdn.net", "servicepipe.tech",
            "sbercloud.tech", "cdnvideo.com", "vk.cloud",
            "cabinet-web-service.com", "online-service-account.com", "service-account-online.com",
            "web-cabinet-online.com", "web-cabinet-service.com",
            "paywb.com", "vkpay.com", "vkpay.io", "vkontakte.com", "vkcdnservice.com", "ivicdn.com",
        }
        wl_domains = read_openwrt_set("whitelist")
        cat_ru_domains = read_openwrt_set("category-ru")
        self.assertIn("mavrtun.ru", wl_domains, "Missing mavrtun.ru in koridor_whitelist.lst")
        for dom in ("iitrust.ru", "selectel.ru", "cloud.ru", "sbercloud.ru", "servicepipe.ru", "facct.ru", "raiffeisen.ru", "cdek.ru"):
            self.assertIn(dom, wl_domains, f"Missing {dom} in koridor_whitelist.lst")
        self.assertIn("mng.tl", cat_ru_domains, "Missing mng.tl in koridor_category-ru.lst")
        for dom in critical_non_ru:
            self.assertIn(dom, wl_domains, f"Missing {dom} in koridor_whitelist.lst")
            self.assertIn(dom, cat_ru_domains, f"Missing {dom} in koridor_category-ru.lst")

        for dom in ("whitebird.io", "mir24.tv", "rt.com", "rt-english.com", "tvoyhod.online", "vmeste-rf.tv", "soloviev.live"):
            self.assertIn(dom, cat_ru_domains, f"Missing {dom} in koridor_category-ru.lst")

        geoblock_domains = read_openwrt_set("category-geoblock-ru")
        for dom in ("messenger.com", "m.me", "fb.me", "gog.com", "playstation.com"):
            self.assertIn(dom, geoblock_domains, f"Missing {dom} in koridor_category-geoblock-ru.lst")

        apple_domains = read_openwrt_set("apple")
        self.assertIn("courier-push-apple.com.akadns.net", apple_domains)
        self.assertIn("push-apple.com.akadns.net", apple_domains)

        ads_domains = read_openwrt_set("category-ads")
        ads_all_domains = read_openwrt_set("category-ads-all")
        for dom in (
            "adservice.google.com", "adsrvr.org", "amazon-adsystem.com", "googletagservices.com", "startapp.com",
            "demdex.net", "360yield.com", "betweendigital.com", "adhigh.net", "otm-r.com", "buzzoola.com",
            "hybrid.ai", "targetads.io", "skcrtxr.com", "luxcdn.com",
        ):
            self.assertIn(dom, ads_domains, f"Missing {dom} in koridor_category-ads.lst")
            self.assertIn(dom, ads_all_domains, f"Missing {dom} in koridor_category-ads-all.lst")
        for strict_dom in ("google-analytics.com", "flurry.com"):
            self.assertNotIn(strict_dom, ads_domains, f"{strict_dom} must stay out of base category-ads")
            self.assertIn(strict_dom, ads_all_domains, f"Missing {strict_dom} in koridor_category-ads-all.lst")

    def test_mihomo_fakeip_ram_and_ru_apps_guardrails(self):
        """Ensure Mihomo configs avoid FakeIP no-resolve leaks, use iOS-safe RAM settings, and cover RU apps."""
        import yaml

        all_profiles = [
            os.path.join(BASE_DIR, "MIHOMO", "default.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_remnawave.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_3x-ui.yaml"),
            os.path.join(BASE_DIR, "MIHOMO", "template_whitelist.yaml"),
            os.path.join(BASE_DIR, "RELOCANT", "mihomo.yaml"),
        ]
        for path in all_profiles:
            with open(path, "r", encoding="utf-8") as f:
                raw = f.read()
            data = yaml.safe_load(raw)
            if "tcp-concurrent" in data:
                self.assertTrue(data["tcp-concurrent"], f"tcp-concurrent must be True in {path}")
            if "tun" in data:
                self.assertEqual(data["tun"].get("stack"), "system", f"tun.stack must be system in {path}")
            for grp in data.get("proxy-groups", []):
                if grp.get("type") in ("url-test", "fallback"):
                    self.assertTrue(grp.get("lazy"), f"Group '{grp.get('name')}' must set lazy: true in {path}")
            self.assertNotIn("RULE-SET,direct-ips,DIRECT,no-resolve", raw, f"no-resolve breaks FakeIP in {path}")
            self.assertNotIn("RULE-SET,whitelist-ips,DIRECT,no-resolve", raw, f"no-resolve breaks FakeIP in {path}")
            self.assertNotIn("RULE-SET,direct-ips,🛡️ VPN,no-resolve", raw, f"no-resolve breaks FakeIP in {path}")

        wl_path = os.path.join(BASE_DIR, "MIHOMO", "template_whitelist.yaml")
        with open(wl_path, "r", encoding="utf-8") as f:
            wl_data = yaml.safe_load(f)
        fake_filter = wl_data.get("dns", {}).get("fake-ip-filter", [])
        self.assertNotIn("*.lan", fake_filter)
        self.assertNotIn("*.local", fake_filter)
        self.assertIn("+.lan", fake_filter)
        self.assertIn("+.local", fake_filter)
        self.assertNotIn("apple", wl_data.get("rule-providers", {}), "WHITELIST mode must not send Apple DIRECT")

        rel_path = os.path.join(BASE_DIR, "RELOCANT", "mihomo.yaml")
        with open(rel_path, "r", encoding="utf-8") as f:
            rel_data = yaml.safe_load(f)
        self.assertNotIn("whitelist-ips", rel_data.get("rule-providers", {}), "RELOCANT mihomo must not duplicate whitelist-ips")

        ru_apps_path = os.path.join(BASE_DIR, "MIHOMO", "ru-apps.yaml")
        with open(ru_apps_path, "r", encoding="utf-8") as f:
            ru_apps_raw = f.read()
        for pkg in (
            "ru.nalog.lkfl", "ru.nalog.lknpd", "ru.yandex.market", "ru.samokat.app",
            "ru.mchs.app", "ru.sberbank.sberid", "ru.cryptopro.csp",
            "ru.ivi.client", "com.amdteka", "com.vgtrk.smotrim", "ru.mos.amina.app",
            "com.flowwow", "ru.mkb.mobile", "ru.superapp.plus",
            "com.BOGG.ART.VKT", "com.dartit.RTcabinet",
            "ru.rshb.digitalCoworkerOffice", "ru.x5.mrm_android.personalDevice",
            "com.bssys.novikomretail", "com.hicebank.android", "com.altyn.wallet",
            "ru.ibreform.rtlink", "ru.kinomax", "com.podsas.sasflix", "ru.pepper",
        ):
            self.assertIn(pkg, ru_apps_raw, f"Missing {pkg} in MIHOMO/ru-apps.yaml")
        self.assertNotIn("com.kaspersky.secure.connection", ru_apps_raw, "VPN client must stay out of ru-apps bypass list")
        self.assertNotIn("ru.fourpda.client", ru_apps_raw, "4PDA is geoblocked/proxied and must stay out of ru-apps bypass list")

    def test_iphone_ram_and_whitelist_jsonsub_guardrails(self):
        """Ensure WHITELIST (UAV blackout bypass), JSONSUB, RELOCANT, and Shadowrocket stay iOS-safe."""
        import json

        for client in ("HAPP", "INCY"):
            wl_path = os.path.join(BASE_DIR, client, "WHITELIST.JSON")
            with open(wl_path, "r", encoding="utf-8") as f:
                wl = json.load(f)
            self.assertEqual(wl.get("UseChunkFiles"), "true")
            self.assertEqual(wl.get("DirectSites"), ["geosite:private", "geosite:whitelist"])
            self.assertEqual(wl.get("DirectIp"), ["geoip:private", "geoip:whitelist"])

            js_path = os.path.join(BASE_DIR, client, "JSONSUB.JSON")
            with open(js_path, "r", encoding="utf-8") as f:
                js = json.load(f)
            self.assertEqual(js.get("UseChunkFiles"), "false")
            self.assertEqual(js.get("DirectSites"), [])
            self.assertEqual(js.get("ProxySites"), [])
            self.assertEqual(js.get("BlockSites"), [])

            rel_path = os.path.join(BASE_DIR, "RELOCANT", f"{client}.JSON")
            with open(rel_path, "r", encoding="utf-8") as f:
                rel = json.load(f)
            self.assertNotIn("geoip:whitelist", rel.get("ProxyIp", []), f"Duplicate geoip:whitelist in {rel_path}")
            self.assertIn("geoip:direct", rel.get("ProxyIp", []), f"Missing geoip:direct in {rel_path}")

        sr_wl_path = os.path.join(BASE_DIR, "SHADOWROCKET", "WHITELIST.CONF")
        with open(sr_wl_path, "r", encoding="utf-8") as f:
            sr_wl = f.read()
        self.assertNotIn("apple.list,DIRECT", sr_wl, "WHITELIST.CONF must not route Apple DIRECT during UAV blackouts")
        for redundant in ("category-geoblock-ru.list", "google-play.list", "youtube.list", "discord.list", "discord-ips.list"):
            self.assertNotIn(redundant, sr_wl, f"Redundant PROXY rule-set {redundant} bloats iPhone RAM in WHITELIST.CONF")

    def test_anti_vpn_and_domain_hygiene_guardrails(self):
        """Ensure false positives are gone, vivox/lava are protected, and key non-.ru RU domains are covered."""
        from scripts.update_geoblock import EXPLICIT_PROXY_OVERRIDES, PROTECTED_TLDS, BARE_PROTECTED_SUFFIXES

        for suffix in (".by", ".kz", ".moscow", ".tatar", ".yandex", ".vk", ".sber"):
            self.assertIn(suffix, PROTECTED_TLDS)
        self.assertNotIn("lava.ru", EXPLICIT_PROXY_OVERRIDES)
        self.assertNotIn("vivox.com", EXPLICIT_PROXY_OVERRIDES)
        self.assertIn("vivox.com", BARE_PROTECTED_SUFFIXES)

        with open(os.path.join(BASE_DIR, "data", "whitelist"), "r", encoding="utf-8") as f:
            wl_lines = {line.strip() for line in f if line.strip() and not line.startswith("#")}
        self.assertNotIn("domain:t2.com", wl_lines, "US Rackspace domain:t2.com must stay out of data/whitelist")

        with open(os.path.join(BASE_DIR, "data", "category-geoblock-ru"), "r", encoding="utf-8") as f:
            gb_lines = {line.strip() for line in f if line.strip() and not line.startswith("#")}
        self.assertNotIn("domain:lava.ru", gb_lines)
        self.assertNotIn("domain:vivox.com", gb_lines)
        self.assertFalse(
            any(line == "domain:appsflyersdk.com" or line.endswith(".appsflyersdk.com") for line in gb_lines),
            "appsflyersdk.com telemetry must stay out of data/category-geoblock-ru",
        )

        with open(os.path.join(BASE_DIR, "data", "category-ads"), "r", encoding="utf-8") as f:
            ads_lines = {line.strip() for line in f if line.strip() and not line.startswith("#")}
        self.assertIn("domain:appsflyersdk.com", ads_lines)
        self.assertIn("domain:mytopf.com", ads_lines)

        with open(os.path.join(BASE_DIR, "data", "category-ru"), "r", encoding="utf-8") as f:
            ru_lines = {line.strip() for line in f if line.strip() and not line.startswith("#")}
        for dom in (
            "ya.cc", "ozon.tech", "wildberries.tech", "wb.tech", "cian.tech", "stormwall.pro",
            "dzen.com", "rutube.tv", "mts.digital", "avito.io", "rzd.com", "cdek.com",
            "bi.zone", "tpay.me", "sber.cloud", "rustore.app", "gosuslugi.app",
            "yandex.cloud", "yandexcloud.net", "ddos-guard.net", "qrator.net", "ngenix.net",
            "sberbank.online", "vk.video", "okkoapi.tv", "amediateka.tech", "flowwow.com",
            "yadi.sk", "yadisk.cc", "yandex.taxi", "vkcs.cloud", "bizmrg.com",
            "rustore.team", "gazprombank.com", "robokassa.com", "variti.io", "stormwall.network",
            "fcm-xmpp.googleapis.com", "nspk.com", "wbwh.tech", "sber.pro", "sberauto.com",
            "kinopoisk.net", "band.link", "vitrina.tv", "samokat.tech", "dodostatic.net",
            "ozonru.com", "2gis.biz", "2gis.io", "drweb.com", "ok.games",
            "yndx.net", "rbsgate.com", "rbsuat.com", "cdn-vk.net", "ivicdn.tv",
            "koshelek.app", "spasibo.digital", "flowwow-images.com", "restream-media.net",
            "mts-ws.net", "yclients.com", "boosty.to", "wibes.com", "selectel.io",
            "beget.cloud", "t1.cloud", "tildacdn.net",
        ):
            self.assertIn(f"domain:{dom}", ru_lines, f"Missing domain:{dom} in data/category-ru")
        for parked in (
            "sbrf.com", "avito.net", "ozoncloud.com", "gosuslugi.org", "mos.city",
            "joyreactor.cc", "tilda.ws", "x5.com", "comss.one", "funpay.com",
        ):
            self.assertNotIn(f"domain:{parked}", ru_lines, f"Parked/risky domain:{parked} must stay out of data/category-ru")

        with open(os.path.join(BASE_DIR, "geoip", "CUSTOM-FIX-ADD.txt"), "r", encoding="utf-8") as f:
            fix_lines = {line.strip() for line in f if line.strip() and not line.startswith("#")}
        self.assertIn("109.238.90.239/32", fix_lines)
        self.assertIn("185.178.208.73/32", fix_lines)

    def test_incy_ru_apps_sync(self):
        """Only the approved section may bypass the Android tunnel."""
        import yaml

        src_path = os.path.join(BASE_DIR, "MIHOMO", "ru-apps.yaml")
        dst_path = os.path.join(BASE_DIR, "INCY", "ru-apps.txt")
        tpl_path = os.path.join(BASE_DIR, "MIHOMO", "template_remnawave.yaml")
        self.assertTrue(os.path.isfile(dst_path), "INCY/ru-apps.txt must exist")

        from scripts.sync_ru_apps import parse_policy
        with open(src_path, "r", encoding="utf-8") as f:
            _, expected = parse_policy(f.read())

        with open(dst_path, "r", encoding="utf-8") as f:
            raw = f.read()
        self.assertTrue(raw.strip(), "INCY/ru-apps.txt must not be empty")
        lines = raw.rstrip("\n").split("\n")
        for line in lines:
            self.assertTrue(line, "INCY/ru-apps.txt must not contain empty lines")
            self.assertFalse(line.startswith("#"), f"Comment found in INCY/ru-apps.txt: {line}")
            self.assertNotIn("PROCESS-NAME", line, f"PROCESS-NAME leaked into INCY/ru-apps.txt: {line}")
            self.assertFalse(any(ch.isspace() for ch in line), f"Whitespace found in INCY/ru-apps.txt: {line!r}")
        self.assertEqual(len(lines), len(set(lines)), "Duplicate package IDs found in INCY/ru-apps.txt")
        self.assertEqual(lines, expected, "INCY/ru-apps.txt must match the bypass section")

        with open(tpl_path, "r", encoding="utf-8") as f:
            tpl_raw = f.read()
        self.assertIn("# BEGIN: ru-apps", tpl_raw)
        self.assertIn("# END: ru-apps", tpl_raw)
        tpl_data = yaml.safe_load(tpl_raw) or {}
        self.assertEqual(
            (tpl_data.get("tun") or {}).get("exclude-package"),
            expected,
            "MIHOMO/template_remnawave.yaml tun.exclude-package must match the bypass section",
        )


if __name__ == "__main__":
    unittest.main()


