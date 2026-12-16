#!/usr/bin/env python3
"""Verify the adult-only parent interest waitlist page, form fields, and call-site links."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
from pathlib import Path
import sys


EXPECTED_ACTION = "https://formspree.io/f/xkogdvbl"
EXPECTED_AGE_BANDS = {"13-15", "16-17"}
FORBIDDEN_FIELD_TOKENS = (
    "teen_name",
    "teen-name",
    "child_name",
    "child-name",
    "athlete_name",
    "athlete-name",
    "teen_email",
    "teen-email",
    "child_email",
    "child-email",
    "school",
    "photo",
    "avatar",
    "birthday",
    "birthdate",
    "dob",
)


class ParentPageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.forms: list[dict[str, object]] = []
        self._current_form: dict[str, object] | None = None
        self._current_select: dict[str, object] | None = None
        self.all_controls: list[dict[str, object]] = []
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
        tag = tag.lower()

        if tag == "a" and "href" in attr_map:
            self.links.append(attr_map["href"])

        if tag == "form":
            self._current_form = {
                "attrs": attr_map,
                "controls": [],
            }
            self.forms.append(self._current_form)
            return

        if tag in ("input", "select", "textarea"):
            control: dict[str, object] = {
                "tag": tag,
                "attrs": attr_map,
                "in_form": self._current_form is not None,
                "options": [],
            }
            self.all_controls.append(control)
            if self._current_form is not None:
                controls = self._current_form["controls"]
                assert isinstance(controls, list)
                controls.append(control)
            if tag == "select":
                self._current_select = control
            return

        if tag == "option" and self._current_select is not None:
            options = self._current_select["options"]
            assert isinstance(options, list)
            options.append(attr_map.get("value", ""))

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "select":
            self._current_select = None
        elif tag == "form":
            self._current_form = None


class HomepageLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_footer = False
        self.footer_links: list[str] = []
        self.body_links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "footer":
            self._in_footer = True
            return
        if tag == "a":
            attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
            href = attr_map.get("href", "")
            if self._in_footer:
                self.footer_links.append(href)
            else:
                self.body_links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "footer":
            self._in_footer = False


def check_source(root: Path) -> list[str]:
    failures: list[str] = []
    parents_path = root / "parents.html"
    index_path = root / "index.html"

    if not parents_path.is_file():
        return ["parents.html does not exist"]
    if not index_path.is_file():
        return ["index.html does not exist"]

    parents_html = parents_path.read_text(encoding="utf-8")
    parser = ParentPageParser()
    parser.feed(parents_html)

    # 1. Exactly one form on the page
    if len(parser.forms) != 1:
        failures.append(f"parents.html: expected exactly 1 <form>, found {len(parser.forms)}")
        return failures

    form = parser.forms[0]
    form_attrs = form["attrs"]
    assert isinstance(form_attrs, dict)
    if form_attrs.get("method", "").upper() != "POST":
        failures.append(f"parents.html: form method must be POST, got {form_attrs.get('method')!r}")
    if form_attrs.get("action") != EXPECTED_ACTION:
        failures.append(
            f"parents.html: form action must reuse existing Formspree endpoint {EXPECTED_ACTION!r}, "
            f"got {form_attrs.get('action')!r}"
        )

    # 2. Strict control-count and allowlist check across the ENTIRE page
    controls = parser.all_controls
    if len(controls) != 3:
        failures.append(
            f"parents.html: expected exactly 3 form controls (parent email, age band, adult checkbox) "
            f"with no other input/select/textarea fields; found {len(controls)}"
        )

    for control in controls:
        if not control["in_form"]:
            failures.append(f"parents.html: found stray {control['tag']} outside <form>")
        attrs = control["attrs"]
        assert isinstance(attrs, dict)
        joined = " ".join(
            f"{attrs.get(k, '')}" for k in ("name", "id", "placeholder", "aria-label")
        ).casefold()
        for token in FORBIDDEN_FIELD_TOKENS:
            if token in joined:
                failures.append(f"parents.html: forbidden field token {token!r} found in {control}")

    email_controls = [
        c for c in controls
        if c["tag"] == "input" and isinstance(c["attrs"], dict) and c["attrs"].get("type") == "email"
    ]
    select_controls = [c for c in controls if c["tag"] == "select"]
    checkbox_controls = [
        c for c in controls
        if c["tag"] == "input" and isinstance(c["attrs"], dict) and c["attrs"].get("type") == "checkbox"
    ]
    other_controls = [
        c for c in controls
        if c not in email_controls and c not in select_controls and c not in checkbox_controls
    ]

    if other_controls:
        failures.append(f"parents.html: unexpected extra form controls found: {other_controls}")
    if len(email_controls) != 1:
        failures.append(f"parents.html: expected exactly 1 email input, found {len(email_controls)}")
    else:
        attrs = email_controls[0]["attrs"]
        assert isinstance(attrs, dict)
        if "required" not in attrs:
            failures.append("parents.html: parent email input must be required")
        if attrs.get("name") != "email":
            failures.append(f"parents.html: parent email input name must be 'email', got {attrs.get('name')!r}")

    if len(select_controls) != 1:
        failures.append(f"parents.html: expected exactly 1 age-band select, found {len(select_controls)}")
    else:
        attrs = select_controls[0]["attrs"]
        options = select_controls[0]["options"]
        assert isinstance(attrs, dict) and isinstance(options, list)
        if "required" not in attrs:
            failures.append("parents.html: age-band select must be required")
        non_empty_options = {opt for opt in options if opt != ""}
        if non_empty_options != EXPECTED_AGE_BANDS:
            failures.append(
                f"parents.html: age-band options must be exactly {sorted(EXPECTED_AGE_BANDS)}, "
                f"got {sorted(non_empty_options)}"
            )

    if len(checkbox_controls) != 1:
        failures.append(
            f"parents.html: expected exactly 1 adult confirmation checkbox, found {len(checkbox_controls)}"
        )
    else:
        attrs = checkbox_controls[0]["attrs"]
        assert isinstance(attrs, dict)
        if "required" not in attrs:
            failures.append("parents.html: adult confirmation checkbox must be required")

    # 3. Required wording and guardrails
    lowered = parents_html.casefold()
    required_phrases = (
        "adults only",
        "18 and over today",
        "no date is promised",
        "13 to 15",
        "16 to 17",
        "no teen name",
        "no teen email",
        "no school",
        "no photo",
        "not medical advice",
        "metron health ai, inc.",
    )
    for phrase in required_phrases:
        if phrase not in lowered:
            failures.append(f"parents.html: missing required phrase {phrase!r}")

    # 4. Internal links on parents.html must resolve to real files
    for href in parser.links:
        if href.startswith("/") and not href.startswith("//"):
            rel = href.lstrip("/").split("#", 1)[0].split("?", 1)[0]
            target = root / ("index.html" if rel == "" else rel)
            if not target.exists():
                failures.append(f"parents.html: broken internal link {href!r} -> {target}")

    # 5. Call-site checks: linked from BOTH home page body and site footer
    index_parser = HomepageLinkParser()
    index_parser.feed(index_path.read_text(encoding="utf-8"))
    if "/parents.html" not in index_parser.footer_links:
        failures.append("index.html: missing /parents.html link in <footer>")
    if "/parents.html" not in index_parser.body_links:
        failures.append("index.html: missing /parents.html link in home page body")

    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=Path("."))
    args = parser.parse_args()

    failures = check_source(args.source_root.resolve())
    for failure in failures:
        print(f"ERROR: {failure}", file=sys.stderr)
    if failures:
        print(f"Parent waitlist check failed with {len(failures)} finding(s).", file=sys.stderr)
        return 1
    print("Parent waitlist check passed (3 form controls verified, 0 extra inputs, call sites verified).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
