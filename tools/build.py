#!/usr/bin/env python3
"""キャラ個別ページ（chara/<id>/index.html）を data/characters.json から作る。

使い方:  python3 tools/build.py
- サンプル画像は img/gallery/<id>/ に .webp / .jpg / .png を置くと、ファイル名順に自動で載る
- main に push すると GitHub Actions でもこのスクリプトが動くので、実行し忘れても反映される
- 個別ページは全年齢。成人向けの画像は置かないこと
- 成人向けの r18/index.html と r18/chara/<id>/index.html もここで作る（画像はサーバーに直接。tools/upload_r18.py）
"""
import html
import json
from urllib.parse import quote
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "characters.json"
CSS_VERSION = "15"  # style.css を変えたら上げる
# pixiv の「タイトル・キャプション」検索。作品タイトルにキャラ名（スペースなし）が入っている前提
PIXIV_SEARCH = "https://www.pixiv.net/tags/{q}/artworks?s_mode=s_tc"
IMG_EXT = {".webp", ".jpg", ".jpeg", ".png"}

FONTS = "https://fonts.googleapis.com/css2?family=Zen+Antique&display=swap"


def tachie(c, base: str = "") -> str:
    """全年齢の立ち絵 img/<id>.webp。img_v があれば ?v= を付けて古い画像が残らないようにする"""
    v = f"?v={c['img_v']}" if c.get("img_v") else ""
    return f"{base}img/{c['id']}.webp{v}"


def e(s: str) -> str:
    return html.escape(s, quote=True)


def gallery_files(cid: str):
    d = ROOT / "img" / "gallery" / cid
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.suffix.lower() in IMG_EXT)


# ----- サンプルボイス -----
AUDIO_EXT = (".mp3", ".m4a", ".ogg")

VOICE_JS = """<script>
  // サンプルボイス：ボタンで再生／停止（同時に鳴るのは1つだけ）
  (function () {
    var list = document.querySelector(".voice-list");
    if (!list) return;
    var audio = new Audio(), current = null;
    function stop() { audio.pause(); if (current) { current.classList.remove("is-playing"); current.setAttribute("aria-pressed", "false"); } current = null; }
    audio.addEventListener("ended", stop);
    function bind(btn) {
      btn.addEventListener("click", function () {
        if (current === btn) { stop(); return; }
        stop(); audio.src = btn.dataset.src; audio.play();
        current = btn; btn.classList.add("is-playing"); btn.setAttribute("aria-pressed", "true");
      });
    }
    var manifest = list.dataset.manifest;
    if (!manifest) { list.querySelectorAll(".voice-play").forEach(bind); return; }
    // 成人向け：サーバーの list.json にある音声だけ表示
    fetch(manifest, { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .catch(function () { return []; })
      .then(function (files) {
        var shown = 0;
        list.querySelectorAll("li").forEach(function (li) {
          var btn = li.querySelector(".voice-play");
          var name = btn.dataset.src.split("/").pop();
          if (files.indexOf(name) >= 0) { li.hidden = false; bind(btn); shown++; }
        });
        if (shown) document.getElementById("voice-empty").hidden = true;
      });
  })();
</script>"""


def voice_audio_file(cid: str, vid: str):
    for ext in AUDIO_EXT:
        f = ROOT / "audio" / cid / f"{vid}{ext}"
        if f.exists():
            return f
    return None


def voice_items(voices, src_of, hidden=False) -> str:
    rows = []
    for v in voices:
        src = src_of(v)
        if not src:
            continue
        hid = " hidden" if hidden else ""
        rows.append(
            f'      <li{hid}><button type="button" class="voice-play" data-src="{e(src)}" aria-pressed="false">'
            f'<span class="voice-icon" aria-hidden="true"></span><span class="voice-label">再生</span></button>'
            f'<p class="voice-line">「{e(v["line"])}」</p></li>')
    return "\n".join(rows)


def voice_section(c) -> str:
    cid = c["id"]

    def src_of(v):
        f = voice_audio_file(cid, v["id"])
        return f"../../audio/{cid}/{f.name}" if f else None

    items = voice_items(c.get("voices", []), src_of)
    credit = f'\n    <p class="voice-credit">音声：{e(c["voice_credit"])}</p>' if c.get("voice_credit") else ""
    body = f'    <ul class="voice-list">\n{items}\n    </ul>' if items else '    <p class="gallery-empty">ボイスは準備中です。</p>'
    return f"""  <section class="voice-sec">
    <h2 class="feature-title">サンプルボイス</h2>
{body}{credit}
  </section>

"""


def r18_voice_section(c) -> str:
    cid = c["id"]
    items = voice_items(c.get("r18_voices", []), lambda v: f"../../audio/{cid}/{v['id']}.mp3", hidden=True)
    credit = f'\n      <p class="voice-credit">音声：{e(c["voice_credit"])}</p>' if c.get("voice_credit") else ""
    return f"""    <section class="voice-sec">
      <h2 class="feature-title">成人向けサンプルボイス</h2>
      <ul class="voice-list" data-manifest="../../audio/{cid}/list.json">
{items}
      </ul>
      <p class="gallery-empty" id="voice-empty">ボイスは準備中です。</p>{credit}
    </section>

"""


