#!/usr/bin/env python3
"""Xの最近のポストを data/x_posts.json に足して、サイトに反映する（このPCで1日1回動かす）。

使い方:
  python tools/update_x_posts.py --login   # 最初の1回だけ。開いたChromeでXにログインして、ウィンドウを閉じる
  python tools/update_x_posts.py           # 取得→振り分け→ビルド→commit→push（変化がなければ何もしない）
  python tools/update_x_posts.py --no-push # 取得と振り分けだけ（確認用）

しくみ:
  1. 専用のChromeプロファイル（ログイン済み）で https://x.com/aiASarichan を開き、本人のポストを集める
     （リポストは除く）。プロファイルは %LOCALAPPDATA%\\asari-site\\x-profile に置く（リポジトリには入れない）
  2. 本文・リンクカードに R-18 / R18 / 🔞 などがあるポストは r18 へ。それ以外は top の候補
  3. top の候補は、ログインしていないブラウザでXの公式埋め込みを実際に表示してみて、
     出なかったもの（センシティブ設定・削除済み）は embed_ng: true にして、サイトには出さない
  4. 変化があれば tools/build.py を動かし、data/x_posts.json と index.html・r18/index.html を commit して main に push
     （push = 本番反映。GitHub Actions がアップロードする）
ログは %LOCALAPPDATA%\\asari-site\\update_x_posts.log
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "x_posts.json"
ACCOUNT = "aiASarichan"
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "asari-site"
PROFILE = HOME / "x-profile"
LOG = HOME / "update_x_posts.log"
R18_RE = re.compile(r"R-?18|🔞|NSFW|成人向け", re.I)
JST = dt.timezone(dt.timedelta(hours=9))
CHECK_LIMIT = 15  # 埋め込みの表示を確かめる top 候補の数（新しい順）


def log(msg: str):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    HOME.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def status_id(url: str) -> int:
    m = re.search(r"/status/(\d+)", url)
    return int(m.group(1)) if m else 0


def open_profile(p, headless: bool):
    PROFILE.mkdir(parents=True, exist_ok=True)
    kw = dict(user_data_dir=str(PROFILE), headless=headless, locale="ja-JP",
              viewport={"width": 1100, "height": 1400})
    try:
        return p.chromium.launch_persistent_context(channel="chrome", **kw)
    except Exception:
        return p.chromium.launch_persistent_context(**kw)


CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def login():
    # 自動操作のChromeだとGoogleログインが「安全でないブラウザ」で弾かれるので、普通のChromeを同じプロファイルで開く
    PROFILE.mkdir(parents=True, exist_ok=True)
    print("開いたChromeでXにログインしてください。終わったらウィンドウを閉じてください。")
    subprocess.run([str(CHROME), f"--user-data-dir={PROFILE}", "--no-first-run",
                    "--no-default-browser-check", "https://x.com/login"])


SCRAPE_JS = """(account) => {
  const out = [];
  for (const a of document.querySelectorAll('article[data-testid="tweet"]')) {
    const social = a.querySelector('[data-testid="socialContext"]');
    if (social && /リポスト|reposted/i.test(social.innerText)) continue;   // リポストは除く
    const t = a.querySelector('a[href*="/status/"] time');
    if (!t) continue;
    const href = t.closest('a').getAttribute('href');
    if (!href.toLowerCase().startsWith('/' + account.toLowerCase() + '/status/')) continue;
    const withAlt = (el) => { if (!el) return ''; const c = el.cloneNode(true);
      c.querySelectorAll('img[alt]').forEach(i => i.replaceWith(document.createTextNode(i.alt)));
      return c.innerText; };
    const body = a.querySelector('[data-testid="tweetText"]');
    out.push({url: 'https://x.com' + href.replace(/\\/(photo|video|analytics).*$/, ''),
              time: t.getAttribute('datetime'),
              text: withAlt(body),
              all: withAlt(a)});
  }
  return out;
}"""


def scrape(p, scrolls: int = 6):
    ctx = open_profile(p, headless=True)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(f"https://x.com/{ACCOUNT}", wait_until="domcontentloaded")
    try:
        page.wait_for_selector('article[data-testid="tweet"]', timeout=30000)
    except Exception:
        shot = HOME / "last_error.png"
        page.screenshot(path=str(shot))
        ctx.close()
        raise SystemExit(f"ポストが読めません（ログインが切れた可能性。--login でログインし直す）。画面: {shot}")
    seen = {}
    for _ in range(scrolls):
        for it in page.evaluate(SCRAPE_JS, ACCOUNT):
            seen.setdefault(it["url"], it)
        page.mouse.wheel(0, 2500)
        page.wait_for_timeout(1500)
    ctx.close()
    return list(seen.values())


EMBED_HTML = """<!doctype html><meta charset="utf-8"><body>
<blockquote class="twitter-tweet" data-lang="ja" data-dnt="true" data-conversation="none"><a href="{url}"></a></blockquote>
<script async src="https://platform.twitter.com/widgets.js"></script></body>"""


def embed_check(browser, url: str):
    """ログインしていない人に、Xの公式埋め込みで表示されるか（センシティブ設定・削除済みは出ない）。
    戻り値は (表示されるか, 埋め込みに出ている文字。リンクカードのタイトルや絵文字も含む)"""
    page = browser.new_page()
    try:
        page.set_content(EMBED_HTML.format(url=url.replace("https://x.com/", "https://twitter.com/")))
        for _ in range(20):
            page.wait_for_timeout(500)
            h = page.evaluate("() => { const f = document.querySelector('iframe'); return f ? f.offsetHeight : 0; }")
            if h > 150:
                break
        if h <= 150:
            return False, ""
        frame = next((f for f in page.frames if "platform.twitter.com/embed" in f.url), None)
        txt = ""
        if frame:
            page.wait_for_timeout(1500)
            txt = frame.evaluate("""() => { const c = document.body.cloneNode(true);
              c.querySelectorAll('img[alt]').forEach(i => i.replaceWith(document.createTextNode(i.alt)));
              return c.innerText; }""")
            if re.search(r"見つかりません|センシティブ|not found|sensitive", txt, re.I):
                return False, txt
        return True, txt
    finally:
        page.close()


def fmt_date(iso: str) -> str:
    d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(JST)
    return f"{d.year}年{d.month}月{d.day}日"


def short_text(t: str) -> str:
    t = re.sub(r"https?://\S+", "", t).strip()
    first = next((ln.strip() for ln in t.splitlines() if ln.strip()), "")
    return first[:60] or "Xでポストを見る"


def update(no_push: bool):
    data = json.loads(DATA.read_text(encoding="utf-8"))
    data.setdefault("top", []); data.setdefault("r18", [])
    known = {p["url"]: p for kind in ("top", "r18") for p in data[kind]}

    with sync_playwright() as p:
        posts = scrape(p)
        log(f"取得 {len(posts)}件")
        added = []
        for it in posts:
            if it["url"] in known:
                # 登録済みでも、本文・リンクカードに R-18 などがあれば成人向けへ移す
                e = known[it["url"]]
                if e in data["top"] and R18_RE.search(it["all"]):
                    data["top"].remove(e); data["r18"].append(e)
                    log(f"成人向けへ移す: {e['url']} {e['text']}")
                continue
            kind = "r18" if R18_RE.search(it["all"]) else "top"
            entry = {"url": it["url"], "text": short_text(it["text"]), "date": fmt_date(it["time"])}
            data[kind].append(entry)
            known[it["url"]] = entry
            added.append((kind, entry))
        # top の新しい候補から順に、埋め込みが出るか確かめる（まだ確かめていないものだけ）
        browser = p.chromium.launch()
        checked = 0
        for e in sorted(data["top"], key=lambda e: status_id(e["url"]), reverse=True):
            if checked >= CHECK_LIMIT:
                break
            checked += 1
            if "embed_checked" in e:
                continue
            ok, txt = embed_check(browser, e["url"])
            e["embed_checked"] = dt.date.today().isoformat()
            if not ok:
                e["embed_ng"] = True
                log(f"埋め込みに出ないので外す: {e['url']} {e['text']}")
            elif R18_RE.search(txt):
                data["top"].remove(e); data["r18"].append(e)
                checked -= 1  # 全年齢の枠を1つ空けたので、もう1件確かめる
                log(f"成人向けへ移す（埋め込みに R-18 など）: {e['url']} {e['text']}")
        browser.close()

    for kind in ("top", "r18"):
        data[kind].sort(key=lambda e: status_id(e["url"]), reverse=True)
    new_s = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if new_s == DATA.read_text(encoding="utf-8"):
        log("変化なし")
        return
    DATA.write_text(new_s, encoding="utf-8")
    for kind, e in added:
        log(f"追加 [{kind}] {e['date']} {e['text']} {e['url']}")

    subprocess.run([sys.executable, "tools/build.py"], cwd=ROOT, check=True, capture_output=True)
    if no_push:
        log("--no-push のため commit・push はしない")
        return
    files = ["data/x_posts.json", "index.html", "r18/index.html"]
    subprocess.run(["git", "add", *files], cwd=ROOT, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        log("commit するものなし")
        return
    msg = f"Xのポストを自動更新（{len(added)}件追加）\n\ntools/update_x_posts.py による自動更新"
    subprocess.run(["git", "commit", "-m", msg, "--", *files], cwd=ROOT, check=True)
    subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"], cwd=ROOT, check=True)
    subprocess.run(["git", "push", "origin", "main"], cwd=ROOT, check=True)
    log("push しました")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args()
    if a.login:
        login()
    else:
        try:
            update(a.no_push)
        except SystemExit as e:
            log(f"失敗: {e}")
            raise
        except Exception as e:
            log(f"失敗: {e!r}")
            raise


if __name__ == "__main__":
    main()
