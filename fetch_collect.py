#!/usr/bin/env python3
"""0원 반복 수집 뼈대: RSS 수집 -> Gemini 무료 API 각색·검증 -> GitHub Issue 저장.
주제 선정 전 템플릿. config.json의 topic/rss와 prompts/collect_ko.md만 바꾸면 된다.
쿠팡 직접 크롤링 금지: coupang.com 요청은 코드에서 막는다.
"""
import argparse, json, os, re, sys, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))

def fetch(url):
    if "coupang.com" in url:
        raise ValueError("쿠팡 직접 접속 금지: 공개 커뮤니티/RSS만 수집")
    req = urllib.request.Request(url, headers={"User-Agent": "collect-factory/0.1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def collect_rss(urls, limit):
    per_source = []
    for url in urls:
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:
            print(f"[skip] {url}: {e}", file=sys.stderr); continue
        items = []
        entries = list(root.iter("item")) or list(root.iter("{http://www.w3.org/2005/Atom}entry"))
        for it in entries:
            def get(t):
                v = it.findtext(t) or it.findtext("{http://www.w3.org/2005/Atom}" + t) or ""
                return v.strip()
            link = get("link")
            if not link:
                el = it.find("{http://www.w3.org/2005/Atom}link")
                link = el.get("href", "") if el is not None else ""
            if get("title") and link:
                items.append({"title": get("title"), "link": link,
                              "date": get("pubDate") or get("updated") or get("published"),
                              "source": url})
        per_source.append(items)
    # 소스별 라운드로빈: 한 소스가 후보를 다 차지하지 않게
    out, i = [], 0
    while len(out) < limit and any(i < len(x) for x in per_source):
        for x in per_source:
            if i < len(x) and len(out) < limit:
                out.append(x[i])
        i += 1
    return out

def collect_hn(queries, limit):
    """SNS/커뮤니티: Hacker News Algolia (공개 API, 키 없음)"""
    import urllib.parse
    items = []
    for q in queries:
        url = "https://hn.algolia.com/api/v1/search_by_date?tags=story&hitsPerPage=10&query=" + urllib.parse.quote(q)
        try:
            data = json.loads(fetch(url))
        except Exception as e:
            print(f"[skip] HN {q}: {e}", file=sys.stderr); continue
        for h in data.get("hits", []):
            if h.get("title"):
                items.append({"title": h["title"],
                              "link": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                              "date": h.get("created_at", ""), "source": "Hacker News"})
    return items[:limit]

def collect_bluesky(queries, limit):
    """SNS: Bluesky 공개 API (키·로그인 없음, api.bsky.app 사용)"""
    import urllib.parse
    items = []
    for q in queries:
        url = "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts?sort=latest&limit=5&q=" + urllib.parse.quote(q)
        try:
            data = json.loads(fetch(url))
        except Exception as e:
            print(f"[skip] Bluesky {q}: {e}", file=sys.stderr); continue
        for post in data.get("posts", []):
            text = (post.get("record") or {}).get("text", "").strip()
            handle = (post.get("author") or {}).get("handle", "")
            rkey = post.get("uri", "").rsplit("/", 1)[-1]
            if text and handle:
                items.append({"title": text[:120].replace("\n", " "),
                              "link": f"https://bsky.app/profile/{handle}/post/{rkey}",
                              "date": (post.get("record") or {}).get("createdAt", ""),
                              "source": "Bluesky"})
    return items[:limit]

def gemini(prompt, models):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY 없음 (Actions Secrets에 등록)")
    last = None
    for attempt in range(3):
     for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            last = e; print(f"[gemini] {model} 시도{attempt+1} 실패: {e}", file=sys.stderr)
     if attempt < 2:
        import time; time.sleep(20 * (attempt + 1))
    raise last

def create_issue(title, body):
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        print("[issue] 로컬 실행이라 Issue 생략"); return
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues",
        data=json.dumps({"title": title, "body": body}).encode(),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        print("[issue]", json.load(r)["html_url"])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="수집만, Gemini 호출 안 함")
    ap.add_argument("--no-issue", action="store_true")
    a = ap.parse_args()
    cfg = json.load(open("config.json", encoding="utf-8"))
    items = collect_rss(cfg["rss"], cfg["candidate_limit"]) + collect_hn(cfg.get("hn_queries", []), 6) + collect_bluesky(cfg.get("bluesky_queries", []), 6)
    today = datetime.now(KST).strftime("%Y-%m-%d")
    lines = [f"# [{cfg['topic']}] {today} · 후보 {len(items)}건", ""]
    for i, it in enumerate(items, 1):
        lines += [f"## {i}. {it['title']}", f"- 출처: {it['link']}", f"- 날짜: {it['date']}", ""]
    body = "\n".join(lines)
    if not a.dry_run and items:
        prompt = open(cfg["prompt_file"], encoding="utf-8").read() + "\n\n후보:\n" + body
        try:
            body = gemini(prompt, cfg["models"])
        except Exception as e:
            print(f"[gemini] 최종 실패, 원본 목록으로 대체: {e}", file=sys.stderr)
            body = "Gemini 정리 실패(일시적 오류)로 수집 원본 목록을 그대로 올립니다.\n\n" + body
        # 검증: 출처 URL이 하나라도 남았는지
        if not re.search(r"https?://", body):
            raise RuntimeError("검증 실패: 결과에 출처 URL 없음")
    os.makedirs("drafts", exist_ok=True)
    open(f"drafts/{today}.md", "w", encoding="utf-8").write(body)
    print(body[:2000])
    if not a.no_issue:
        create_issue(f"[{cfg['topic']}] {today} · {len(items)}건", body)

if __name__ == "__main__":
    main()
