#!/usr/bin/env python3
"""청아아씨당 정적 블로그 빌더.

content/posts/*.json 을 읽어 index.html, posts/*.html, sitemap.xml, robots.txt 를 만든다.
새 글은 add_post.py 로 넣는다.

    python3 build.py            # 전체 빌드
"""
from __future__ import annotations

import html
import json
import re
import sys
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from string import Template
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
POSTS_DIR = CONTENT / "posts"

SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
BASE = SITE["base_url"].rstrip("/")
DANGGEUN_URL = (SITE.get("danggeun_url") or "").strip()
DANGGEUN_NAME = SITE.get("danggeun", "")
DANGGEUN_LABEL = SITE.get("danggeun_label", "당근마켓 예약하기")
KAKAO_URL = (SITE.get("kakao_url") or "").strip()
KAKAO_NAME = SITE.get("kakao", "")
KAKAO_LABEL = SITE.get("kakao_label", "카카오톡 상담")
BLOG_URL = (SITE.get("blog_url") or "").strip()
BLOG_NAME = SITE.get("blog", "")
GOOGLE_SITE_VERIFICATION = (SITE.get("google_site_verification") or "").strip()
KST = timezone(timedelta(hours=9))

# ---------------------------------------------------------------- 텍스트 유틸

HANGUL_CHOSEONG = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "",
                   "j", "jj", "ch", "k", "t", "p", "h"]
HANGUL_JUNGSEONG = ["a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae",
                    "oe", "yo", "u", "wo", "we", "wi", "yu", "eu", "ui", "i"]
HANGUL_JONGSEONG = ["", "k", "k", "ks", "n", "nj", "nh", "t", "l", "lk", "lm", "lb",
                    "ls", "lt", "lp", "lh", "m", "p", "ps", "t", "t", "ng", "t", "t",
                    "k", "t", "p", "h"]