def page(c, prev_c, next_c) -> str:
    cid = c["id"]
    files = gallery_files(cid)
    intro = "\n".join(f"        <p>{e(p)}</p>" for p in c["intro"])
    profile = "\n".join(
        f"        <div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in c["profile"])
    q = c["name"].replace(" ", "")
    if c.get("pixiv"):  # 個別にURLを指定したときはそちらを優先
        pixiv_url = c["pixiv"]
    else:
        pixiv_url = PIXIV_SEARCH.format(q=quote(q))
    pixiv_label = f"pixivで「{q}」のイラストを見る"

    if files:
        items = "\n".join(
            f'      <li><button type="button" class="g-item" data-src="../../img/gallery/{cid}/{e(p.name)}">'
            f'<img src="../../img/gallery/{cid}/{e(p.name)}" alt="{e(c["name"])}のイラスト {i}" loading="lazy"></button></li>'
            for i, p in enumerate(files, 1))
        gallery = f'    <ul class="gallery">\n{items}\n    </ul>'
    else:
        gallery = '    <p class="gallery-empty">サンプル画像は準備中です。</p>'

    pager = []
    if prev_c:
        pager.append(f'<a class="pager-prev" href="../{prev_c["id"]}/"><span>前のキャラクター</span>{e(prev_c["name"])}</a>')
    if next_c:
        pager.append(f'<a class="pager-next" href="../{next_c["id"]}/"><span>次のキャラクター</span>{e(next_c["name"])}</a>')

    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<!-- このファイルは tools/build.py が自動で作っています。直接編集せず data/characters.json を直してください -->
<title>{e(c["name"])} | あさりちゃんの部屋</title>
<meta name="description" content="{e(c["desc"])}">
<meta property="og:title" content="{e(c["name"])} | あさりちゃんの部屋">
<meta property="og:description" content="{e(c["desc"])}">
<meta property="og:image" content="https://aiasar.com/img/{cid}.webp">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="https://aiasar.com/chara/{cid}/">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="../../style.css?v={CSS_VERSION}">
</head>
<body>

<header class="site-header">
  <div class="wrap">
    <p class="site-title"><a href="../../">あさりちゃんの部屋</a></p>
    <nav class="site-nav"><a href="../">キャラクター一覧</a></nav>
  </div>
</header>

<main class="wrap chara-page">

  <section class="chara-hero">
    <img class="chara-main" src="{tachie(c, "../../")}" alt="{e(c["name"])}の立ち絵">
    <div class="chara-info">
      <p class="kana">{e(c["kana"])}</p>
      <h1 class="name">{e(c["name"])}</h1>
      <p class="roman">{e(c["roman"])}</p>
      <p class="catch">{e(c["catch"])}</p>
      <div class="intro">
{intro}
      </div>
      <dl class="profile-list">
{profile}
      </dl>
      <a class="pixiv-button" href="{e(pixiv_url)}" target="_blank" rel="noopener">{e(pixiv_label)}</a>
    </div>
  </section>

{voice_section(c)}  <section class="gallery-sec">
    <h2 class="feature-title">ギャラリー</h2>
{gallery}
  </section>

  <nav class="chara-pager" aria-label="ほかのキャラクター">
    {"".join(pager)}
  </nav>

</main>

<dialog class="viewer" aria-label="拡大表示">
  <img alt="">
  <button type="button" class="viewer-close">閉じる</button>
</dialog>

<footer class="site-footer">
  <div class="wrap">
    <p><a class="adult-link" href="../../r18/">成人向けコンテンツ（18歳以上）</a></p>
    <p>&copy; あさりちゃんの部屋</p>
  </div>
</footer>

{VOICE_JS}
<script>
  // サンプル画像をタップすると拡大表示（背景タップ・閉じる・Escで閉じる）
  (function () {{
    var dlg = document.querySelector(".viewer");
    if (!dlg || !dlg.showModal) return;
    var img = dlg.querySelector("img");
    document.querySelectorAll(".g-item").forEach(function (b) {{
      b.addEventListener("click", function () {{
        img.src = b.dataset.src; img.alt = b.querySelector("img").alt;
        dlg.showModal();
      }});
    }});
    dlg.addEventListener("click", function (ev) {{ if (ev.target !== img) dlg.close(); }});
  }})();
</script>
</body>
</html>
"""


# ======================================================================
# 成人向け（r18/）のページ
#   - r18/index.html            … 年齢確認 → キャラ一覧
#   - r18/chara/<id>/index.html … 年齢確認 → キャラ紹介＋成人向けサンプル
# 成人向けの画像は GitHub に置かない（公開リポジトリのため）。
# サーバーの r18/img/<id>/ に tools/upload_r18.py で直接アップロードし、
# 同じ場所の list.json をページが読み込んで並べる。
# ======================================================================

GATE_HEAD = """<script>
  // 前回「はい」を押していれば、描画前にロックを外す（ゲートが一瞬出るのを防ぐ）
  (function () {
    try {
      var until = Number(localStorage.getItem("ageOkUntil") || 0);
      if (until > Date.now()) document.documentElement.classList.remove("gate-locked");
    } catch (e) { /* 保存できない環境では毎回確認 */ }
  })();
</script>"""

GATE_BODY = """<!-- ===== 年齢確認ゲート ===== -->
<section id="age-gate" role="dialog" aria-labelledby="gate-title">
  <div class="gate-card">
    <div class="gate-badge">R-18</div>
    <h1 id="gate-title">年齢確認</h1>
    <p>この先には、18歳未満の方の閲覧に適さない内容が含まれています。</p>
    <p>あなたは18歳以上ですか？</p>
    <p class="note">登場人物はすべて18歳以上です。</p>
    <div class="gate-buttons">
      <button id="gate-yes" type="button">はい（18歳以上）</button>
      <a id="gate-no" href="{top}">いいえ（トップに戻る）</a>
    </div>
    <label class="gate-remember">
      <input type="checkbox" id="gate-remember" checked>
      30日間この確認を表示しない
    </label>
    <noscript><p class="note">このページの閲覧にはJavaScriptを有効にしてください。</p></noscript>
  </div>
</section>"""

GATE_SCRIPT = """<script>
  document.getElementById("gate-yes").addEventListener("click", function () {
    if (document.getElementById("gate-remember").checked) {
      try { localStorage.setItem("ageOkUntil", String(Date.now() + 30 * 864e5)); } catch (e) {}
    }
    document.documentElement.classList.remove("gate-locked");
    window.scrollTo(0, 0);
  });
</script>"""


def r18_head(title: str, css: str) -> str:
    return f"""<!doctype html>
<html lang="ja" class="gate-locked">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<!-- このファイルは tools/build.py が自動で作っています。直接編集せず data/characters.json を直してください -->
<title>{e(title)}</title>
<meta name="robots" content="noindex, nofollow, noimageindex">
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="{css}style.css?v={CSS_VERSION}">
{GATE_HEAD}
</head>
<body>
"""


# ======================================================================
# キャラクター図鑑：トップは「ランダムで1人」、全員は一覧ページ（chara/ と r18/chara/）
# ======================================================================

def chara_card(c, img: str, href: str, more: str, desc: str, indent: str = "    ", fallback: str = "") -> str:
    onerr = f' onerror="this.onerror=null;this.src=\'{fallback}\'"' if fallback else ""
    i = indent
    return f"""{i}<article class="profile" id="{c['id']}">
{i}  <img src="{img}"{onerr} alt="{e(c['name'])}の立ち絵" loading="lazy">
{i}  <div class="profile-text">
{i}    <h3 class="name"><a href="{href}">{e(c['name'])}</a></h3>
{i}    <p class="roman">{e(c['roman'])}</p>
{i}    <p class="catch">{e(c['catch'])}</p>
{i}    <p class="desc">{e(desc)}</p>
{i}    <a class="more" href="{href}">{e(more)}</a>
{i}  </div>
{i}</article>"""


def featured_block(chars, img_of, fallback_of, href_of, desc_of, more: str,
                   list_href: str, list_note: str, indent: str = "    ") -> str:
    """ランダムで1人だけ表示する。JSが無い環境では先頭のキャラがそのまま出る"""
    first = chars[0]
    card = chara_card(first, img_of(first), href_of(first), more, desc_of(first),
                      indent, fallback_of(first)).replace('class="profile"', 'class="profile featured"', 1) \
        .replace(f'id="{first["id"]}"', 'id="featured-chara"', 1)
    data = json.dumps([{"name": c["name"], "roman": c["roman"], "catch": c["catch"], "desc": desc_of(c),
                        "img": img_of(c), "fb": fallback_of(c), "href": href_of(c)} for c in chars],
                      ensure_ascii=False).replace("</", "<\\/")
    i = indent
    return f"""{card}
{i}<script>
{i}  // 表示のたびにランダムで1人を選ぶ
{i}  (function () {{
{i}    var list = {data};
{i}    var c = list[Math.floor(Math.random() * list.length)];
{i}    var a = document.getElementById("featured-chara"); if (!a) return;
{i}    var img = a.querySelector("img");
{i}    img.onerror = c.fb ? function () {{ img.onerror = null; img.src = c.fb; }} : null;
{i}    img.src = c.img; img.alt = c.name + "の立ち絵";
{i}    a.querySelectorAll("a").forEach(function (x) {{ x.href = c.href; }});
{i}    a.querySelector(".name a").textContent = c.name;
{i}    a.querySelector(".roman").textContent = c.roman;
{i}    a.querySelector(".catch").textContent = c.catch;
{i}    a.querySelector(".desc").textContent = c.desc;
{i}  }})();
{i}</script>
{i}<a class="pickup-link chara-list-link" href="{list_href}"><span class="c-name">キャラクター一覧を見る</span><span class="c-note">{e(list_note)}</span></a>"""


def top_chara_block(chars) -> str:
    return featured_block(
        chars,
        img_of=lambda c: tachie(c),
        fallback_of=lambda c: "",
        href_of=lambda c: f"chara/{c['id']}/",
        desc_of=lambda c: c["desc"],
        more="プロフィールとギャラリーを見る",
        list_href="chara/", list_note=f"全{len(chars)}人のプロフィール")


def chara_list_page(chars) -> str:
    cards = "\n".join(chara_card(c, tachie(c, "../"), f"{c['id']}/",
                                 "プロフィールとギャラリーを見る", c["desc"]) for c in chars)
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<!-- このファイルは tools/build.py が自動で作っています。直接編集せず data/characters.json を直してください -->
<title>キャラクター一覧 | あさりちゃんの部屋</title>
<meta name="description" content="あさりちゃんの部屋のオリジナルキャラクター{len(chars)}人のプロフィール">
<link rel="canonical" href="https://aiasar.com/chara/">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="../style.css?v={CSS_VERSION}">
</head>
<body>

<header class="site-header">
  <div class="wrap">
    <p class="site-title"><a href="../">あさりちゃんの部屋</a></p>
    <nav class="site-nav"><a href="../">トップへ</a></nav>
  </div>
</header>

<main class="wrap">
  <section id="chara">
    <h2 class="feature-title">キャラクター一覧</h2>
    <p class="feature-lead">全{len(chars)}人。名前を押すとプロフィールとギャラリーが見られます。</p>
{cards}
  </section>
</main>

<footer class="site-footer">
  <div class="wrap"><p><a href="../">トップへ戻る</a></p><p>&copy; あさりちゃんの部屋</p></div>
</footer>

</body>
</html>
"""


def _r18_img(c, base: str) -> str:
    return f"{base}img/top/{c['id']}.webp"


def r18_index(chars) -> str:
    block = featured_block(
        chars,
        img_of=lambda c: _r18_img(c, ""),
        fallback_of=lambda c: tachie(c, "../"),
        href_of=lambda c: f"chara/{c['id']}/",
        desc_of=lambda c: c.get("r18_desc") or c["desc"],
        more="成人向けサンプルを見る",
        list_href="chara/", list_note=f"全{len(chars)}人の成人向けサンプル")
    return r18_head("成人向けコンテンツ | あさりちゃんの部屋", "../") + GATE_BODY.format(top="../") + f"""

<div id="site">
  <header class="site-header">
    <div class="wrap">
      <p class="site-title"><a href="./">あさりちゃんの部屋 <span class="r18-mark">R-18</span></a></p>
      <nav class="site-nav"><a href="../">全年齢のトップへ</a></nav>
    </div>
  </header>

  <main class="wrap">
    <section id="chara">
      <h2 class="feature-title">キャラクター大図鑑 R-18</h2>
      <p class="feature-lead">表示のたびに、ランダムで1人を紹介しています。</p>
{block}
      <a class="pickup-link" href="pickup/"><span class="c-name">ランダムピックアップ</span><span class="c-note">pixivのイラストを1枚ずつ表示。タップで作品ページへ</span></a>
    </section>
{x_embed_block(x_posts(), "Xの最近のポスト", indent="    ")}  </main>

  <footer class="site-footer">
    <div class="wrap"><p><a class="adult-link" href="../">全年齢のトップへ戻る</a></p><p>&copy; あさりちゃんの部屋</p></div>
  </footer>
</div>

{GATE_SCRIPT}
</body>
</html>
"""


def r18_list_page(chars) -> str:
    cards = "\n".join(chara_card(c, _r18_img(c, "../"), f"{c['id']}/", "成人向けサンプルを見る",
                                 c.get("r18_desc") or c["desc"], indent="    ",
                                 fallback=tachie(c, "../../")) for c in chars)
    return r18_head("キャラクター一覧（R-18） | あさりちゃんの部屋", "../../") + GATE_BODY.format(top="../../") + f"""

<div id="site">
  <header class="site-header">
    <div class="wrap">
      <p class="site-title"><a href="../">あさりちゃんの部屋 <span class="r18-mark">R-18</span></a></p>
      <nav class="site-nav"><a href="../">R-18のトップへ</a></nav>
    </div>
  </header>

  <main class="wrap">
    <section id="chara">
      <h2 class="feature-title">キャラクター一覧 R-18</h2>
      <p class="feature-lead">全{len(chars)}人。名前を押すと成人向けサンプルが見られます。</p>
{cards}
    </section>
  </main>

  <footer class="site-footer">
    <div class="wrap"><p><a class="adult-link" href="../">R-18のトップへ</a> ／ <a class="adult-link" href="../../">全年齢のトップへ</a></p><p>&copy; あさりちゃんの部屋</p></div>
  </footer>
</div>

{GATE_SCRIPT}
</body>
</html>
"""


def inject_top_chara(chars):
    idx = ROOT / "index.html"
    s = idx.read_text(encoding="utf-8")
    new = _re.sub(r"<!-- CHARA:START -->.*?<!-- CHARA:END -->",
                  lambda m: "<!-- CHARA:START -->\n" + top_chara_block(chars) + "\n    <!-- CHARA:END -->",
                  s, flags=_re.S)
    if new != s:
        idx.write_text(new, encoding="utf-8")


def r18_page(c, prev_c, next_c) -> str:
    cid = c["id"]
    intro_src = c.get("r18_intro") or c["intro"]
    intro = "\n".join(f"        <p>{e(p)}</p>" for p in intro_src)
    profile = "\n".join(
        f"        <div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in c["profile"])
    q = c["name"].replace(" ", "")
    pixiv_url = c.get("pixiv") or PIXIV_SEARCH.format(q=quote(q))
    pager = []
    if prev_c:
        pager.append(f'<a class="pager-prev" href="../{prev_c["id"]}/"><span>前のキャラクター</span>{e(prev_c["name"])}</a>')
    if next_c:
        pager.append(f'<a class="pager-next" href="../{next_c["id"]}/"><span>次のキャラクター</span>{e(next_c["name"])}</a>')

    return r18_head(f"{c['name']}（R-18） | あさりちゃんの部屋", "../../../") + GATE_BODY.format(top="../../../") + f"""

<div id="site">
  <header class="site-header">
    <div class="wrap">
      <p class="site-title"><a href="../../">あさりちゃんの部屋 <span class="r18-mark">R-18</span></a></p>
      <nav class="site-nav"><a href="../">キャラクター一覧</a></nav>
    </div>
  </header>

  <main class="wrap chara-page">
    <section class="chara-hero">
      <img class="chara-main" src="../../img/top/{cid}.webp" onerror="this.onerror=null;this.src='{tachie(c, "../../../")}'" alt="{e(c["name"])}の立ち絵">
      <div class="chara-info">
        <p class="kana">{e(c["kana"])}</p>
        <h1 class="name">{e(c["name"])}</h1>
        <p class="roman">{e(c["roman"])}</p>
        <p class="catch">{e(c["catch"])}</p>
        <div class="intro">
{intro}
        </div>
        <dl class="profile-list">
{profile}
        </dl>
        <a class="pixiv-button" href="{e(pixiv_url)}" target="_blank" rel="noopener">pixivで「{e(q)}」のイラストを見る</a>
      </div>
    </section>

{r18_voice_section(c)}    <section class="gallery-sec">
      <h2 class="feature-title">成人向けサンプル</h2>
      <ul class="gallery" id="r18-gallery" data-dir="../../img/{cid}/"></ul>
      <p class="gallery-empty" id="r18-empty">サンプル画像は準備中です。</p>
    </section>

    <nav class="chara-pager" aria-label="ほかのキャラクター">
      {"".join(pager)}
    </nav>
  </main>

  <footer class="site-footer">
    <div class="wrap"><p><a class="adult-link" href="../../../">全年齢のトップへ戻る</a></p><p>&copy; あさりちゃんの部屋</p></div>
  </footer>
</div>

<dialog class="viewer" aria-label="拡大表示">
  <img alt="">
  <button type="button" class="viewer-close">閉じる</button>
</dialog>

{GATE_SCRIPT}
{VOICE_JS}
<script>
  // サーバーの r18/img/<id>/list.json を読み込んで、サンプル画像を並べる
  (function () {{
    var ul = document.getElementById("r18-gallery");
    var empty = document.getElementById("r18-empty");
    var dir = ul.dataset.dir;
    var dlg = document.querySelector(".viewer");
    var big = dlg.querySelector("img");
    fetch(dir + "list.json", {{ cache: "no-cache" }})
      .then(function (r) {{ return r.ok ? r.json() : []; }})
      .catch(function () {{ return []; }})
      .then(function (files) {{
        if (!files.length) return;
        empty.hidden = true;
        files.forEach(function (name, i) {{
          var li = document.createElement("li");
          var b = document.createElement("button");
          b.type = "button"; b.className = "g-item";
          var img = document.createElement("img");
          img.src = dir + name; img.loading = "lazy";
          img.alt = {json.dumps(c["name"])} + "の成人向けイラスト " + (i + 1);
          b.appendChild(img); li.appendChild(b); ul.appendChild(li);
          b.addEventListener("click", function () {{
            big.src = img.src; big.alt = img.alt;
            if (dlg.showModal) dlg.showModal();
          }});
        }});
      }});
    dlg.addEventListener("click", function (ev) {{ if (ev.target !== big) dlg.close(); }});
  }})();
</script>
</body>
</html>
"""


# ======================================================================
# ランダムピックアップ（成人向け側：r18/pickup/index.html）
#   サーバーの r18/img/pickup/<pixiv作品ID>.webp から1枚をランダムに表示し、
#   タップで https://www.pixiv.net/artworks/<作品ID> を開く。
#   画像は GitHub に入れず tools/upload_r18.py で送る（list.json を読み込んで並べる）。
# ======================================================================

def r18_pickup_page() -> str:
    return r18_head("ランダムピックアップ（R-18） | あさりちゃんの部屋", "../../") + GATE_BODY.format(top="../../") + """

<div id="site">
  <header class="site-header">
    <div class="wrap">
      <p class="site-title"><a href="../">あさりちゃんの部屋 <span class="r18-mark">R-18</span></a></p>
      <nav class="site-nav"><a href="../">キャラクター一覧</a></nav>
    </div>
  </header>

  <main class="wrap pickup">
    <h1 class="feature-title">ランダムピックアップ</h1>
    <p class="feature-lead">pixivに投稿したイラストから、1枚をランダムに表示しています。絵をタップするとpixivで開きます。</p>

    <a class="pickup-card" id="pick" href="https://www.pixiv.net/users/7204909" target="_blank" rel="noopener" hidden>
      <img id="pick-img" alt="">
    </a>
    <p class="pickup-hint" id="pick-hint" hidden>タップでpixivの作品ページへ</p>
    <button type="button" class="pickup-next" id="pick-next" hidden>ほかの絵を見る</button>
    <p class="gallery-empty" id="pick-empty">イラストは準備中です。</p>
  </main>

  <footer class="site-footer">
    <div class="wrap"><p><a class="adult-link" href="../../">全年齢のトップへ戻る</a></p><p>&copy; あさりちゃんの部屋</p></div>
  </footer>
</div>

""" + GATE_SCRIPT + """
<script>
  (function () {
    var dir = "../img/pickup/";
    fetch(dir + "list.json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .catch(function () { return []; })
      .then(function (files) {
        // ファイル名（<作品ID>.webp）から作品IDを取り出す
        var items = files.map(function (f) { return { id: String(f).split(".")[0], src: dir + f }; })
                         .filter(function (it) { return /^\\d+$/.test(it.id); });
        if (!items.length) return;
        // シャッフルして順に見せる（一巡するまで同じ絵は出ない）
        for (var i = items.length - 1; i > 0; i--) {
          var j = Math.floor(Math.random() * (i + 1)); var t = items[i]; items[i] = items[j]; items[j] = t;
        }
        var pos = 0;
        var a = document.getElementById("pick"), img = document.getElementById("pick-img");
        var next = document.getElementById("pick-next");
        function show() {
          var it = items[pos % items.length];
          img.src = it.src; img.alt = "pixiv作品 " + it.id;
          a.href = "https://www.pixiv.net/artworks/" + it.id;
          var pre = new Image(); pre.src = items[(pos + 1) % items.length].src;  // 次の絵を先読み
        }
        document.getElementById("pick-empty").hidden = true;
        a.hidden = false; document.getElementById("pick-hint").hidden = false;
        next.hidden = items.length < 2;
        next.addEventListener("click", function () { pos++; show(); });
        show();
      });
  })();
</script>
</body>
</html>
"""


# ======================================================================
# Xのポスト埋め込み（data/x_posts.json）
#   top と r18 をまとめて新しい順に並べ、先頭から top_limit 件を
#   index.html の <!-- X_POSTS:START --> 〜 <!-- X_POSTS:END --> の間と
#   r18/index.html のキャラ一覧の下の両方に入れる（どちらも同じポストが出る）
# ======================================================================
import re as _re

X_DATA = ROOT / "data" / "x_posts.json"


def _x_status_id(p) -> int:
    m = _re.search(r"/status/(\d+)", p["url"])
    return int(m.group(1)) if m else 0


def x_posts():
    if not X_DATA.exists():
        return []
    data = json.loads(X_DATA.read_text(encoding="utf-8"))
    posts = [p for kind in ("top", "r18") for p in data.get(kind, []) if p.get("url")]
    posts.sort(key=_x_status_id, reverse=True)  # ポストIDは投稿順に大きくなる
    return posts[: int(data.get("top_limit", 5))]  # 最新の数件だけ


def x_embed_block(posts, heading: str, indent: str = "  ") -> str:
    """Xのタイムライン埋め込み（ページを開くたびにXが最新のポストを出すので、手で更新しなくてよい）。
    埋め込みが表示されない環境（Xの不調・ブロッカーなど）では、data/x_posts.json の最新数件を代わりに出す"""
    quotes = "\n".join(
        f'{indent}      <blockquote class="twitter-tweet" data-lang="ja" data-dnt="true" data-conversation="none">'
        f'<p>{e(p.get("text") or "Xでポストを見る")}</p>'
        f'<a href="{e(p["url"].replace("https://x.com/", "https://twitter.com/"))}">{e(p.get("date") or "Xで見る")}</a></blockquote>'
        for p in posts)
    i = indent
    return f"""{i}<section id="x-posts" class="wrap x-posts">
{i}  <h2 class="feature-title">{e(heading)}</h2>
{i}  <div class="x-timeline">
{i}    <a class="twitter-timeline" data-lang="ja" data-dnt="true" data-height="900" data-chrome="noheader nofooter" href="https://twitter.com/aiASarichan">@aiASarichan のポスト</a>
{i}  </div>
{i}  <div class="x-posts-list" hidden>
{quotes}
{i}  </div>
{i}  <p class="x-posts-more"><a href="https://x.com/aiASarichan" target="_blank" rel="noopener">Xでもっと見る（@aiASarichan）</a></p>
{i}<script>
{i}  // ダークモードなら埋め込みも暗い表示に。タイムラインが8秒たっても出なければ、登録済みのポストに切り替える
{i}  (function () {{
{i}    var dark = window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches;
{i}    if (dark) document.querySelectorAll(".twitter-timeline, .twitter-tweet").forEach(function (q) {{ q.setAttribute("data-theme", "dark"); }});
{i}    var s = document.createElement("script");
{i}    s.src = "https://platform.twitter.com/widgets.js"; s.async = true; s.charset = "utf-8";
{i}    document.body.appendChild(s);
{i}    setTimeout(function () {{
{i}      var box = document.querySelector(".x-timeline");
{i}      var f = box && box.querySelector("iframe");
{i}      if (f && f.offsetHeight > 200) return;
{i}      var list = document.querySelector(".x-posts-list");
{i}      if (!list || !list.children.length) return;
{i}      box.hidden = true; list.hidden = false;
{i}      if (window.twttr && twttr.widgets) twttr.widgets.load(list);
{i}    }}, 8000);
{i}  }})();
{i}</script>
{i}</section>
"""


def inject_top_x_posts():
    idx = ROOT / "index.html"
    html_s = idx.read_text(encoding="utf-8")
    block = x_embed_block(x_posts(), "Xの最近のポスト")
    new = _re.sub(r"<!-- X_POSTS:START -->.*?<!-- X_POSTS:END -->",
                  lambda m: "<!-- X_POSTS:START -->\n" + block + "  <!-- X_POSTS:END -->",
                  html_s, flags=_re.S)
    if new != html_s:
        idx.write_text(new, encoding="utf-8")


# ======================================================================
# ゲーム紹介ページ（成人向け側：r18/game/<id>/index.html）
#   中身は data/game_<id>.json（5言語）。DLsite の作品ページから「公式サイト」としてリンクする先。
#   画像・PV はサーバーの r18/img/game-<id>/ に tools/upload_r18.py で直接送る
#   （例: upload_r18.ps1 E:\r18_gallery game-machikado。mp4 はそのまま送られる）
# ======================================================================

GAME_GATE_EXTRA = """    <p class="note gate-multi">Adults only (18+) / 仅限18岁以上 / 僅限18歲以上 / 18세 이상만</p>
"""


def game_lang_block(code: str, L: dict, g: dict) -> str:
    img = g["img_dir"]
    url = g["dlsite"] + (f"/?locale={L['locale']}" if L["locale"] else "")
    lead = "".join(f"<p>{e(x)}</p>" for x in L["lead"])
    story = "".join(f"<p>{e(x)}</p>" for x in L["story"])
    heroines = "\n".join(f"""        <li class="game-heroine">
          <img src="{img}{h['img']}.webp" alt="{e(h['name'])}" loading="lazy">
          <p class="gh-name">{e(h['name'])} <span>{e(h['meta'])}</span></p>
          <p class="gh-line">{e(h['line'])}</p>
        </li>""" for h in L["heroines"])
    feats = "".join(f"<li>{e(x)}</li>" for x in L["features"])
    shots = "".join(
        f'<button class="g-item game-shot" type="button" data-full="{img}s{i:02d}.webp">'
        f'<img src="{img}s{i:02d}.webp" alt="" loading="lazy"></button>' for i in range(1, 11))
    spec = "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in L["spec"])
    notes = "".join(f"<li>{e(x)}</li>" for x in L["notes"])
    buy = f"""<div class="game-buy">
        <p class="game-status">{e(L['status'])} <span class="game-price">{e(L['price'])}</span></p>
        <p class="game-sale" data-until="{g['sale_until']}" hidden>{e(L['sale'])}</p>
        <a class="game-buy-button" href="{e(url)}" target="_blank" rel="noopener">{e(L['buy'])}</a>
        <p class="game-trial">{e(L['trial'])}</p>
      </div>"""
    return f"""    <div class="game-lang" lang="{code}" data-lang="{code}" hidden>
      <section class="game-hero">
        <img class="game-key" src="{img}key.webp" alt="{e(L['title'])}">
        <h1 class="game-title">{e(L['title'])}</h1>
        <p class="game-catch">{e(L['catch'])}</p>
        <div class="game-lead">{lead}</div>
        {buy}
      </section>
      <section>
        <h2>{e(L['h_pv'])}</h2>
        <video class="game-pv" src="{img}pv.mp4" poster="{img}pv_poster.webp" controls playsinline preload="none"></video>
      </section>
      <section>
        <h2>{e(L['h_story'])}</h2>
        <div class="game-text">{story}</div>
      </section>
      <section>
        <h2>{e(L['h_heroines'])}</h2>
        <ul class="game-heroines">
{heroines}
        </ul>
      </section>
      <section>
        <h2>{e(L['h_features'])}</h2>
        <ul class="game-features">{feats}</ul>
      </section>
      <section>
        <h2>{e(L['h_shots'])}</h2>
        <div class="game-shots">{shots}</div>
      </section>
      <section>
        <h2>{e(L['h_lang'])}</h2>
        <p class="game-text">{e(L['lang_text'])}</p>
        <img class="game-langimg" src="{img}lang.webp" alt="" loading="lazy">
      </section>
      <section>
        <h2>{e(L['h_spec'])}</h2>
        <dl class="profile-list">{spec}</dl>
        <ul class="game-notes">{notes}</ul>
        {buy}
      </section>
    </div>
"""


def r18_game_page(g: dict) -> str:
    langs = g["langs"]
    switch = "".join(f'<button type="button" data-set-lang="{c}">{e(L["label"])}</button>' for c, L in langs.items())
    blocks = "".join(game_lang_block(c, L, g) for c, L in langs.items())
    ja = langs["ja"]
    gate = GATE_BODY.format(top="../../../").replace(
        '    <p class="note">登場人物はすべて18歳以上です。</p>\n',
        '    <p class="note">登場人物はすべて18歳以上です。</p>\n' + GAME_GATE_EXTRA)
    return r18_head(f"{ja['title']} | あさりちゃんの部屋", "../../../") + gate + f"""

<div id="site">
  <header class="site-header">
    <div class="wrap">
      <p class="site-title"><a href="../../">あさりちゃんの部屋 <span class="r18-mark">R-18</span></a></p>
      <nav class="game-langs" aria-label="Language">{switch}</nav>
    </div>
  </header>

  <main class="wrap game-page">
{blocks}  </main>

  <dialog class="viewer" id="viewer"><img id="viewer-img" alt=""><button class="viewer-close" type="button" id="viewer-close">×</button></dialog>

  <footer class="site-footer">
    <div class="wrap"><p><a class="adult-link" href="../../">あさりちゃんの部屋 R-18</a> ／ <a class="adult-link" href="../../../">全年齢のトップ</a></p><p>&copy; あさりちゃんの部屋</p></div>
  </footer>
</div>

{GATE_SCRIPT}
<script>
  // 言語の切り替え：?lang= → 前回の選択 → ブラウザの言語 → 日本語
  (function () {{
    var blocks = document.querySelectorAll(".game-lang");
    var btns = document.querySelectorAll("[data-set-lang]");
    function pick(code) {{
      var found = false;
      blocks.forEach(function (b) {{ var on = b.dataset.lang === code; b.hidden = !on; if (on) found = true; }});
      if (!found) return pick("ja");
      btns.forEach(function (b) {{ b.setAttribute("aria-pressed", b.dataset.setLang === code ? "true" : "false"); }});
      document.documentElement.lang = code;
      try {{ localStorage.setItem("gameLang", code); }} catch (e) {{}}
    }}
    function guess() {{
      var q = new URLSearchParams(location.search).get("lang");
      if (q) return q;
      try {{ var s = localStorage.getItem("gameLang"); if (s) return s; }} catch (e) {{}}
      var n = (navigator.language || "ja").toLowerCase();
      if (n.indexOf("ja") === 0) return "ja";
      if (n.indexOf("ko") === 0) return "ko";
      if (n.indexOf("zh") === 0) return /tw|hk|mo|hant/.test(n) ? "zh-Hant" : "zh-Hans";
      return "en";
    }}
    btns.forEach(function (b) {{ b.addEventListener("click", function () {{ pick(b.dataset.setLang); }}); }});
    pick(guess());

    // セール表示は期限まで
    document.querySelectorAll(".game-sale").forEach(function (el) {{
      if (Date.now() < Date.parse(el.dataset.until)) el.hidden = false;
    }});

    // スクリーンショットの拡大
    var v = document.getElementById("viewer"), vi = document.getElementById("viewer-img");
    document.querySelectorAll(".game-shot").forEach(function (b) {{
      b.addEventListener("click", function () {{ vi.src = b.dataset.full; v.showModal(); }});
    }});
    document.getElementById("viewer-close").addEventListener("click", function () {{ v.close(); }});
    v.addEventListener("click", function (ev) {{ if (ev.target === v) v.close(); }});
  }})();
</script>
</body>
</html>
"""


def build_games():
    for f in sorted((ROOT / "data").glob("game_*.json")):
        g = json.loads(f.read_text(encoding="utf-8"))
        out = ROOT / "r18" / "game" / g["id"] / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(r18_game_page(g), encoding="utf-8")
        print(f"built {out.relative_to(ROOT)}")


def main():
    chars = json.loads(DATA.read_text(encoding="utf-8"))["characters"]
    chars = [c for c in chars if not c.get("hidden")]  # hidden: true は下書き。サイトに出さない
    for i, c in enumerate(chars):
        prev_c = chars[i - 1] if i > 0 else None
        next_c = chars[i + 1] if i + 1 < len(chars) else None
        out = ROOT / "chara" / c["id"] / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(c, prev_c, next_c), encoding="utf-8")
        print(f"built {out.relative_to(ROOT)}  (gallery: {len(gallery_files(c['id']))}枚)")

        r18_out = ROOT / "r18" / "chara" / c["id"] / "index.html"
        r18_out.parent.mkdir(parents=True, exist_ok=True)
        r18_out.write_text(r18_page(c, prev_c, next_c), encoding="utf-8")

    (ROOT / "r18" / "index.html").write_text(r18_index(chars), encoding="utf-8")
    (ROOT / "r18" / "chara" / "index.html").write_text(r18_list_page(chars), encoding="utf-8")
    (ROOT / "chara" / "index.html").write_text(chara_list_page(chars), encoding="utf-8")
    inject_top_chara(chars)
    print("built r18/index.html・r18/chara/index.html・chara/index.html と各キャラのページ")

    inject_top_x_posts()
    print(f"index.html: Xのポスト {len(x_posts())}件")

    out = ROOT / "r18" / "pickup" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(r18_pickup_page(), encoding="utf-8")
    print("built r18/pickup/index.html")

    build_games()


if __name__ == "__main__":
    main()
