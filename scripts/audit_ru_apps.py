"""Compare public Android catalogs with the local policy. Never update routing files."""
import base64
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

import requests

from scripts.sync_ru_apps import PACKAGE, ROOT, parse_policy


CHAMI = "chami-vpn/chami-rules/HEAD"
# Pinned independently of the downloaded manifest: chami-vpn/chami-rules README.
PUBLIC_KEY = b"""-----BEGIN PUBLIC KEY-----
MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEaHX+bZZeOnRwoXHId5sjqmpWaiVx
v2tXlR4/IasPkAqkpI0JFIBhw/ur+5u15F3D9dKPa7zHgx4I4DuN+rRkmg==
-----END PUBLIC KEY-----
"""
SKIP = re.compile(
    r"^(?:android|com\.android|com\.google|com\.samsung\.android)\."
    r"|vpn|byedpi|wireguard|v2ray|proxy|browser|firefox|chrome|webview|torproject"
    r"|(?:^|\.)(?:demo|example|system|search|searchapp|searchplugin)(?:\.|$)",
    re.I,
)


def fetch(path):
    with requests.get(f"https://raw.githubusercontent.com/{path}", timeout=20,
                      stream=True, allow_redirects=False) as response:
        if response.status_code != 200:
            raise ValueError(f"{path}: HTTP {response.status_code}")
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > 1024 * 1024:
                raise ValueError(f"{path}: oversized catalog")
        return bytes(data)


def catalog(items):
    if not isinstance(items, list) or not 100 <= len(items) <= 10000:
        raise ValueError("Unexpected catalog size or format")
    if any(not isinstance(p, str) or len(p) > 255 or not PACKAGE.fullmatch(p) for p in items):
        raise ValueError("Invalid package name")
    if len(set(items)) != len(items):
        raise ValueError("Duplicate package")
    return set(items)


def chami_catalog():
    manifest = json.loads(fetch(f"{CHAMI}/manifest.json"))
    payload = base64.b64decode(manifest["payload"], validate=True)
    signature = base64.b64decode(manifest["signature"], validate=True)
    with tempfile.TemporaryDirectory() as tmp:
        key, sig = Path(tmp, "key.pem"), Path(tmp, "signature")
        key.write_bytes(PUBLIC_KEY)
        sig.write_bytes(signature)
        subprocess.run(["openssl", "dgst", "-sha256", "-verify", key, "-signature", sig],
                       input=payload, stdout=subprocess.DEVNULL, check=True, timeout=10)
    meta = json.loads(payload)
    version = meta["version"]
    if meta["format"] != "chami-routing-v1" or not isinstance(version, int) or version < 2026121303:
        raise ValueError("Unexpected ChaMi format or stale version")
    data = fetch(f"{CHAMI}/versions/{version}.tsv")
    if len(data) != meta["size"] or hashlib.sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError("ChaMi size or SHA-256 mismatch")
    packages = []
    for line in data.decode().splitlines():
        name, fingerprints = line.split("\t")
        if not re.fullmatch(r"[a-f0-9]{64}(?: [a-f0-9]{64})*", fingerprints):
            raise ValueError("Bad ChaMi certificate fingerprint")
        packages.append(name)
    if len(packages) != meta["packages"]:
        raise ValueError("ChaMi package count mismatch")
    return catalog(packages)


def candidates(local, sources):
    known = {p.lower() for p in local}
    rows = []
    for package in set.union(*sources.values()):
        if package.lower() in known or SKIP.search(package) or package in {"ru.max.messenger", "ru.fourpda.client"}:
            continue
        hits = [name for name, items in sources.items() if package in items]
        if len(hits) >= 2:
            rows.append((package, hits))
    return sorted(rows, key=lambda row: (-len(row[1]), row[0]))


def main():
    local, excluded = parse_policy((ROOT / "MIHOMO/ru-apps.yaml").read_text(encoding="utf-8"))
    sources = {
        "Lanakod": catalog(fetch("Lanakod/russian-android-apps/HEAD/apps/all.txt").decode().splitlines()),
        "sh1shd": catalog(json.loads(fetch("sh1shd/russia-apps-list/HEAD/data/apps.json"))["apps"]),
        "ChaMi": chami_catalog(),
    }
    rows = candidates(local, sources)
    print("## Android: проверка ru-apps")
    print(f"\nPROCESS-NAME: {len(local)}, полный обход: {len(excluded)}.")
    for name, items in sources.items():
        print(f"\n- {name}: {len(items)}, совпадений: {len(items.intersection(local))}")
    print(f"\n### На ручную проверку: {len(rows)}\n")
    print("Совпадение ID в двух каталогах не подтверждает издателя. Маршруты не изменены.\n")
    for package, hits in rows:
        print(f"- `{package}` — {', '.join(hits)}")


if __name__ == "__main__":
    main()
