#!/usr/bin/env python3
"""Check legal source files or the deployed metron.live legal URLs."""

from __future__ import annotations

import argparse
import html
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ENTITY = "Metron Health AI, Inc."
EFFECTIVE_DATE = "December 10, 2026"
PUBLIC_REQUIREMENTS = {
    "/terms": (
        "18 years old",
        "renews automatically",
        "Cancel through Apple",
        "Apple reviews refund requests",
        "You were not charged",
        "90 days of Founding Member access",
        "renews at USD 79.99 per year",
        "Deterministic Metron rules",
        "assume the risks",
        ENTITY,
        EFFECTIVE_DATE,
    ),
    "/privacy": (
        "2.3 Arete AI chat data",
        "3.1 Text messages",
        "Msg & data rates may apply",
        "STOP",
        "HELP",
        "Mobile carriers are not liable",
        "Data retention",
        "Anthropic",
        "Cartesia",
        "separate embedding provider",
        "age 18 and older",
        ENTITY,
        EFFECTIVE_DATE,
    ),
    "/health-data-privacy": (
        "Consumer Health Data Privacy Policy",
        "Retention and deletion",
        "Anthropic",
        "Cartesia",
        ENTITY,
        EFFECTIVE_DATE,
    ),
}
INTERNAL_PATHS = ("/CLAUDE.md", "/METRON_VISION.md", "/copy.md")


def _get(url: str) -> tuple[int, str]:
    request = Request(url, headers={"User-Agent": "Metron legal deployment check/1.0"})
    try:
        with urlopen(request, timeout=20) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def check_live(base_url: str) -> list[str]:
    failures: list[str] = []
    base = base_url.rstrip("/")
    for path, phrases in PUBLIC_REQUIREMENTS.items():
        try:
            status, body = _get(base + path)
        except URLError as exc:
            failures.append(f"{path}: request failed: {exc}")
            continue
        if status != 200:
            failures.append(f"{path}: expected 200, received {status}")
            continue
        decoded_body = html.unescape(body)
        for phrase in phrases:
            if phrase.casefold() not in decoded_body.casefold():
                failures.append(f"{path}: missing {phrase!r}")
    for path in INTERNAL_PATHS:
        try:
            status, _ = _get(base + path)
        except URLError as exc:
            failures.append(f"{path}: request failed: {exc}")
            continue
        if status != 404:
            failures.append(f"{path}: expected 404, received {status}")
    return failures


def check_source(root: Path) -> list[str]:
    failures: list[str] = []
    source_paths = {
        "/terms": root / "terms.html",
        "/privacy": root / "privacy.html",
        "/health-data-privacy": root / "health-data-privacy.html",
    }
    for path, phrases in PUBLIC_REQUIREMENTS.items():
        body = html.unescape(source_paths[path].read_text(encoding="utf-8"))
        for phrase in phrases:
            if phrase.casefold() not in body.casefold():
                failures.append(f"{source_paths[path]}: missing {phrase!r}")

    homepage = (root / "index.html").read_text(encoding="utf-8")
    privacy_html = source_paths["/privacy"].read_text(encoding="utf-8")
    if 'href="/health-data-privacy.html"' not in homepage:
        failures.append("index.html: missing Consumer Health Data Privacy link")
    if 'href="/privacy.html#text-messages"' not in homepage:
        failures.append("index.html: missing Text messages privacy section link")
    if 'id="text-messages"' not in privacy_html:
        failures.append("privacy.html: missing #text-messages anchor")
    if any(dash in privacy_html for dash in ("—", "&mdash;", "&#8212;")):
        failures.append("privacy.html: contains forbidden em dash")
    if 'href="/privacy.html"' not in source_paths["/terms"].read_text(encoding="utf-8"):
        failures.append("terms.html: missing public Privacy Policy link")
    if 'href="/health-data-privacy.html"' not in privacy_html:
        failures.append("privacy.html: missing public Consumer Health Data Privacy link")

    config = (root / "_config.yml").read_text(encoding="utf-8")
    netlify = (root / "netlify.toml").read_text(encoding="utf-8")
    for name in ("CLAUDE.md", "METRON_VISION.md", "copy.md"):
        if f"  - {name}" not in config:
            failures.append(f"_config.yml: {name} is not excluded")
        if f'from = "/{name}"' not in netlify:
            failures.append(f"netlify.toml: {name} has no 404 redirect")

    entity_pattern = re.compile(
        r"\bMetron(?: Health(?: AI)?)?, (?:Inc\.|LLC)"
    )
    names: set[str] = set()
    skipped = {"node_modules", "dist", "test-results", ".git"}
    for path in root.rglob("*"):
        if not path.is_file() or any(part in skipped for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        names.update(entity_pattern.findall(text))
    if names != {ENTITY}:
        failures.append(f"repository entity names must be exactly {{{ENTITY!r}}}; found {sorted(names)}")

    forbidden = ("at least 13 years", "under the age of 13", "Apple will refund")
    for path in source_paths.values():
        text = path.read_text(encoding="utf-8")
        for phrase in forbidden:
            if phrase.casefold() in text.casefold():
                failures.append(f"{path}: forbidden stale phrase {phrase!r}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source-root", type=Path)
    mode.add_argument("--base-url")
    args = parser.parse_args()

    failures = (
        check_source(args.source_root.resolve())
        if args.source_root
        else check_live(args.base_url)
    )
    for failure in failures:
        print(f"ERROR: {failure}", file=sys.stderr)
    if failures:
        print(f"Legal site check failed with {len(failures)} finding(s).", file=sys.stderr)
        return 1
    print("Legal site check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
