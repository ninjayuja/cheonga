#!/usr/bin/env python3
"""청아아씨당 블로그에 새 글을 넣는다.

원고는 네이버 붙여넣기용 평문(.txt) 그대로 쓰면 된다.
첫 줄이 제목, 빈 줄로 문단을 나누고, 맨 아래 '상담 안내' 블록과 해시태그 줄은
자동으로 걸러내 사이트의 공통 상담 안내 박스로 대체한다.

    python3 add_post.py --file drafts/2026-12-15.txt --image drafts/2026-12-15-1.jpg \
        --category 고민상담

    # 커밋·푸시까지 한 번에 (자동 발행용)
    python3 add_post.py --file post.txt --image img.jpg --category 신년운세 --push
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import build

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
POSTS_DIR = CONTENT / "posts"
IMAGES_DIR = CONTENT / "images"
KST = timezone(timedelta(hours=9))
MAX_WIDTH = 1400


def parse_post_text(text: str) -> tuple[str, str, list[str]]:
    text = text.replace("\r\n", "\n").replace("\ufeff", "").strip()
    lines = [ln.rstrip() for ln in text.split("\n")]

    # 제목: 첫 번째 비어 있지 않은 줄 (혹시 '제목:' 접두어가 있으면 떼어 낸다)
    title = ""
    title_idx = 0
    for i, ln in enumerate(lines):
        if ln.strip():
            title = re.sub(r"^제목\s*[:：]\s*", "", ln.strip())
            title_idx = i
            break
    if not title:
        raise SystemExit("원고 첫 줄에 제목이 없습니다.")

    rest = lines[title_idx + 1:]

    # 해시태그 줄(마지막의 #으로 시작하는 줄)
    tags: list[str] = []
    for i in range(len(rest) - 1, -1, -1):
        s = rest[i].strip()
        if not s:
            continue
        if s.startswith("#"):
            tags = [t.lstrip("#") for t in s.split() if t.startswith("#")]
            rest = rest[:i]
        break

    # '상담 안내' 블록부터는 사이트 공통 박스로 대체하므로 본문에서 뺀다
    cut = len(rest)
    for i, ln in enumerate(rest):
        if ln.strip() in ("상담 안내", "상담안내") or ln.strip().startswith("상담 안내"):
            cut = i
            break
    body_lines = rest[:cut]
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(body_lines)).strip()

    if not body:
        raise SystemExit("본문이 비어 있습니다.")

    # 중복 태그 제거, 순서 유지
    seen = set()
    tags = [t for t in tags if not (t in seen or seen.add(t))]
    return title, body, tags


def optimize_image(src: Path, dest: Path) -> tuple[int | None, int | None]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image
    except ImportError:
        shutil.copyfile(src, dest)
        return None, None

    with Image.open(src) as im:
        im = im.convert("RGB")
        if im.width > MAX_WIDTH:
            im = im.resize((MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)), Image.LANCZOS)
        im.save(dest, "JPEG", quality=84, optimize=True, progressive=True)
        return im.width, im.height


def unique_slug(base: str) -> str:
    slug = base
    n = 2
    while (POSTS_DIR / f"{slug}.json").exists() or (IMAGES_DIR / f"{slug}.jpg").exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


def git(*args: str) -> None:
    subprocess.run(["git", *args], cwd=ROOT, check=True)


def commit_and_push(message: str) -> None:
    git("add", "-A")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        print("커밋할 변경이 없습니다.")
    else:
        git("commit", "-m", message)
    git("push", "origin", "HEAD:main")
    print("푸시 완료 →", build.BASE)


def main() -> None:
    ap = argparse.ArgumentParser(description="청아아씨당 블로그 글 추가")
    ap.add_argument("--file", required=True, help="원고 txt 경로 (첫 줄 제목)")
    ap.add_argument("--image", required=True, help="대표 이미지 경로")
    ap.add_argument("--slug", help="URL 슬러그 (기본: 제목에서 자동 생성)")
    ap.add_argument("--title", help="제목 덮어쓰기")
    ap.add_argument("--category", default="고민상담", help="주제 (신년운세/띠별운세/고민상담/지역·안내)")
    ap.add_argument("--date", default=datetime.now(KST).date().isoformat(), help="발행일 YYYY-MM-DD")
    ap.add_argument("--description", help="검색 설명 (기본: 본문 첫 문단)")
    ap.add_argument("--tags", help="쉼표로 구분한 태그 (원고에 해시태그 줄이 없을 때)")
    ap.add_argument("--order", type=int, help="목록 노출 순서 (작을수록 위)")
    ap.add_argument("--image-alt", help="이미지 대체 텍스트")
    ap.add_argument("--push", action="store_true", help="빌드 후 커밋·푸시")
    args = ap.parse_args()

    src = Path(args.file)
    if not src.is_absolute():
        src = (Path.cwd() / src).resolve()
    img = Path(args.image)
    if not img.is_absolute():
        img = (Path.cwd() / img).resolve()
    for p in (src, img):
        if not p.exists():
            raise SystemExit(f"파일이 없습니다: {p}")

    title, body, tags = parse_post_text(src.read_text(encoding="utf-8"))
    title = args.title or title
    if args.tags:
        tags = [t.strip().lstrip("#") for t in args.tags.split(",") if t.strip()]
    if not tags:
        tags = ["청아아씨당", "인천점집", "계양구점집", "작전동점집", "경인교대역점집",
                "신점", "사주상담", "전화점사", "인천사주"]

    slug = unique_slug(args.slug or build.slugify(title))
    image_rel = f"assets/images/{slug}.jpg"
    w, h = optimize_image(img, ROOT / image_rel)

    post = {
        "slug": slug,
        "title": title,
        "date": args.date,
        "category": args.category,
        "description": args.description or build.description_of({"title": title, "body": body}),
        "image": image_rel,
        "image_alt": args.image_alt or f"인천 계양구 작전동 점집 청아아씨당 — {title}",
        "tags": tags,
        "body": body,
    }
    if w and h:
        post["image_width"], post["image_height"] = w, h
    if args.order is not None:
        post["order"] = args.order
    else:
        others = [json.loads(p.read_text(encoding="utf-8")).get("order", 999)
                  for p in POSTS_DIR.glob("*.json")]
        post["order"] = 20 + (max(others) + 1 if others else 1)

    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    (POSTS_DIR / f"{slug}.json").write_text(
        json.dumps(post, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"글 저장: content/posts/{slug}.json")
    print(f"이미지  : {image_rel} ({w}×{h})")
    print(f"  제목: {title}")
    print(f"  태그: {', '.join(tags[:8])}{' …' if len(tags) > 8 else ''}")

    build.build()
    print("빌드 완료")

    if args.push:
        commit_and_push(f"글 추가: {title}")


if __name__ == "__main__":
    main()
