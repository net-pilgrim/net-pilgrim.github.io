#!/usr/bin/env python3
"""Zero-dependency static site + Markdown blog builder for net-pilgrim.github.io.

Reads Markdown articles with YAML-like frontmatter from blog/posts/*.md and
builds the complete publishable site into _site/ (copying root static assets).
"""

from __future__ import annotations

import html
import json
import math
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT / "blog" / "posts"
OUT_DIR = ROOT / "_site"
SITE_URL = "https://net-pilgrim.github.io"
OG_IMAGE = f"{SITE_URL}/assets/bg-athos.jpg"

SAFE_URL_RE = re.compile(r"^(https?://|mailto:|/|\./|\.\./|#)", re.I)


@dataclass
class Post:
    slug: str
    title: str
    date: str
    summary: str
    tags: list[str]
    body_md: str
    body_html: str
    reading_minutes: int


def parse_frontmatter(text: str, source: Path) -> tuple[dict[str, str], str]:
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        raise ValueError(f"{source}: missing opening '---' frontmatter")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError(f"{source}: missing closing '---' frontmatter")
    meta: dict[str, str] = {}
    for line in text[4:end].splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"{source}: invalid frontmatter line: {line!r}")
        key, val = line.split(":", 1)
        meta[key.strip().lower()] = val.strip().strip('"').strip("'")
    body = text[end + 5 :].lstrip("\n")
    return meta, body


def safe_url(url: str) -> str:
    url = url.strip()
    if SAFE_URL_RE.match(url):
        return html.escape(url, quote=True)
    return "#"


def render_inline(text: str) -> str:
    # Preserve inline code spans first so markdown syntax inside them is untouched.
    tokens: list[str] = []

    def stash(fragment: str) -> str:
        idx = len(tokens)
        tokens.append(fragment)
        return f"\x00{idx}\x00"

    def code_repl(m: re.Match[str]) -> str:
        return stash(f"<code>{html.escape(m.group(1))}</code>")

    s = re.sub(r"`([^`]+)`", code_repl, text)
    s = html.escape(s)

    # Images ![alt](src)
    def img_repl(m: re.Match[str]) -> str:
        alt = m.group(1)
        src = safe_url(html.unescape(m.group(2)))
        return stash(f'<img src="{src}" alt="{alt}" />')

    s = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", img_repl, s)

    # Links [label](href)
    def link_repl(m: re.Match[str]) -> str:
        label = m.group(1)
        raw_href = html.unescape(m.group(2))
        href = safe_url(raw_href)
        ext = ' target="_blank" rel="noopener noreferrer"' if raw_href.startswith(("http://", "https://")) else ""
        return stash(f'<a href="{href}"{ext}>{label}</a>')

    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link_repl, s)

    # Strong and emphasis
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)

    for idx, frag in enumerate(tokens):
        s = s.replace(f"\x00{idx}\x00", frag)
    return s


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "section"


def split_table_row(line: str) -> list[str]:
    stripped = line.strip().strip("|")
    return [cell.strip() for cell in stripped.split("|")]


