#!/usr/bin/env python3
"""Minimal self-check for the net-pilgrim static presentation site."""

from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"


class SiteParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.anchors = []
        self.local_assets = []
        self.popovers = []
        self.has_theme_toggle = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if "id" in attr:
            assert attr["id"] not in self.ids, f"Duplicate id: {attr['id']}"
            self.ids.add(attr["id"])
        if tag == "theme-toggle":
            self.has_theme_toggle = True
        if tag in ("link", "script", "img"):
            ref = attr.get("href") or attr.get("src") or ""
            if ref.startswith("./"):
                self.local_assets.append(ref)
        if tag == "a":
            self.anchors.append(attr)
        if "data-popover" in attr:
            self.popovers.append(attr["data-popover"])


def main():
    html = INDEX.read_text(encoding="utf-8")
    parser = SiteParser()
    parser.feed(html)

    assert parser.has_theme_toggle, "Missing <theme-toggle> element"
    assert "./styles/skeleton-ng.css" in parser.local_assets, "Missing skeleton-ng.css"
    assert "./scripts/theme-toggle.js" in parser.local_assets, "Missing theme-toggle.js"

    for asset in parser.local_assets:
        path = (ROOT / asset).resolve()
        assert path.is_file(), f"Missing local asset: {asset}"

    for target in parser.popovers:
        assert target.startswith("#") and target[1:] in parser.ids, f"Broken popover target: {target}"

    expected_repos = {
        "https://github.com/net-pilgrim/x-svelte",
        "https://github.com/net-pilgrim/x-svelte/releases/tag/v0.2.3",
        "https://github.com/net-pilgrim/win32-svelte",
        "https://github.com/net-pilgrim/micronaut-sip",
        "https://github.com/net-pilgrim/seagull",
        "https://github.com/orgs/net-pilgrim/packages",
    }
    found_hrefs = set()

    for a in parser.anchors:
        href = a.get("href", "")
        found_hrefs.add(href)
        if href.startswith("#") and len(href) > 1:
            assert href[1:] in parser.ids, f"Broken internal anchor: {href}"
        if a.get("target") == "_blank":
            rel = set(a.get("rel", "").split())
            assert {"noopener", "noreferrer"}.issubset(rel), f"Missing rel on external link: {href}"

    missing = expected_repos - found_hrefs
    assert not missing, f"Missing expected repo links: {missing}"

    css = (ROOT / "styles/skeleton-ng.css").read_text(encoding="utf-8")
    for token in ("--bg:", "--surface:", "--text:", "--muted:", "--border:", "--accent:", "--mono:"):
        assert token in css, f"Missing skeleton-ng token: {token}"

    print(
        f"OK: {len(parser.ids)} ids, {len(parser.local_assets)} local assets, "
        f"{len(parser.anchors)} links, {len(parser.popovers)} popovers verified."
    )


if __name__ == "__main__":
    main()
