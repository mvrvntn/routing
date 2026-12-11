#!/usr/bin/env python3
"""Merge a downloaded Telegram CIDR list into the persistent geoip source."""

import argparse
import ipaddress
import tempfile
from pathlib import Path


def parse_cidrs(text: str) -> list[str]:
    cidrs = []
    for line in text.splitlines():
        value = line.split("#", 1)[0].strip()
        if not value:
            continue
        if "/" not in value:
            raise ValueError(f"Expected CIDR: {value!r}")
        net = ipaddress.ip_network(value)
        if not (net.network_address.is_global and net.broadcast_address.is_global):
            raise ValueError(f"Non-public network: {value!r}")
        cidrs.append(str(net))
    if not cidrs:
        raise ValueError("Empty Telegram CIDR list")
    return list(dict.fromkeys(cidrs))


def merge_cidrs(source: Path, downloaded: Path) -> int:
    original = source.read_text(encoding="utf-8")
    existing = set(parse_cidrs(original))
    additions = [
        cidr for cidr in parse_cidrs(downloaded.read_text(encoding="utf-8"))
        if cidr not in existing
    ]
    if not additions:
        return 0

    # Validate everything before atomically replacing the last good source.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n",
            dir=source.parent, delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(original.rstrip("\n") + "\n" + "\n".join(additions) + "\n")
        temporary.replace(source)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(additions)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("downloaded", type=Path)
    args = parser.parse_args()
    try:
        added = merge_cidrs(args.source, args.downloaded)
    except (OSError, UnicodeError, ValueError) as error:
        parser.exit(1, f"Telegram source unchanged: {error}\n")
    print(f"Telegram: added {added} CIDRs")


if __name__ == "__main__":
    main()