def romanize(text: str) -> str:
    """한글을 읽을 수 있는 로마자로 옮긴다(개정 로마자 표기 근사)."""
    out = []
    for ch in text:
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            idx = code - 0xAC00
            out.append(HANGUL_CHOSEONG[idx // 588])
            out.append(HANGUL_JUNGSEONG[(idx % 588) // 28])
            out.append(HANGUL_JONGSEONG[idx % 28])
        elif ch.isascii() and (ch.isalnum() or ch in " -_"):
            out.append(ch)
        elif ch.isspace():
            out.append(" ")
    return "".join(out)


def slugify(text: str, max_len: int = 48) -> str:
    s = romanize(text).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > max_len:
        s = s[:max_len].rstrip("-")
        if "-" in s:
            s = s[: s.rfind("-")]
    return s or "post"


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def smart_quotes(text: str) -> str:
    return re.sub(r'"([^"\n]+)"', "\u201c\\1\u201d", text)


def date_kr(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.year}년 {d.month}월 {d.day}일"


def date_dot(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.year}.{d.month:02d}.{d.day:02d}"


def reading_minutes(body: str) -> int:
    return max(1, round(len(re.sub(r"\s+", "", body)) / 450))


def iso_with_time(iso: str, hour: int = 9) -> str:
    return f"{iso}T{hour:02d}:00:00+09:00"


# ---------------------------------------------------------------- 본문 렌더링

EMOJI_HEAD = re.compile(r"^[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")
LIST_UL = re.compile(r"^[-\u2022]\s+")
LIST_OL = re.compile(r"^(\d+)[.)]\s+")
QA_LINE = re.compile(r"^(Q\d*\.|A\.)\s*(.+)$")
TABLE_ROW = re.compile(r"^\|.*\|$")
TABLE_SEP = re.compile(r"^\|[\s:\-|]+\|$")
SENTENCE_END = re.compile(r"[.?!\u2026\u201d\"']\s*$")


def is_heading(line: str) -> bool:
    """원고에서 소제목으로 쓰인 줄인지 판단한다.

    소제목은 대개 이모지로 시작하거나, 짧고 마침표가 없다.
    """
    s = line.strip()
    if not s or LIST_UL.match(s) or LIST_OL.match(s) or QA_LINE.match(s) or TABLE_ROW.match(s):
        return False
    if EMOJI_HEAD.match(s):
        return True
    return len(s) <= 48 and not SENTENCE_END.search(s)


def inline(text: str) -> str:
    return esc(smart_quotes(text))


def render_body(text: str) -> str:
    """평문 원고를 글 구조에 맞는 HTML 로 옮긴다."""
    text = text.replace("\r\n", "\n").strip()
    blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
    out: list[str] = []

    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        i = 0
        while i < len(lines):
            line = lines[i]

            if TABLE_ROW.match(line):
                rows = []
                while i < len(lines) and TABLE_ROW.match(lines[i]):
                    rows.append(lines[i])
                    i += 1

                def cells(row: str) -> list[str]:
                    return [inline(c.strip()) for c in row.strip().strip("|").split("|")]

                head = cells(rows[0]) if len(rows) > 1 and TABLE_SEP.match(rows[1]) else []
                body_rows = rows[2:] if head else rows
                parts = ['<div class="tbl-wrap"><table class="tbl">']
                if head:
                    parts.append("<thead><tr>" + "".join(f"<th>{c}</th>" for c in head) + "</tr></thead>")
                parts.append("<tbody>")
                for row in body_rows:
                    if TABLE_SEP.match(row):
                        continue
                    parts.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells(row)) + "</tr>")
                parts.append("</tbody></table></div>")
                out.append("".join(parts))
                continue

            if LIST_UL.match(line):
                items = []
                while i < len(lines) and LIST_UL.match(lines[i]):
                    items.append(inline(LIST_UL.sub("", lines[i], count=1)))
                    i += 1
                out.append("<ul>\n" + "\n".join(f"  <li>{it}</li>" for it in items) + "\n</ul>")
                continue

            if LIST_OL.match(line):
                items = []
                nums = []
                while i < len(lines) and LIST_OL.match(lines[i]):
                    nums.append(LIST_OL.match(lines[i]).group(1))
                    items.append(inline(LIST_OL.sub("", lines[i], count=1)))
                    i += 1
                if len(items) >= 2:
                    out.append("<ol>\n" + "\n".join(f"  <li>{it}</li>" for it in items) + "\n</ol>")
                    continue
                # 번호 항목 하나 + 바로 뒤 설명 문단은 단계 카드로 묶는다
                desc_lines = []
                while i < len(lines) and not (
                    LIST_UL.match(lines[i]) or LIST_OL.match(lines[i])
                    or QA_LINE.match(lines[i]) or is_heading(lines[i])
                ):
                    desc_lines.append(inline(lines[i]))
                    i += 1
                desc_html = (
                    f'<p class="step-desc">{" ".join(desc_lines)}</p>' if desc_lines else ""
                )
                out.append(
                    f'<div class="step"><p class="step-title">'
                    f'<span class="step-num">{esc(nums[0])}.</span>{items[0]}</p>{desc_html}</div>'
                )
                continue

            m = QA_LINE.match(line)
            if m:
                mark, rest = m.group(1), m.group(2)
                cls = "q" if mark.startswith("Q") else "a"
                label = esc(mark)
                out.append(
                    f'<p class="qa {cls}"><span class="qa-mark">{label}</span> {inline(rest)}</p>'
                )
                i += 1
                continue

            if is_heading(line):
                out.append(f"<h2>{inline(line)}</h2>")
                i += 1
                continue

            buf = [line]
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if LIST_UL.match(nxt) or LIST_OL.match(nxt) or QA_LINE.match(nxt) or TABLE_ROW.match(nxt) or is_heading(nxt):
                    break
                buf.append(nxt)
                i += 1
            out.append("<p>" + inline(" ".join(buf)) + "</p>")

    return "\n".join(out)


# ---------------------------------------------------------------- 글 불러오기

def load_posts() -> list[dict]:
    posts = []
    for path in sorted(POSTS_DIR.glob("*.json")):
        post = json.loads(path.read_text(encoding="utf-8"))
        post.setdefault("tags", [])
        post.setdefault("category", "고민상담")
        post.setdefault("order", 999)
        post.setdefault("image_alt", post["title"])
        posts.append(post)
    posts.sort(key=lambda p: (p.get("order", 999), p["date"], p["slug"]))
    return posts


def description_of(post: dict) -> str:
    if post.get("description"):
        return post["description"].strip()
    for block in re.split(r"\n\s*\n", post["body"]):
        block = block.strip()
        if not block:
            continue
        first = block.split("\n")[0].strip()
        if len(block.split("\n")) == 1 and is_heading(first):
            continue
        text = re.sub(r"\s+", " ", block)
        text = re.sub(r"^(Q\d*\.|A\.)\s*", "", text)
        if len(text) < 30:
            continue
        if len(text) > 140:
            cut = text[:140]
            dot = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
            text = cut[: dot + 1] if dot > 60 else cut.rstrip() + "…"
        return text
    return re.sub(r"\s+", " ", post["body"]).strip()[:140]


def image_size(post: dict) -> tuple[int | None, int | None]:
    return post.get("image_width"), post.get("image_height")


# ---------------------------------------------------------------- 공통 조각

def channel_button(url: str, label: str, name: str, cls: str) -> str:
    """바깥 예약 창(당근마켓·카카오톡)으로 가는 버튼. 주소가 없으면 빈 문자열."""
    if not url:
        return ""
    return (
        f'<a class="{cls}" href="{esc(url)}" target="_blank" rel="noopener"'
        f' aria-label="{esc(label)} ({esc(name)})">{esc(label)}</a>'
    )


def danggeun_button(cls: str = "btn btn-ghost btn-danggeun",
                    label: str | None = None) -> str:
    return channel_button(DANGGEUN_URL, label or DANGGEUN_LABEL, DANGGEUN_NAME, cls)


def kakao_button(cls: str = "btn btn-ghost btn-kakao",
                 label: str | None = None) -> str:
    return channel_button(KAKAO_URL, label or KAKAO_LABEL, KAKAO_NAME, cls)


def counsel_links_html(items: list) -> str:
    """상담 안내의 링크 줄. 주소가 있으면 새 창 링크로, 없으면 글자로 보여준다."""
    out = []
    for item in items:
        if isinstance(item, dict):
            label = item.get("label", "")
            value = item.get("value", "")
            href = (item.get("href") or "").strip()
        else:
            label, value = item
            href = ""
        if href:
            out.append(
                f'<li><span>{esc(label)}</span> '
                f'<a href="{esc(href)}" target="_blank" rel="noopener"'
                f' aria-label="{esc(label)} {esc(value)} (새 창)">{esc(value)}'
                f'<span class="ext" aria-hidden="true">↗</span></a></li>'
            )
        else:
            out.append(f'<li><span>{esc(label)}</span> <strong>{esc(value)}</strong></li>')
    return "".join(out)


def counsel_box(root: str) -> str:
    c = SITE["counsel"]
    rows = "\n".join(
        f'      <div class="counsel-row"><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>'
        for k, v in c["rows"]
    )
    links = counsel_links_html(c["links"])
    tel = SITE["phone_tel"]
    return f"""  <aside class="counsel" id="counsel" aria-labelledby="counsel-title">
    <p class="counsel-kicker">문의 안내</p>
    <h2 id="counsel-title">{esc(c["title"])}</h2>
    <dl class="counsel-list">
{rows}
    </dl>
    <ul class="counsel-links">{links}</ul>
    <div class="counsel-actions">
      <a class="btn btn-primary" href="tel:{tel}">전화 {esc(SITE["phone"])}</a>
      <a class="btn btn-ghost" href="sms:{tel}">문자로 예약</a>
      {kakao_button()}
      {danggeun_button()}
    </div>
    <p class="counsel-note">상담 중에는 전화를 받기 어려울 수 있습니다. 문자를 남겨주시면 확인 후 연락드립니다.</p>
  </aside>"""


def header_html(root: str) -> str:
    return f"""<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="{root}index.html">
      <span class="brand-mark" aria-hidden="true">淸</span>
      <span class="brand-text"><strong>{esc(SITE["site_name"])}</strong><small>인천 계양구 작전동</small></span>
    </a>
    <nav class="site-nav" aria-label="주요 메뉴">
      <a href="{root}index.html#posts">글 모음</a>
      <a href="#counsel">상담 안내</a>
    </nav>
  </div>
</header>"""


def footer_html(root: str) -> str:
    blog_link = (
        f'<span>·</span><a href="{esc(BLOG_URL)}" target="_blank" rel="noopener">'
        f'네이버 블로그 {esc(BLOG_NAME)}</a>'
        if BLOG_URL
        else ""
    )
    return f"""<footer class="site-footer">
  <div class="wrap">
    <p class="footer-brand">{esc(SITE["site_name"])}</p>
    <p>{esc(SITE["address_locality"])} · {esc(SITE["near_station"])}</p>
    <p class="footer-contact"><a href="tel:{SITE["phone_tel"]}">{esc(SITE["phone"])}</a><span>·</span><a href="{esc(KAKAO_URL)}" target="_blank" rel="noopener">카카오톡 오픈채팅 {esc(SITE["kakao"])}</a><span>·</span><a href="{esc(DANGGEUN_URL)}" target="_blank" rel="noopener">당근마켓 비즈프로필 {esc(SITE["danggeun"])}</a>{blog_link}</p>
    <p class="footer-copy">© {date.today().year} {esc(SITE["site_name"])}. 이곳에 실린 글과 사진은 청아아씨당의 것입니다.</p>
  </div>
</footer>"""


def head_html(*, title: str, desc: str, canonical: str, root: str, og_image: str,
              og_type: str = "website", jsonld: str = "", extra: str = "") -> str:
    script = (
        '\n<script type="application/ld+json">\n' + jsonld + "\n</script>"
        if jsonld.strip()
        else ""
    )
    verification = (
        '\n<meta name="google-site-verification" content="'
        + esc(GOOGLE_SITE_VERIFICATION)
        + '" />'
        if GOOGLE_SITE_VERIFICATION
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="{SITE["lang"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta name="theme-color" content="#FAF7F2">{verification}
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{esc(SITE["site_name"])}">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{esc(og_image)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:url" content="{esc(canonical)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(og_image)}">{extra}
<link rel="icon" href="{root}assets/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{root}assets/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@400;700&family=Noto+Sans+KR:wght@400;500;700&display=swap">
<link rel="stylesheet" href="{root}assets/style.css">{script}
</head>"""


# ---------------------------------------------------------------- 페이지 생성

def extract_faq(body: str) -> list[tuple[str, str]]:
    """원고의 Q/A 줄을 FAQ 구조화 데이터로 뽑는다."""
    lines = [ln.strip() for ln in body.split("\n")]
    pairs: list[tuple[str, str]] = []
    for i, ln in enumerate(lines):
        m = re.match(r"^Q\d*\.\s*(.+)$", ln)
        if not m:
            continue
        for nxt in lines[i + 1:i + 3]:
            a = re.match(r"^A\.\s*(.+)$", nxt)
            if a:
                pairs.append((m.group(1).strip(), a.group(1).strip()))
                break
    return pairs


def jsonld_post(post: dict, desc: str) -> str:
    url = f"{BASE}/posts/{post['slug']}.html"
    data = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "headline": post["title"],
        "description": desc,
        "image": [f"{BASE}/{post['image']}"],
        "datePublished": iso_with_time(post["date"]),
        "dateModified": iso_with_time(post.get("updated", post["date"])),
        "author": {"@type": "Organization", "name": SITE["site_name"], "url": f"{BASE}/"},
        "publisher": {
            "@type": "Organization",
            "name": SITE["site_name"],
            "logo": {"@type": "ImageObject", "url": f"{BASE}/{SITE['og_image']}"},
        },
        "articleSection": post["category"],
        "keywords": ", ".join(post["tags"]),
        "inLanguage": "ko",
        "isPartOf": {"@type": "Blog", "name": SITE["site_name"], "url": f"{BASE}/"},
    }
    crumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": SITE["site_name"], "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": post["category"], "item": f"{BASE}/?cat={post['category']}"},
            {"@type": "ListItem", "position": 3, "name": post["title"], "item": url},
        ],
    }
    graph = [data, crumb]
    faq = extract_faq(post["body"])
    if len(faq) >= 3:
        graph.append({
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": q,
                    "acceptedAnswer": {"@type": "Answer", "text": a},
                }
                for q, a in faq
            ],
        })
    return json.dumps(graph, ensure_ascii=False, indent=2)


def jsonld_index(posts: list[dict]) -> str:
    biz = {
        "@context": "https://schema.org",
        "@type": ["LocalBusiness", "ProfessionalService"],
        "@id": f"{BASE}/#business",
        "name": SITE["site_name"],
        "alternateName": "청아아씨당 점집",
        "description": SITE["description"],
        "url": f"{BASE}/",
        "image": f"{BASE}/{SITE['og_image']}",
        "telephone": SITE["phone_tel"],
        "address": {
            "@type": "PostalAddress",
            "addressLocality": "인천광역시 계양구 작전동",
            "addressRegion": "인천광역시",
            "addressCountry": "KR",
        },
        "areaServed": [
            {"@type": "City", "name": "인천광역시"},
            {"@type": "AdministrativeArea", "name": "인천 계양구"},
            {"@type": "Place", "name": "작전동"},
        ],
        "knowsLanguage": "ko",
        "priceRange": "상담 문의",
        "sameAs": [u for u in (DANGGEUN_URL, BLOG_URL) if u],
    }
    blog = {
        "@context": "https://schema.org",
        "@type": "Blog",
        "name": SITE["site_name"],
        "url": f"{BASE}/",
        "inLanguage": "ko",
        "blogPost": [
            {
                "@type": "BlogPosting",
                "headline": p["title"],
                "url": f"{BASE}/posts/{p['slug']}.html",
                "datePublished": iso_with_time(p["date"]),
            }
            for p in posts
        ],
    }
    return json.dumps([biz, blog], ensure_ascii=False, indent=2)


def render_post(post: dict, prev: dict | None, nxt: dict | None) -> str:
    desc = description_of(post)
    url = f"{BASE}/posts/{post['slug']}.html"
    w, h = image_size(post)
    dims = f' width="{w}" height="{h}"' if w and h else ""
    tags = "\n".join(
        f'      <li><a href="../index.html?tag={quote(t)}#posts">#{esc(t)}</a></li>'
        for t in post["tags"]
    )
    tag_meta = "\n".join(
        f'<meta property="article:tag" content="{esc(t)}">' for t in post["tags"]
    )
    extra = f"""
<meta property="article:published_time" content="{iso_with_time(post["date"])}">
<meta property="article:modified_time" content="{iso_with_time(post.get("updated", post["date"]))}">
<meta property="article:section" content="{esc(post["category"])}">
{tag_meta}"""

    nav = []
    if prev:
        nav.append(
            f'<a class="post-nav-item prev" href="{prev["slug"]}.html">'
            f'<span>이전 글</span><strong>{esc(prev["title"])}</strong></a>'
        )
    if nxt:
        nav.append(
            f'<a class="post-nav-item next" href="{nxt["slug"]}.html">'
            f'<span>다음 글</span><strong>{esc(nxt["title"])}</strong></a>'
        )
    nav_html = f'  <nav class="post-nav" aria-label="글 이동">\n    {"".join(nav)}\n  </nav>' if nav else ""

    body_html = render_body(post["body"])

    return f"""{head_html(title=f'{post["title"]} — {SITE["site_name"]}', desc=desc, canonical=url,
                      root="../", og_image=f"{BASE}/{post['image']}", og_type="article",
                      jsonld=jsonld_post(post, desc), extra=extra)}
<body class="page-post">
{header_html("../")}
<main id="main" class="wrap article-wrap">
  <nav class="crumbs" aria-label="현재 위치">
    <a href="../index.html">{esc(SITE["site_name"])}</a><span aria-hidden="true">›</span>
    <a href="../index.html?cat={esc(post["category"])}#posts">{esc(post["category"])}</a>
  </nav>
  <article class="post">
    <header class="post-head">
      <p class="eyebrow">{esc(post["category"])}</p>
      <h1>{esc(post["title"])}</h1>
      <p class="post-meta">
        <time datetime="{post["date"]}">{date_kr(post["date"])}</time>
        <span aria-hidden="true">·</span><span>읽는 데 약 {reading_minutes(post["body"])}분</span>
      </p>
    </header>
    <figure class="post-hero">
      <img src="../{post["image"]}" alt="{esc(post["image_alt"])}"{dims} loading="eager" decoding="async">
    </figure>
    <div class="post-body">
{body_html}
    </div>
    <section class="post-tags" aria-label="태그">
      <h2 class="sr-only">태그</h2>
      <ul class="tags">
{tags}
      </ul>
    </section>
{counsel_box("../")}
{nav_html}
  </article>
</main>
{footer_html("../")}
</body>
</html>
"""


def render_index(posts: list[dict]) -> str:
    cats = SITE["categories"]
    used = [c for c in cats if any(p["category"] == c for p in posts)]
    filters = ['      <button class="chip is-active" type="button" data-filter="*">전체 <span>%d</span></button>' % len(posts)]
    for c in used:
        n = sum(1 for p in posts if p["category"] == c)
        filters.append(
            f'      <button class="chip" type="button" data-filter="{esc(c)}">{esc(c)} <span>{n}</span></button>'
        )

    cards = []
    for p in posts:
        desc = description_of(p)
        if len(desc) > 88:
            desc = desc[:86].rstrip() + "…"
        w, h = image_size(p)
        dims = f' width="{w}" height="{h}"' if w and h else ""
        tag_attr = "|".join(t.replace("|", "") for t in p["tags"])
        cards.append(f"""    <article class="card" data-cat="{esc(p["category"])}" data-tags="{esc(tag_attr)}">
      <a class="card-link" href="posts/{p["slug"]}.html">
        <div class="card-thumb"><img src="{p["image"]}" alt="{esc(p["image_alt"])}"{dims} loading="lazy" decoding="async"></div>
        <div class="card-body">
          <p class="card-cat">{esc(p["category"])}</p>
          <h2 class="card-title">{esc(p["title"])}</h2>
          <p class="card-desc">{esc(desc)}</p>
          <p class="card-meta"><time datetime="{p["date"]}">{date_dot(p["date"])}</time></p>
        </div>
      </a>
    </article>""")

    latest = max((p["date"] for p in posts), default=date.today().isoformat())
    return f"""{head_html(title=f'{SITE["site_name"]} — 인천 계양구 작전동 점집, 신년운세·사주 상담',
                      desc=SITE["description"], canonical=f"{BASE}/", root="",
                      og_image=f"{BASE}/{SITE['og_image']}", jsonld=jsonld_index(posts))}
<body class="page-home">
{header_html("")}
<main id="main">
  <section class="hero-home">
    <div class="wrap hero-inner">
      <p class="hero-eyebrow">{esc(SITE["tagline"])}</p>
      <h1 class="hero-title">{esc(SITE["site_name"])}</h1>
      <p class="hero-lead">{esc(SITE["intro"])}</p>
      <div class="hero-actions">
        <a class="btn btn-primary" href="tel:{SITE["phone_tel"]}">전화 {esc(SITE["phone"])}</a>
        <a class="btn btn-ghost" href="sms:{SITE["phone_tel"]}">문자로 예약</a>
        {kakao_button()}
        {danggeun_button()}
      </div>
      <p class="hero-note">1대1 대면점사 · 전화점사 · 상담 약 1시간 · 양말 착용 필수</p>
    </div>
  </section>

  <section class="posts-section wrap" id="posts" aria-labelledby="posts-title">
    <div class="section-head">
      <h2 id="posts-title">글 모음</h2>
      <p class="section-sub">신년운세부터 이사·가족 문제까지, 상담 전에 읽어보시면 좋은 글 {len(posts)}편</p>
    </div>
    <div class="filters" role="group" aria-label="주제별로 보기">
{"".join(filters)}
    </div>
    <p class="tag-note" id="tag-note" hidden></p>
    <div class="post-grid" id="post-grid">
{chr(10).join(cards)}
    </div>
    <p class="empty-note" id="empty-note" hidden>이 주제의 글을 준비하고 있습니다.</p>
  </section>

  <div class="wrap">
{counsel_box("")}
  </div>
</main>
{footer_html("")}
<script>
(function () {{
  var chips = Array.prototype.slice.call(document.querySelectorAll('[data-filter]'));
  var cards = Array.prototype.slice.call(document.querySelectorAll('#post-grid .card'));
  var empty = document.getElementById('empty-note');
  var note = document.getElementById('tag-note');
  function showTag(tag) {{
    var shown = 0;
    cards.forEach(function (card) {{
      var tags = (card.getAttribute('data-tags') || '').split('|');
      var match = tags.indexOf(tag) !== -1;
      card.hidden = !match;
      if (match) {{ shown += 1; }}
    }});
    chips.forEach(function (chip) {{ chip.classList.remove('is-active'); }});
    empty.hidden = shown > 0;
    note.hidden = false;
    note.textContent = '#' + tag + ' 태그 글 ' + shown + '편 · ';
    var back = document.createElement('a');
    back.href = location.pathname + '#posts';
    back.textContent = '전체 글 보기';
    note.appendChild(back);
  }}
  function apply(cat, push) {{
    note.hidden = true;
    var shown = 0;
    cards.forEach(function (card) {{
      var match = (cat === '*' || card.getAttribute('data-cat') === cat);
      card.hidden = !match;
      if (match) {{ shown += 1; }}
    }});
    chips.forEach(function (chip) {{
      chip.classList.toggle('is-active', chip.getAttribute('data-filter') === cat);
    }});
    empty.hidden = shown > 0;
    if (push) {{
      var url = cat === '*' ? location.pathname : location.pathname + '?cat=' + encodeURIComponent(cat);
      history.replaceState(null, '', url + '#posts');
    }}
  }}
  chips.forEach(function (chip) {{
    chip.addEventListener('click', function () {{
      apply(chip.getAttribute('data-filter'), true);
    }});
  }});
  var params = new URLSearchParams(location.search);
  var initial = params.get('cat');
  var initialTag = params.get('tag');
  if (initialTag) {{ showTag(initialTag); }}
  else if (initial) {{ apply(initial, false); }}
}})();
</script>
</body>
</html>
"""


def render_404() -> str:
    return f"""{head_html(title=f'페이지를 찾을 수 없습니다 — {SITE["site_name"]}', desc="청아아씨당 글 주소가 바뀌었거나 없는 주소입니다.", canonical=f"{BASE}/404.html", root="", og_image=f"{BASE}/{SITE['og_image']}")}
<body class="page-post">
{header_html("")}
<main id="main" class="wrap article-wrap">
  <article class="post">
    <header class="post-head">
      <p class="eyebrow">404</p>
      <h1>찾으시는 글이 없습니다</h1>
      <p class="post-meta">주소가 바뀌었거나 잘못 입력되었을 수 있습니다.</p>
    </header>
    <p><a class="btn btn-primary" href="index.html">글 모음으로 돌아가기</a></p>
  </article>
</main>
{footer_html("")}
</body>
</html>
"""


def render_sitemap(posts: list[dict]) -> str:
    last = max((p["date"] for p in posts), default=date.today().isoformat())
    urls = [
        f"  <url><loc>{BASE}/</loc><lastmod>{last}</lastmod><changefreq>weekly</changefreq><priority>1.0</priority></url>"
    ]
    for p in posts:
        urls.append(
            f"  <url><loc>{BASE}/posts/{p['slug']}.html</loc>"
            f"<lastmod>{p.get('updated', p['date'])}</lastmod>"
            f"<changefreq>monthly</changefreq><priority>0.8</priority>"
            f"<image:image><image:loc>{BASE}/{p['image']}</image:loc>"
            f"<image:title>{esc(p['title'])}</image:title></image:image></url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


def render_robots() -> str:
    return f"""User-agent: *
Allow: /

Sitemap: {BASE}/sitemap.xml
"""


# ---------------------------------------------------------------- 빌드

def build() -> list[dict]:
    posts = load_posts()
    if not posts:
        raise SystemExit("content/posts 에 글이 없습니다.")

    posts_out = ROOT / "posts"
    posts_out.mkdir(exist_ok=True)

    (ROOT / "index.html").write_text(render_index(posts), encoding="utf-8")
    for idx, post in enumerate(posts):
        prev = posts[idx - 1] if idx > 0 else None
        nxt = posts[idx + 1] if idx + 1 < len(posts) else None
        (posts_out / f"{post['slug']}.html").write_text(
            render_post(post, prev, nxt), encoding="utf-8"
        )
    (ROOT / "sitemap.xml").write_text(render_sitemap(posts), encoding="utf-8")
    (ROOT / "robots.txt").write_text(render_robots(), encoding="utf-8")
    (ROOT / "404.html").write_text(render_404(), encoding="utf-8")
    return posts


def check(posts: list[dict]) -> list[str]:
    problems = []
    for p in posts:
        for key in ("slug", "title", "date", "body", "image", "category"):
            if not p.get(key):
                problems.append(f"{p.get('slug', '?')}: {key} 없음")
        if not (ROOT / p["image"]).exists():
            problems.append(f"{p['slug']}: 이미지 없음 {p['image']}")
        if not (ROOT / "posts" / f"{p['slug']}.html").exists():
            problems.append(f"{p['slug']}: 글 페이지 없음")
    return problems


def main() -> None:
    posts = build()
    problems = check(posts)
    print(f"빌드 완료: 글 {len(posts)}편")
    for p in posts:
        print(f"  - posts/{p['slug']}.html  ({date_dot(p['date'])})  {p['title'][:40]}")
    print(f"  index.html, sitemap.xml, robots.txt, 404.html")
    if problems:
        print("\n점검 필요:")
        for msg in problems:
            print("  !", msg)
        sys.exit(1)


if __name__ == "__main__":
    main()