def is_table_sep(line: str) -> bool:
    cells = split_table_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def render_markdown(md: str) -> str:
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    used_ids: set[str] = set()
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = re.sub(r"[^a-zA-Z0-9_+-]", "", stripped[3:].strip())
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing fence
            raw_code = "\n".join(code_lines)
            if lang.lower() == "mermaid":
                out.append(f'<pre class="mermaid">{html.escape(raw_code)}</pre>')
            else:
                cls = f' class="language-{lang}"' if lang else ""
                out.append(f"<pre><code{cls}>{html.escape(raw_code)}</code></pre>")
            continue

        # Horizontal rule
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            out.append("<hr />")
            i += 1
            continue

        # ATX heading
        hm = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if hm:
            level = len(hm.group(1))
            raw = hm.group(2).strip()
            base_id = slugify(raw)
            hid = base_id
            suffix = 2
            while hid in used_ids:
                hid = f"{base_id}-{suffix}"
                suffix += 1
            used_ids.add(hid)
            out.append(f'<h{level} id="{hid}">{render_inline(raw)}</h{level}>')
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            inner = render_markdown("\n".join(q_lines))
            out.append(f"<blockquote>{inner}</blockquote>")
            continue

        # Pipe table
        if "|" in stripped and i + 1 < n and is_table_sep(lines[i + 1]):
            headers = split_table_row(stripped)
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(split_table_row(lines[i]))
                i += 1
            thead = "".join(f"<th>{render_inline(h)}</th>" for h in headers)
            tbody_rows = []
            for row in rows:
                padded = row + [""] * max(0, len(headers) - len(row))
                tds = "".join(f"<td>{render_inline(c)}</td>" for c in padded[: len(headers)])
                tbody_rows.append(f"<tr>{tds}</tr>")
            out.append(
                '<div class="table-wrap"><table class="prose-table">'
                f"<thead><tr>{thead}</tr></thead>"
                f"<tbody>{''.join(tbody_rows)}</tbody>"
                "</table></div>"
            )
            continue

        # Unordered list
        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-*]\s+", "", lines[i].strip()))
                i += 1
            lis = "".join(f"<li>{render_inline(item)}</li>" for item in items)
            out.append(f"<ul>{lis}</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            lis = "".join(f"<li>{render_inline(item)}</li>" for item in items)
            out.append(f"<ol>{lis}</ol>")
            continue

        # Paragraph
        p_lines: list[str] = []
        while i < n:
            cur = lines[i].strip()
            if (
                not cur
                or cur.startswith(("```", ">", "#"))
                or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", cur)
                or re.match(r"^[-*]\s+", cur)
                or re.match(r"^\d+\.\s+", cur)
                or ("|" in cur and i + 1 < n and is_table_sep(lines[i + 1]))
            ):
                break
            p_lines.append(cur)
            i += 1
        out.append(f"<p>{render_inline(' '.join(p_lines))}</p>")

    return "\n".join(out)


def page_shell(
    *,
    title: str,
    description: str,
    canonical: str,
    prefix: str,
    body: str,
    og_type: str = "website",
    extra_head: str = "",
    json_ld: dict | None = None,
    extra_scripts: str = "",
) -> str:
    ld_block = ""
    if json_ld is not None:
        safe_json = json.dumps(json_ld, ensure_ascii=False).replace("</", "<\\/")
        ld_block = f'\n    <script type="application/ld+json">{safe_json}</script>'

    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{html.escape(title)}</title>
    <meta name="description" content="{html.escape(description, quote=True)}" />
    <meta name="robots" content="index, follow" />
    <link rel="canonical" href="{html.escape(canonical, quote=True)}" />
    <link rel="alternate" type="application/rss+xml" title="net-pilgrim Blog" href="{SITE_URL}/blog/feed.xml" />
    <meta property="og:site_name" content="net-pilgrim" />
    <meta property="og:locale" content="en_US" />
    <meta property="og:title" content="{html.escape(title, quote=True)}" />
    <meta property="og:description" content="{html.escape(description, quote=True)}" />
    <meta property="og:type" content="{html.escape(og_type, quote=True)}" />
    <meta property="og:url" content="{html.escape(canonical, quote=True)}" />
    <meta property="og:image" content="{OG_IMAGE}" />
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:title" content="{html.escape(title, quote=True)}" />
    <meta name="twitter:description" content="{html.escape(description, quote=True)}" />
    <meta name="twitter:image" content="{OG_IMAGE}" />{extra_head}{ld_block}
    <link rel="icon" type="image/svg+xml" href="{prefix}favicon.svg" />
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link
      href="https://fonts.googleapis.com/css2?family=Raleway:wght@300;400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap"
      rel="stylesheet"
    />
    <link rel="stylesheet" href="{prefix}styles/skeleton-ng.css" />
    <link rel="stylesheet" href="{prefix}styles/site.css" />
  </head>
  <body>
    <a class="skip-link" href="#main">Skip to content</a>
    <theme-toggle></theme-toggle>

    <main id="main" class="wrap">
{body}
      <footer class="site-footer">
        <p>© 2026 <a href="https://github.com/net-pilgrim" target="_blank" rel="noopener noreferrer">net-pilgrim</a></p>
        <p>
          Built with
          <a href="https://github.com/dvoina/skeleton-ng" target="_blank" rel="noopener noreferrer">skeleton-ng</a>
        </p>
      </footer>
    </main>

    <script type="module" src="{prefix}scripts/theme-toggle.js"></script>{extra_scripts}
  </body>
</html>
"""


def render_nav(prefix: str) -> str:
    return f"""      <div class="navbar-spacer"></div>
      <nav class="navbar" aria-label="Primary">
        <ul class="navbar-list">
          <li class="navbar-item"><a class="navbar-link" href="{prefix}">Overview</a></li>
          <li class="navbar-item"><a class="navbar-link" href="{prefix}#about">About</a></li>
          <li class="navbar-item"><a class="navbar-link" href="{prefix}#projects">Projects</a></li>
          <li class="navbar-item"><a class="navbar-link" href="{prefix}#focus">Focus</a></li>
          <li class="navbar-item"><a class="navbar-link" href="{prefix}#clients">Clients</a></li>
          <li class="navbar-item"><a class="navbar-link" href="{prefix}#ai-policy">AI policy</a></li>
          <li class="navbar-item"><a class="navbar-link" href="{prefix}#contact">Contact</a></li>
          <li class="navbar-item"><a class="navbar-link navbar-link--active" href="{prefix}blog/" aria-current="page">Blog</a></li>
          <li class="navbar-item"><a class="navbar-link" href="{prefix}team/">Team</a></li>
        </ul>
      </nav>"""


def render_blog_index(posts: list[Post]) -> str:
    if posts:
        items = []
        for post in posts:
            tags_html = "".join(f"<li>{html.escape(t)}</li>" for t in post.tags)
            tags_block = f'<ul class="tag-list" aria-label="Tags">{tags_html}</ul>' if tags_html else ""
            items.append(
                f"""          <article class="post-card">
            <div class="post-meta">
              <time datetime="{html.escape(post.date)}">{html.escape(post.date)}</time>
              <span>{post.reading_minutes} min read</span>
            </div>
            <h3><a href="./{html.escape(post.slug)}/">{html.escape(post.title)}</a></h3>
            <p class="post-summary">{html.escape(post.summary)}</p>
            {tags_block}
          </article>"""
            )
        list_html = '<div class="post-list">\n' + "\n".join(items) + "\n        </div>"
    else:
        list_html = "<p>No articles published yet.</p>"

    body = f"""      <header id="overview">
        <p class="eyebrow kicker">net-pilgrim · engineering notes</p>
        <h1>Blog</h1>
        <p class="lead">
          Notes on carrier-grade telecommunications engineering, legacy
          application modernization, open protocols, and deliberate software
          craft.
        </p>
      </header>

{render_nav("../")}

      <section aria-labelledby="articles-heading">
        <h2 id="articles-heading">Articles</h2>
        {list_html}
      </section>"""

    blog_ld = {
        "@context": "https://schema.org",
        "@type": "Blog",
        "name": "net-pilgrim Blog",
        "url": f"{SITE_URL}/blog/",
        "publisher": {"@type": "Organization", "name": "net-pilgrim", "url": f"{SITE_URL}/"},
        "blogPost": [
            {
                "@type": "BlogPosting",
                "headline": p.title,
                "datePublished": p.date,
                "description": p.summary,
                "url": f"{SITE_URL}/blog/{p.slug}/",
            }
            for p in posts
        ],
    }

    return page_shell(
        title="Blog — net-pilgrim",
        description="Engineering articles from net-pilgrim on telecommunications, legacy modernization, and open systems.",
        canonical=f"{SITE_URL}/blog/",
        prefix="../",
        body=body,
        json_ld=blog_ld,
    )


def render_post_page(post: Post) -> str:
    tags_html = "".join(f"<li>{html.escape(t)}</li>" for t in post.tags)
    tags_block = f'<ul class="tag-list" aria-label="Tags">{tags_html}</ul>' if tags_html else ""

    body = f"""      <header id="overview">
        <p class="eyebrow kicker">
          <a class="back-link" href="../">← Blog</a>
          · <time datetime="{html.escape(post.date)}">{html.escape(post.date)}</time>
          · {post.reading_minutes} min read
        </p>
        <h1>{html.escape(post.title)}</h1>
        <p class="lead">{html.escape(post.summary)}</p>
      </header>

{render_nav("../../")}

      <article class="prose">
        {tags_block}
        {post.body_html}
        <p class="post-back"><a href="../">← Back to all articles</a></p>
      </article>"""

    needs_enhance = 'class="mermaid"' in post.body_html or 'class="language-' in post.body_html
    extra = f'\n    <script type="module" src="../../scripts/blog-enhance.js"></script>' if needs_enhance else ""
    extra_head = f'\n    <meta property="article:published_time" content="{html.escape(post.date, quote=True)}" />'
    for tag in post.tags:
        extra_head += f'\n    <meta property="article:tag" content="{html.escape(tag, quote=True)}" />'

    post_url = f"{SITE_URL}/blog/{post.slug}/"
    post_ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post.title,
        "description": post.summary,
        "datePublished": post.date,
        "keywords": ", ".join(post.tags),
        "mainEntityOfPage": post_url,
        "url": post_url,
        "image": OG_IMAGE,
        "publisher": {"@type": "Organization", "name": "net-pilgrim", "url": f"{SITE_URL}/"},
    }

    return page_shell(
        title=f"{post.title} — net-pilgrim",
        description=post.summary,
        canonical=post_url,
        prefix="../../",
        body=body,
        og_type="article",
        extra_head=extra_head,
        json_ld=post_ld,
        extra_scripts=extra,
    )


def render_robots() -> str:
    return f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n"


def render_sitemap(posts: list[Post]) -> str:
    latest = posts[0].date if posts else datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entries = [
        (f"{SITE_URL}/", latest),
        (f"{SITE_URL}/team/", latest),
        (f"{SITE_URL}/blog/", latest),
    ]
    for post in posts:
        entries.append((f"{SITE_URL}/blog/{post.slug}/", post.date))

    urls = "\n".join(
        f"  <url>\n    <loc>{html.escape(loc)}</loc>\n    <lastmod>{html.escape(lastmod)}</lastmod>\n  </url>"
        for loc, lastmod in entries
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n"
        "</urlset>\n"
    )


def render_rss(posts: list[Post]) -> str:
    items = []
    for post in posts:
        link = f"{SITE_URL}/blog/{post.slug}/"
        try:
            dt = datetime.strptime(post.date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            pub_date = format_datetime(dt)
        except ValueError:
            pub_date = ""
        pub_tag = f"\n      <pubDate>{pub_date}</pubDate>" if pub_date else ""
        items.append(
            f"    <item>\n"
            f"      <title>{html.escape(post.title)}</title>\n"
            f"      <link>{html.escape(link)}</link>\n"
            f"      <guid>{html.escape(link)}</guid>{pub_tag}\n"
            f"      <description>{html.escape(post.summary)}</description>\n"
            f"    </item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        "    <title>net-pilgrim Blog</title>\n"
        f"    <link>{SITE_URL}/blog/</link>\n"
        "    <description>Engineering articles from net-pilgrim on telecommunications, legacy modernization, and open systems.</description>\n"
        "    <language>en</language>\n"
        f"{chr(10).join(items)}\n"
        "  </channel>\n"
        "</rss>\n"
    )


def load_posts(posts_dir: Path = POSTS_DIR) -> list[Post]:
    posts: list[Post] = []
    if not posts_dir.is_dir():
        return posts

    seen_slugs: set[str] = set()
    for path in sorted(posts_dir.glob("*.md")):
        meta, body_md = parse_frontmatter(path.read_text(encoding="utf-8"), path)
        for req in ("title", "date", "summary"):
            if not meta.get(req):
                raise ValueError(f"{path}: missing required frontmatter field '{req}'")
        try:
            parsed_date = datetime.strptime(meta["date"], "%Y-%m-%d").strftime("%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(f"{path}: invalid frontmatter date {meta['date']!r} (expected YYYY-MM-DD)") from exc
        slug = slugify(meta.get("slug") or path.stem)
        if slug in seen_slugs:
            raise ValueError(f"Duplicate post slug: {slug}")
        seen_slugs.add(slug)

        tags = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
        words = len(re.findall(r"\b\w+\b", body_md))
        reading_minutes = max(1, math.ceil(words / 220))
        posts.append(
            Post(
                slug=slug,
                title=meta["title"],
                date=parsed_date,
                summary=meta["summary"],
                tags=tags,
                body_md=body_md,
                body_html=render_markdown(body_md),
                reading_minutes=reading_minutes,
            )
        )

    posts.sort(key=lambda p: (p.date, p.slug), reverse=True)
    return posts


def build(out_dir: Path = OUT_DIR) -> list[Post]:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Copy root static files
    for fname in ("index.html", "favicon.svg"):
        shutil.copy2(ROOT / fname, out_dir / fname)
    for dname in ("styles", "assets", "team"):
        shutil.copytree(ROOT / dname, out_dir / dname)
    # Copy browser scripts only (exclude Python build script)
    scripts_out = out_dir / "scripts"
    scripts_out.mkdir(exist_ok=True)
    for js in (ROOT / "scripts").glob("*.js"):
        shutil.copy2(js, scripts_out / js.name)

    # Render blog
    posts = load_posts()
    blog_out = out_dir / "blog"
    blog_out.mkdir(parents=True, exist_ok=True)
    (blog_out / "index.html").write_text(render_blog_index(posts), encoding="utf-8")

    for post in posts:
        post_dir = blog_out / post.slug
        post_dir.mkdir(parents=True, exist_ok=True)
        (post_dir / "index.html").write_text(render_post_page(post), encoding="utf-8")

    (blog_out / "feed.xml").write_text(render_rss(posts), encoding="utf-8")
    (out_dir / "robots.txt").write_text(render_robots(), encoding="utf-8")
    (out_dir / "sitemap.xml").write_text(render_sitemap(posts), encoding="utf-8")

    return posts


def main() -> int:
    posts = build()
    print(f"Built _site with {len(posts)} blog post(s): {', '.join(p.slug for p in posts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
