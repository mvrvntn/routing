"""Synchronize Android exclusions from the reviewed part of the Mihomo provider."""
import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
MARKER = "  # PROCESS-ONLY"


def parse_policy(text):
    lines = text.splitlines()
    if lines.count(MARKER) != 1:
        raise ValueError("Expected one PROCESS-ONLY boundary in MIHOMO/ru-apps.yaml")
    rules = yaml.safe_load(text)["payload"]
    excluded = yaml.safe_load("\n".join(lines[:lines.index(MARKER)]))["payload"]
    if not excluded or rules[:len(excluded)] != excluded:
        raise ValueError("Invalid Android bypass section")
    packages = []
    for rule in rules:
        kind, _, package = rule.partition(",")
        if kind != "PROCESS-NAME" or not PACKAGE.fullmatch(package):
            raise ValueError(f"Invalid Android rule: {rule!r}")
        packages.append(package)
    if len(set(packages)) != len(packages):
        raise ValueError("Duplicate Android package")
    return packages, packages[:len(excluded)]


def sync(root):
    _, packages = parse_policy((root / "MIHOMO/ru-apps.yaml").read_text(encoding="utf-8"))
    template = root / "MIHOMO/template_remnawave.yaml"
    lines = template.read_bytes().decode("utf-8").splitlines(keepends=True)
    begin, = [i for i, line in enumerate(lines) if line.rstrip() == "    # BEGIN: ru-apps (synced from MIHOMO/ru-apps.yaml)"]
    end, = [i for i, line in enumerate(lines) if line.rstrip() == "    # END: ru-apps"]
    if end <= begin:
        raise ValueError("Invalid ru-apps marker order")
    newline = "\r\n" if lines[begin].endswith("\r\n") else "\n"
    lines[begin + 1:end] = [f"    - {pkg}{newline}" for pkg in packages]
    updated = "".join(lines)
    if yaml.safe_load(updated)["tun"]["exclude-package"] != packages:
        raise ValueError("Unexpected tun.exclude-package outside the generated block")
    template.write_bytes(updated.encode("utf-8"))
    (root / "INCY/ru-apps.txt").write_text("\n".join(packages) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sync(ROOT)
