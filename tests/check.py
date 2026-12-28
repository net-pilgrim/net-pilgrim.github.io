#!/usr/bin/env python3
"""Self-check for the net-pilgrim static presentation site and Markdown blog."""

import json
import sys
import tempfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_blog  # noqa: E402


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.anchors = []
        self.local_assets = []
        self.popovers = []
        self.has_theme_toggle = False
        self.canonical = None
        self.metas = {}
        self.json_ld = []
        self._in_json_ld = False
        self._json_buf = []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if "id" in attr:
            assert attr["id"] not in self.ids, f"Duplicate id: {attr['id']}"
            self.ids.add(attr["id"])
        if tag == "theme-toggle":
            self.has_theme_toggle = True
        if tag == "link" and attr.get("rel") == "canonical":
            self.canonical = attr.get("href")
        if tag == "meta":
            key = attr.get("name") or attr.get("property")
            if key:
                self.metas[key] = attr.get("content", "")
        if tag == "script" and attr.get("type") == "application/ld+json":
            self._in_json_ld = True
            self._json_buf = []
        if tag in ("link", "script", "img"):
            ref = attr.get("href") or attr.get("src") or ""
            if ref.startswith(("./", "../")):
                self.local_assets.append(ref)
        if tag == "a":
            self.anchors.append(attr)
        if "data-popover" in attr:
            self.popovers.append(attr["data-popover"])

    def handle_data(self, data):
        if self._in_json_ld:
            self._json_buf.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._in_json_ld:
            self._in_json_ld = False
            self.json_ld.append(json.loads("".join(self._json_buf)))


def check_page(path: Path) -> PageParser:
    parser = PageParser()
    parser.feed(path.read_text(encoding="utf-8"))
    assert parser.has_theme_toggle, f"{path}: missing <theme-toggle>"
    assert parser.canonical and parser.canonical.startswith("https://net-pilgrim.github.io/"), f"{path}: missing canonical"
    assert parser.metas.get("description"), f"{path}: missing meta description"
    assert parser.metas.get("og:image"), f"{path}: missing og:image"
    assert parser.metas.get("twitter:card") == "summary_large_image", f"{path}: missing twitter:card"
    assert parser.json_ld, f"{path}: missing JSON-LD structured data"

    for asset in parser.local_assets:
        resolved = (path.parent / asset.split("?", 1)[0]).resolve()
        assert resolved.is_file(), f"{path}: missing local asset {asset} -> {resolved}"

    for target in parser.popovers:
        assert target.startswith("#") and target[1:] in parser.ids, f"{path}: broken popover {target}"

    for a in parser.anchors:
        href = a.get("href", "")
        if href.startswith("#") and len(href) > 1:
            assert href[1:] in parser.ids, f"{path}: broken internal anchor {href}"
        if a.get("target") == "_blank":
            rel = set(a.get("rel", "").split())
            assert {"noopener", "noreferrer"}.issubset(rel), f"{path}: missing rel on {href}"
        if href.startswith(("./", "../")) and not href.endswith("#"):
            target_path = href.split("#", 1)[0]
            resolved = (path.parent / target_path).resolve()
            assert resolved.exists(), f"{path}: broken relative link {href} -> {resolved}"

    return parser


def check_markdown_parser():
    # XSS safety: raw HTML escaped and javascript: links neutered
    rendered = build_blog.render_markdown(
        "Hello <script>alert(1)</script> and [bad](javascript:alert(1)) and [ok](https://example.com)."
    )
    assert "<script>" not in rendered and "&lt;script&gt;" in rendered
    assert "javascript:" not in rendered and 'href="#"' in rendered
    assert 'href="https://example.com" target="_blank" rel="noopener noreferrer"' in rendered

    # Block elements: heading, code fence, table, blockquote, list
    sample = (
        "## Heading One\n\n"
        "> Quoted *note*\n\n"
        "- item `<code>`\n\n"
        "| A | B |\n| --- | --- |\n| 1 | 2 |\n\n"
        "```bash\necho hi\n```\n\n"
        "```mermaid\ngraph LR\n  A --> B\n```\n"
    )
    out = build_blog.render_markdown(sample)
    assert '<h2 id="heading-one">Heading One</h2>' in out
    assert "<blockquote><p>Quoted <em>note</em></p></blockquote>" in out
    assert "<ul><li>item <code>&lt;code&gt;</code></li></ul>" in out
    assert '<table class="prose-table">' in out
    assert '<pre><code class="language-bash">echo hi</code></pre>' in out
    assert '<pre class="mermaid">graph LR\n  A --&gt; B</pre>' in out

    # Frontmatter date drives post date & ordering (not filename)
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        (td / "z-older.md").write_text("---\ntitle: Older\ndate: 2025-01-10\nsummary: s\n---\nbody\n", encoding="utf-8")
        (td / "a-newer.md").write_text("---\ntitle: Newer\ndate: 2026-05-01\nsummary: s\n---\nbody\n", encoding="utf-8")
        loaded = build_blog.load_posts(td)
        assert [p.slug for p in loaded] == ["a-newer", "z-older"]
        assert [p.date for p in loaded] == ["2026-05-01", "2025-01-10"]

        (td / "bad.md").write_text("---\ntitle: Bad\ndate: not-a-date\nsummary: s\n---\nbody\n", encoding="utf-8")
        try:
            build_blog.load_posts(td)
            raise AssertionError("Expected ValueError for invalid frontmatter date")
        except ValueError:
            pass


