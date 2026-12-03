# 청아아씨당 — 인천 계양구 작전동 점집 블로그

`https://ninjayuja.github.io/cheonga/` 로 서비스되는 정적 블로그입니다.
신당 소개와 상담 안내, 그리고 신년운세·띠별운세·재물·사업·연애·이사·가족 글을 모아 둡니다.

- 호스팅: GitHub Pages (main 브랜치 `/` 루트)
- 빌드: `build.py` (파이썬 표준 라이브러리만 사용, 이미지 최적화에 Pillow 선택 사용)

## 폴더

```
site.json            사이트 설정 · 상담 안내 문구 · 카테고리
build.py             사이트 생성기 (index.html, posts/*.html, sitemap.xml, robots.txt, 404.html)
add_post.py          새 글 추가 (원고 txt + 대표 이미지 → JSON 저장 → 빌드 → 푸시)
assets/              style.css, favicon, apple-touch-icon, og-default 이미지
content/posts/*.json 글 원본 (제목·날짜·카테고리·태그·본문 평문)
content/images/*.jpg  글 대표 이미지 (사이트에서는 assets/images/ 로 복사됨)
posts/*.html         생성 결과 (직접 고치지 말 것)
```

## 새 글 넣기

원고는 네이버에 붙여넣는 평문(.txt)을 그대로 쓰면 됩니다.
첫 줄이 제목, 빈 줄로 문단을 나누고, 맨 아래 `상담 안내` 블록과 `#해시태그` 줄은
자동으로 걸러져 사이트 공통 상담 안내 박스로 바뀝니다.

```bash
python3 add_post.py \
  --file /workspace/drafts/cheonga/2026-12-15.txt \
  --image /workspace/drafts/cheonga/2026-12-15-1.jpg \
  --category 고민상담 \
  --push
```

- `--category` : `신년운세` `띠별운세` `고민상담` `지역·안내`
- `--date` : 발행일 (기본: 한국 시간 오늘)
- `--slug` : URL 주소 (기본: 제목을 로마자로 옮겨 자동 생성)
- `--tags` : 원고에 해시태그 줄이 없을 때 `--tags "청아아씨당,인천점집,..."`
- `--push` : 커밋하고 `main` 으로 푸시 (푸시 후 1~2분 내 사이트 반영)

여러 편을 넣을 때는 `--push` 를 빼고 모두 추가한 뒤 마지막에 한 번만:

```bash
python3 build.py                  # 빌드만
git add -A && git commit -m "글 3편 추가" && git push origin main
```

## 손보는 곳

- 상담 안내 문구(전화·위치·양말 예절 등): `site.json` 의 `counsel`
- 카카오톡·당근마켓·네이버 블로그 링크: `site.json` 의 `kakao_url`, `danggeun_url`, `blog_url`
  (상담 안내 박스·첫 화면·푸터 버튼에 함께 쓰입니다. 주소를 비우면 그 버튼이 빠집니다.)
- 첫 화면 소개 문구: `site.json` 의 `intro`, `description`
- 디자인·색: `assets/style.css` 상단 `:root` 변수
- 사이트 주소가 바뀌면: `site.json` 의 `base_url` (sitemap·canonical·OG 주소에 반영)

## 확인

```bash
python3 build.py     # 글 목록과 함께 이미지·페이지 누락을 점검
```