def main():
    check_markdown_parser()
    posts = build_blog.build()
    assert posts, "Expected at least one blog post under blog/posts/*.md"

    site = ROOT / "_site"
    index_parser = check_page(site / "index.html")
    assert not index_parser.popovers, f"Unexpected nav popovers on index.html: {index_parser.popovers}"
    assert any(a.get("href") == "#projects" for a in index_parser.anchors), "Missing #projects nav link"
    assert any(a.get("href") == "./blog/" for a in index_parser.anchors), "Missing ./blog/ nav link"
    assert any(a.get("href") == "./team/" for a in index_parser.anchors), "Missing ./team/ nav link"

    expected_links = {
        "https://github.com/net-pilgrim/x-svelte",
        "https://github.com/net-pilgrim/x-svelte/releases/tag/v0.2.3",
        "https://github.com/net-pilgrim/win32-svelte",
        "https://github.com/net-pilgrim/micronaut-sip",
        "https://github.com/net-pilgrim/seagull",
        "https://github.com/orgs/net-pilgrim/packages?repo_name=micronaut-sip",
    }
    found = {a.get("href", "") for a in index_parser.anchors}
    missing = expected_links - found
    assert not missing, f"Missing expected repo links: {missing}"

    check_page(site / "team" / "index.html")
    team_html = (site / "team" / "index.html").read_text(encoding="utf-8")
    assert "Daniel Voina" in team_html and "Nicoleta Voina" in team_html

    check_page(site / "blog" / "index.html")
    enhanced_posts = 0
    for post in posts:
        post_parser = check_page(site / "blog" / post.slug / "index.html")
        if "../../scripts/blog-enhance.js" in post_parser.local_assets:
            enhanced_posts += 1
    assert enhanced_posts >= 1, "Expected at least one post loading blog-enhance.js"

    # SEO artifacts: robots.txt, sitemap.xml, blog/feed.xml
    robots = (site / "robots.txt").read_text(encoding="utf-8")
    assert "Sitemap: https://net-pilgrim.github.io/sitemap.xml" in robots

    sitemap_root = ET.fromstring((site / "sitemap.xml").read_text(encoding="utf-8"))
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = {el.text for el in sitemap_root.findall("sm:url/sm:loc", ns)}
    assert {
        "https://net-pilgrim.github.io/",
        "https://net-pilgrim.github.io/team/",
        "https://net-pilgrim.github.io/blog/",
    }.issubset(locs), f"Incomplete sitemap locs: {locs}"
    for post in posts:
        assert f"https://net-pilgrim.github.io/blog/{post.slug}/" in locs

    rss_root = ET.fromstring((site / "blog" / "feed.xml").read_text(encoding="utf-8"))
    assert len(rss_root.findall("channel/item")) == len(posts)

    css = (site / "styles" / "skeleton-ng.css").read_text(encoding="utf-8")
    for token in ("--bg:", "--surface:", "--text:", "--muted:", "--border:", "--accent:", "--mono:"):
        assert token in css, f"Missing skeleton-ng token: {token}"

    print(
        f"OK: root + blog index + {len(posts)} post page(s) built and verified "
        f"({len(index_parser.local_assets)} root assets, markdown parser checked)."
    )


if __name__ == "__main__":
    main()
