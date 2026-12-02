"""Static SEO pages for kirei-ne.com, generated from data/*.json.

Pages (all /<path>/index.html):
  /<group>/                     nationwide page per treatment (相場・最安・都道府県リンク)
  /<pref>/                      prefecture hub
  /<pref>/<group>/              prefecture x treatment
  /<pref>/<area>/<group>/       Tokyo ward/city or station x treatment (2+ clinics)
  /clinic/<id>/                 clinic price list
Called from build.py: generate(out_dir, clinics, prices, updates, groups, css, site)
"""
import os, re, json, html, statistics, datetime

PREFS = [("北海道","hokkaido"),("青森県","aomori"),("岩手県","iwate"),("宮城県","miyagi"),("秋田県","akita"),("山形県","yamagata"),("福島県","fukushima"),("茨城県","ibaraki"),("栃木県","tochigi"),("群馬県","gunma"),("埼玉県","saitama"),("千葉県","chiba"),("東京都","tokyo"),("神奈川県","kanagawa"),("新潟県","niigata"),("富山県","toyama"),("石川県","ishikawa"),("福井県","fukui"),("山梨県","yamanashi"),("長野県","nagano"),("岐阜県","gifu"),("静岡県","shizuoka"),("愛知県","aichi"),("三重県","mie"),("滋賀県","shiga"),("京都府","kyoto"),("大阪府","osaka"),("兵庫県","hyogo"),("奈良県","nara"),("和歌山県","wakayama"),("鳥取県","tottori"),("島根県","shimane"),("岡山県","okayama"),("広島県","hiroshima"),("山口県","yamaguchi"),("徳島県","tokushima"),("香川県","kagawa"),("愛媛県","ehime"),("高知県","kochi"),("福岡県","fukuoka"),("佐賀県","saga"),("長崎県","nagasaki"),("熊本県","kumamoto"),("大分県","oita"),("宮崎県","miyazaki"),("鹿児島県","kagoshima"),("沖縄県","okinawa")]
PREF_SLUG = dict(PREFS)

# Tokyo wards / cities and station-area names that appear in clinic "area" fields.
WARDS = {"千代田区":"chiyoda-ku","中央区":"chuo-ku","港区":"minato-ku","新宿区":"shinjuku-ku","文京区":"bunkyo-ku","台東区":"taito-ku","墨田区":"sumida-ku","江東区":"koto-ku","品川区":"shinagawa-ku","目黒区":"meguro-ku","大田区":"ota-ku","世田谷区":"setagaya-ku","渋谷区":"shibuya-ku","中野区":"nakano-ku","杉並区":"suginami-ku","豊島区":"toshima-ku","北区":"kita-ku","荒川区":"arakawa-ku","板橋区":"itabashi-ku","練馬区":"nerima-ku","足立区":"adachi-ku","葛飾区":"katsushika-ku","江戸川区":"edogawa-ku",
         "八王子市":"hachioji-shi","立川市":"tachikawa-shi","武蔵野市":"musashino-shi","三鷹市":"mitaka-shi","調布市":"chofu-shi","国分寺市":"kokubunji-shi","町田市":"machida-shi","府中市":"fuchu-shi"}
WARD_ALIAS = {"新宿":"新宿区","渋谷":"渋谷区","池袋":"豊島区","銀座":"中央区","立川":"立川市"}
STATIONS = {"銀座":"ginza","恵比寿":"ebisu","表参道":"omotesando","青山":"omotesando","南青山":"omotesando","池袋":"ikebukuro","東池袋":"ikebukuro","新宿":"shinjuku","新宿南口":"shinjuku","渋谷":"shibuya",
            "六本木":"roppongi","麻布":"azabu","麻布十番":"azabu","赤坂":"akasaka","上野":"ueno","御徒町":"ueno","浅草":"asakusa","秋葉原":"akihabara","五反田":"gotanda","品川":"shinagawa","新橋":"shimbashi","浜松町":"hamamatsucho",
            "吉祥寺":"kichijoji","三軒茶屋":"sangenjaya","下北沢":"shimokitazawa","二子玉川":"futakotamagawa","自由が丘":"jiyugaoka","錦糸町":"kinshicho","北千住":"kitasenju","代官山":"daikanyama","原宿":"harajuku","広尾":"hiroo","日本橋":"nihonbashi","東日本橋":"nihonbashi"}
STATION_LABEL = {"omotesando":"表参道・青山","ikebukuro":"池袋","shinjuku":"新宿","azabu":"麻布・麻布十番","ueno":"上野・御徒町","nihonbashi":"日本橋"}

COND_ORDER = {"通常":0,"2回目以降":1,"初回":2,"モニター":3,"キャンペーン":4}
ORIGIN = {"allergan":"アラガン","korea":"韓国製","unknown":"製剤記載なし","other":"その他製剤","allergan_unclear":"メーカー記載なし"}
esc = lambda s: html.escape(str(s if s is not None else ""), quote=True)
yen = lambda n: f"{int(round(n)):,}"

def area_keys(c):
    """Return [(kind,label,slug)] for a Tokyo local clinic: wards/cities and station areas."""
    a = c.get("area") or ""
    out = []
    for w in re.findall(r"([^\s・()（）]+?[区市])", a):
        w = re.sub(r"^(東京都)", "", w)
        if w in WARDS: out.append(("ward", w, WARDS[w]))
    toks = re.findall(r"[^\s・()（）]+", a)
    for t in toks:
        t2 = re.sub(r"(区|市).*$", r"\1", t)
        if t in WARD_ALIAS and WARD_ALIAS[t] in WARDS: out.append(("ward", WARD_ALIAS[t], WARDS[WARD_ALIAS[t]]))
        if t in STATIONS:
            s = STATIONS[t]; out.append(("st", STATION_LABEL.get(s, t), s))
    for m in re.findall(r"\(([^)]*)\)", a):
        for t in m.split("・"):
            if t in STATIONS:
                s = STATIONS[t]; out.append(("st", STATION_LABEL.get(s, t), s))
    seen, res = set(), []
    for k in out:
        if k[2] not in seen: seen.add(k[2]); res.append(k)
    return res

def unit_price(p):
    if p["cat"] == "rejuran" and p.get("cc"): return p["price"] / p["cc"]
    return p["price"]

HAIR_TIMES = {"armpit5": 5, "body5": 5, "bodyfull5": 5}

def per_unit(p):
    """表示用の単位あたり価格(並び順には使わない)。リジュラン=1cc、ボトックス=1単位、脱毛=1回。"""
    if p["cat"] == "rejuran" and p.get("cc") and p["cc"] != 1: return f'1ccあたり {yen(p["price"] / p["cc"])}円'
    if p["cat"] in ("wrinkle", "jaw") and p.get("units"): return f'1単位あたり {yen(p["price"] / p["units"])}円'
    if p["cat"] in HAIR_TIMES: return f'1回あたり {yen(p["price"] / HAIR_TIMES[p["cat"]])}円'
    return ""

def write_page(OUT, SITE, groups, css, path, title, desc, crumbs, body, extra_head="", noindex=False, og_type="article"):
    d = os.path.join(OUT, path.strip("/"))
    os.makedirs(d, exist_ok=True)
    url = f"{SITE}/{path.strip('/')}/"
    bc = "".join(f'<a href="{esc(u)}">{esc(n)}</a><span>›</span>' for n, u in crumbs[:-1]) + f"<b>{esc(crumbs[-1][0])}</b>"
    ld = {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":i+1,"name":n,"item":SITE+u} for i,(n,u) in enumerate(crumbs)]}
    page = f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<meta property="og:type" content="{og_type}"><meta property="og:site_name" content="キレイネ"><meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{SITE}/og.png"><meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
{'<meta name="robots" content="noindex,follow">' if noindex else ''}{extra_head}<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;700&family=Noto+Serif+JP:wght@500;600&display=swap">
<style>{css}</style>
</head>
<body>
<header><a class="logo" href="/"><i>¥</i>キレイネ<small>美容医療の最安値を比較</small></a><nav class="hn"><a href="/guide/">料金の見方ガイド</a></nav></header>
<main>
<nav class="bc" aria-label="パンくず">{bc}</nav>
{body}
<p class="disc">掲載料金は各クリニック公式サイトの掲載額(確認日時点)です。初診料・麻酔代などが別途かかる場合があり、最終的な金額・施術内容・リスクは診察でご確認ください。キレイネは特定の医療機関を推奨するものではなく、掲載院から掲載料・紹介料を受け取っていません。並び順は料金データだけで決めています。</p>
</main>
<footer><nav class="glinks">{''.join(f'<a href="/{g["id"]}/">{esc(g["name"])}</a>' for g in groups)}</nav><nav><a href="/">トップ</a><a href="/guide/">料金の見方ガイド</a><a href="/guide/method/">編集方針</a><a href="/report/">料金相場レポート</a><a href="/about">運営者情報</a><a href="/terms">利用規約</a><a href="/privacy">プライバシーポリシー</a><a href="/contact">お問い合わせ</a></nav><p>© {datetime.date.today().year} キレイネ</p></footer>
</body>
</html>
"""
    open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(page)
    return not noindex   # 掲載院が少ないページは検索に出さず、サイトマップからも外す


def generate(OUT, clinics, prices, updates, groups, css, SITE):
    C = {c["id"]: c for c in clinics}
    P = [p for p in prices if p.get("clinicId") in C and isinstance(p.get("price"), (int, float))]
    G = {g["id"]: g for g in groups}
    CAT2G = {s[0]: g for g in groups for s in g["subs"]}
    SUB = {s[0]: s[1] for g in groups for s in g["subs"]}
    last = (updates[0]["date"] if updates else datetime.date.today().isoformat())
    lastj = last.replace("-", "/")
    urls = []

    def write(path, title, desc, crumbs, body, extra_head="", noindex=False):
        if write_page(OUT, SITE, groups, css, path, title, desc, crumbs, body, extra_head, noindex): urls.append(path.strip("/") + "/")

    def row(p, rank=None, compact=False):
        c = C[p["clinicId"]]
        loc = "全国チェーン" if c.get("scope") == "national" else (c.get("pref", "") + " " + (c.get("area") or ""))
        meta = [] if compact else [esc(p.get("product", ""))]
        if p.get("origin") in ORIGIN and ORIGIN[p["origin"]] not in (p.get("product") or "") and not (p["origin"] == "allergan" and "ビスタ" in (p.get("product") or "")): meta.append(ORIGIN[p["origin"]])
        if p.get("units"): meta.append(f'{p["units"]:g}単位')
        if p.get("cc") and p["cat"] != "filler": meta.append(f'{p["cc"]:g}cc')
        if p.get("note"): meta.append(esc(p["note"]))
        tags = []
        if p.get("cond") and p["cond"] != "通常": tags.append(f'<em class="t c">{esc(p["cond"])}</em>')
        tags.append('<em class="t">税込</em>' if p.get("tax") else '<em class="t w">税表記要確認</em>')
        up = per_unit(p)
        up = f'<small>{up}</small>' if up else ""
        rk = f'<b class="rk">{rank}</b>' if rank else ""
        head = (f'<span class="cn">{esc(p.get("product", ""))}</span>' if compact else
                f'<a class="cn" href="/clinic/{esc(c["id"])}/">{esc(c["name"])}</a><span class="m">{esc(loc)}</span>')
        return (f'<li>{rk}<div class="b">{head}'
                f'<span class="m">{" · ".join(meta)}</span><span class="tg">{"".join(tags)}'
                f'<a class="src" href="{esc(p.get("source") or c.get("web"))}" rel="nofollow noopener" target="_blank">公式の料金表 ({esc((p.get("checkedDate") or "").replace("-","/"))}確認)</a></span></div>'
                f'<div class="p">{yen(p["price"])}<small>円</small>{up}</div></li>')

    def price_list(ps, limit=None):
        ps = sorted(ps, key=lambda p: (unit_price(p), COND_ORDER.get(p.get("cond"), 9)))
        seen, out = {}, []
        for p in ps:
            k = (p["clinicId"], p.get("cond"))
            if k in seen: continue
            seen[k] = 1; out.append(p)
        if limit: out = out[:limit]
        rank, lis = 0, []
        for p in out:
            rank += 1; lis.append(row(p, rank))
        return '<ol class="pl">' + "".join(lis) + "</ol>"

    def stats(ps):
        v = [unit_price(p) for p in ps if p.get("cond") == "通常"]
        if not v: return None
        return min(v), statistics.median(v), max(v), len(v)

    def facts(g):
        f = "".join(f"<dt>{esc(a)}</dt><dd>{esc(b)}</dd>" for a, b in g.get("facts", []))
        r = "".join(f"<li>{esc(x)}</li>" for x in g.get("risk", []))
        return (f'<h2>{esc(g["name"])}の基本</h2><p>{esc(g.get("lead",""))}</p><div class="card"><dl>{f}</dl></div>'
                f'<h3>主なリスク・副作用</h3><ul>{r}</ul><p class="note">一般的な目安です。効果や経過には個人差があります。</p>')

    def gsections(ps, g, limit=None, show_stats=True):
        h = ""
        for cat, label in g["subs"]:
            sp = [p for p in ps if p["cat"] == cat]
            if not sp: continue
            st = stats(sp)
            unit = "1ccあたり" if cat == "rejuran" else ""
            h += f'<h2 id="{cat}">{esc(g["short"])} {esc(label)}の料金</h2>'
            if st and show_stats:
                h += (f'<div class="stat"><div><b>{yen(st[0])}<small>円</small></b><span>最安({unit or "通常価格"})</span></div>'
                      f'<div><b>{yen(st[1])}<small>円</small></b><span>中央値</span></div><div><b>{yen(st[2])}<small>円</small></b><span>最高</span></div></div>')
            h += price_list(sp, limit)
        return h

    def app_cta(text="アプリで製剤・条件を絞り込んで比べる"):
        return f'<a class="cta" href="/">{esc(text)} ›</a>'

    def insights(ps, g, where):
        """そのページの料金データだけから「比べて分かったこと」を作る(ページごとに中身が変わる)。"""
        li = []
        for cat, label in g["subs"]:
            sp = [p for p in ps if p["cat"] == cat]
            norm = [p for p in sp if p.get("cond") == "通常"]
            if len(norm) < 2: continue
            norm.sort(key=unit_price)
            lo, hi = norm[0], norm[-1]
            unit = "1ccあたり" if cat == "rejuran" else label
            r = unit_price(hi) / unit_price(lo)
            if r >= 1.3:
                li.append(f'{esc(where)}の{esc(g["short"])}({esc(unit)})は、通常価格の最安{yen(unit_price(lo))}円と最高{yen(unit_price(hi))}円で約{r:.1f}倍の差があります。')
            prod = lo.get("product") or ""
            taxed = [p for p in norm if p.get("tax")]
            if prod and taxed and taxed[0] is not lo:
                t = taxed[0]
                li.append(f'税込表示を確認できた院でいちばん安いのは{esc(C[t["clinicId"]]["name"])}の{esc(t.get("product") or "")}({yen(t["price"])}円)。表示額だけなら{esc(C[lo["clinicId"]]["name"])}の{yen(lo["price"])}円が最安ですが、税込かどうかは公式サイトで確認してください。')
            elif prod: li.append(f'通常価格でいちばん安いのは{esc(C[lo["clinicId"]]["name"])}の{esc(prod)}({yen(lo["price"])}円)。製剤名・単位数・部位が同じかどうかも合わせて確認してください。')
            if g["id"] == "botox":
                med = {}
                for o, nm in (("korea", "韓国製"), ("allergan", "アラガン")):
                    v = [unit_price(p) for p in norm if p.get("origin") == o]
                    if len(v) >= 2: med[nm] = statistics.median(v)
                if len(med) == 2:
                    li.append(f'{esc(label)}の中央値は韓国製が{yen(med["韓国製"])}円、アラガンが{yen(med["アラガン"])}円。同じ院でも製剤によって料金が変わることがあります。')
                wu = sorted((p for p in norm if p.get("units")), key=lambda p: p["price"] / p["units"])
                if len({p["clinicId"] for p in wu}) >= 2:
                    u0 = wu[0]
                    li.append(f'単位数を公開している{len({p["clinicId"] for p in wu})}院で{esc(label)}を1単位あたりに直すと、最安は{esc(C[u0["clinicId"]]["name"])}の{yen(u0["price"] / u0["units"])}円({u0["units"]:g}単位・{yen(u0["price"])}円)。単位数が少ないと総額は安く見えるため、単位あたりでも比べてみてください。')
            first = {p["clinicId"] for p in sp if p.get("cond") == "初回"}
            if first: li.append(f'{len(first)}院は初回価格を別に掲載しています。2回目以降も通う場合は、通常価格で比べるのがおすすめです。')
            notax = {p["clinicId"] for p in sp if not p.get("tax")}
            if notax: li.append(f'{len(notax)}院は公式サイトで税込かどうかをすぐに確認できませんでした(「税表記要確認」)。税抜表記なら支払額は約1.1倍になります。')
        today = datetime.date.fromisoformat(last)
        for p in ps:
            ch = p.get("changed")
            if isinstance(ch, dict) and ch.get("from") and ch.get("date"):
                try: dd = datetime.date.fromisoformat(ch["date"])
                except ValueError: continue
                if (today - dd).days <= 30:
                    li.append(f'{esc(ch["date"].replace("-","/"))}の確認で、{esc(C[p["clinicId"]]["name"])}の{esc(SUB.get(p["cat"], ""))}が{yen(ch["from"])}円→{yen(p["price"])}円に変わりました。')
        if not li: return ""
        return f'<h2>料金を比べて分かったこと</h2><ul class="ins">{"".join(f"<li>{x}</li>" for x in li[:6])}</ul><p class="note">キレイネが毎日、各院の公式サイトの料金表を確認して記録しているデータから作成しています。</p>'

    def faq(ps, g, where):
        """ページの料金データから作るよくある質問(本文 + FAQPage 構造化データ)。"""
        qa = []
        cat, label = g["subs"][0]
        norm = sorted([p for p in ps if p["cat"] == cat and p.get("cond") == "通常"], key=unit_price)
        unit = "1ccあたり" if cat == "rejuran" else label
        if norm:
            lo = norm[0]
            qa.append((f'{where}で{g["name"]}がいちばん安いクリニックは？',
                       f'{lastj}時点の通常価格({unit})では、{C[lo["clinicId"]]["name"]}の{lo.get("product") or g["short"]}が{yen(unit_price(lo))}円でいちばん安く掲載されています。製剤・単位数・部位が同じかどうかも合わせて確認してください。'))
        if len(norm) >= 2:
            v = [unit_price(p) for p in norm]
            qa.append((f'{where}の{g["name"]}の料金相場はいくらですか？',
                       f'掲載{len({p["clinicId"] for p in norm})}院の通常価格({unit})は、中央値{yen(statistics.median(v))}円、最安{yen(min(v))}円〜最高{yen(max(v))}円です。'))
        cl = {p["clinicId"] for p in ps}
        taxed = {p["clinicId"] for p in ps if p.get("tax")}
        if cl:
            qa.append(('掲載されている料金は税込ですか？',
                       f'{len(cl)}院のうち{len(taxed)}院は公式サイトで税込表示を確認できました。それ以外の院は「税表記要確認」と表示しています。税抜表記の場合、支払額は約1.1倍になります。'))
        first = {p["clinicId"] for p in ps if p.get("cond") == "初回"}
        if first:
            qa.append(('初回価格と通常価格はどちらで比べればいいですか？',
                       f'{len(first)}院が初回価格を別に掲載しています。1回だけ試すなら初回価格、2回目以降も通うなら通常価格で比べるのがおすすめです。'))
        if not qa: return "", ""
        body = '<h2>よくある質問</h2><div class="faq">' + "".join(f'<h3>{esc(q)}</h3><p>{esc(a)}</p>' for q, a in qa) + '</div>'
        ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa]}
        return body, f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n'

    sdate = f"{int(last[5:7])}/{int(last[8:10])}"
    TPRE = {"rejuran": "1cc ", "filler": "1cc ", "armpit5": "両ワキ5回 "}

    def ptitle(where, g, n, ps):
        """検索結果で目に入る価格を先頭寄りに入れたタイトル。"""
        st = stats([p for p in ps if p["cat"] == g["subs"][0][0]])
        pre = TPRE.get(g["subs"][0][0], "")
        if st: return f'{where}の{g["name"]} {pre}最安{yen(st[0])}円〜 料金比較【{n}院・{sdate}更新】｜キレイネ'
        return f'{where}の{g["name"]}料金比較・最安値【{n}院｜{lastj}更新】｜キレイネ'

    def cmins(cat, scope_pref):
        """{clinicId: その院の通常価格の最安(単価)} を、同じ都道府県の単独院(scope_pref=None なら全院)で集める。"""
        d = {}
        for p in P:
            if p["cat"] != cat or p.get("cond") != "通常": continue
            c2 = C[p["clinicId"]]
            if scope_pref and not (c2.get("pref") == scope_pref and c2.get("scope") != "national"): continue
            u = unit_price(p)
            if p["clinicId"] not in d or u < d[p["clinicId"]]: d[p["clinicId"]] = u
        return d

    def market(c, ps):
        """院ページ用:この院の通常価格が、同じ地域の掲載院の中でどのくらいの水準かを書く。"""
        where = c.get("pref") if c.get("scope") != "national" and c.get("pref") else None
        label = where or "全国"
        li = []
        for g in groups:
            for cat, sub in g["subs"]:
                if not any(p["cat"] == cat and p.get("cond") == "通常" for p in ps): continue
                d = cmins(cat, where)
                if c["id"] not in d or len(d) < 3: continue
                v = sorted(d.values()); mine = d[c["id"]]; m = statistics.median(v)
                rank = 1 + sum(1 for x in v if x < mine)
                unit = "(1ccあたり)" if cat == "rejuran" else ""
                diff = mine - m
                lvl = "とほぼ同じ" if abs(diff) < m * 0.05 else (f"より{yen(-diff)}円安い" if diff < 0 else f"より{yen(diff)}円高い")
                li.append(f'<li><b>{esc(g["short"])} {esc(sub)}</b>:この院の通常価格{yen(mine)}円{esc(unit)}は、{esc(label)}の掲載{len(v)}院の中央値{yen(m)}円{lvl}水準です({len(v)}院中{rank}番目に安い)。</li>')
        if not li: return ""
        return (f'<h2>{esc(label)}の相場と比べると</h2><ul class="ins">{"".join(li)}</ul>'
                f'<p class="note">各院の通常価格のうちいちばん安い料金どうしで比べています。製剤・単位数・部位が同じとは限らないため、目安としてご覧ください。<a href="/guide/price-check/">料金表の見方</a></p>')

    def neighbors(c, ps):
        """院ページ用:同じ都道府県の他院と、同じ施術の通常価格を並べた比較表(各院ページへのリンク付き)。"""
        if c.get("scope") == "national" or not c.get("pref"): return ""
        out = ""
        for g in groups:
            for cat, sub in g["subs"]:
                if not any(p["cat"] == cat and p.get("cond") == "通常" for p in ps): continue
                d = cmins(cat, c["pref"])
                if c["id"] not in d or len(d) < 3: continue
                order = sorted(d.items(), key=lambda kv: (kv[1], kv[0]))
                pick = order[:5]
                if c["id"] not in [k for k, _ in pick]: pick = pick[:4] + [(c["id"], d[c["id"]])]
                unit = "(1ccあたり)" if cat == "rejuran" else ""
                trs = ""
                for cid, u in pick:
                    rank = 1 + sum(1 for x in d.values() if x < u)
                    c2 = C[cid]
                    nm = esc(c2["name"]) if cid == c["id"] else f'<a href="/clinic/{esc(cid)}/">{esc(c2["name"])}</a>'
                    me = ' class="me"' if cid == c["id"] else ""
                    trs += f'<tr{me}><td>{rank}</td><td>{nm}<small>{esc(c2.get("area",""))}</small></td><td>{yen(u)}円</td></tr>'
                out += (f'<h3>{esc(g["short"])} {esc(sub)}{esc(unit)}</h3><div class="tw"><table class="gt nb"><thead><tr><th>安い順</th><th>クリニック</th><th>通常価格</th></tr></thead><tbody>{trs}</tbody></table></div>')
        if not out: return ""
        return (f'<h2>{esc(c["pref"])}の他院と料金を比べる</h2>{out}'
                f'<p class="note">{esc(c["pref"])}の単独院の通常価格(各院でいちばん安い料金)を安い順に並べています。製剤・単位数・部位が同じとは限りません。{lastj}時点。</p>')

    MIN_INDEX = 2   # 1院だけの「比較」ページは検索に出さない(2院のページは院を増やして厚くする)

    local = {}
    for c in clinics:
        if c.get("scope") != "national" and c.get("pref") in PREF_SLUG:
            local.setdefault(c["pref"], []).append(c["id"])
    national = {c["id"] for c in clinics if c.get("scope") == "national"}

    def pref_table(pref, ids):
        trs = ""
        for g in groups:
            for cat, sub in g["subs"]:
                v = [unit_price(p) for p in P if p["clinicId"] in ids and p["cat"] == cat and p.get("cond") == "通常"]
                n = len({p["clinicId"] for p in P if p["clinicId"] in ids and p["cat"] == cat and p.get("cond") == "通常"})
                if not v: continue
                unit = ""
                trs += f'<tr><td>{esc(g["short"])} {esc(sub)}{unit}</td><td>{n}院</td><td>{yen(min(v))}円</td><td>{yen(statistics.median(v))}円</td></tr>'
        if not trs: return ""
        return (f'<h2>{esc(pref)}の料金の目安</h2><div class="tw"><table class="gt"><thead><tr><th>施術</th><th>掲載院</th><th>最安</th><th>中央値</th></tr></thead><tbody>{trs}</tbody></table></div>'
                f'<p class="note">{esc(pref)}の単独院(全国チェーンを除く)の通常価格から計算。{lastj}時点。比べ方は<a href="/guide/">料金の見方ガイド</a>をご覧ください。</p>')

    # ---- clinic pages ----
    for c in clinics:
        ps = [p for p in P if p["clinicId"] == c["id"]]
        if not ps: continue
        gs = [g for g in groups if any(CAT2G.get(p["cat"]) is g for p in ps)]
        info = f'<dt>所在地</dt><dd>{esc(c.get("address") or (c.get("pref","") + " " + c.get("area","")).strip())}</dd>'
        if c.get("access"): info += f'<dt>アクセス</dt><dd>{esc(c["access"])}</dd>'
        if c.get("note"): info += f'<dt>備考</dt><dd>{esc(c["note"])}</dd>'
        info += f'<dt>公式サイト</dt><dd><a href="{esc(c.get("web"))}" rel="nofollow noopener" target="_blank">{esc((c.get("web") or "").replace("https://","").replace("http://","").rstrip("/"))}</a></dd><dt>情報確認日</dt><dd>{esc((c.get("checkedDate") or last).replace("-","/"))}</dd>'
        body = f'<h1>{esc(c["name"])}の料金一覧</h1><p class="lead">{esc(c["name"])}の{"・".join(g["short"] for g in gs)}の料金を、公式サイトの料金表から掲載しています({lastj}更新)。</p><div class="card"><dl>{info}</dl></div>'
        for g in gs:
            gp = [p for p in ps if CAT2G.get(p["cat"]) is g]
            body += f'<h2>{esc(g["name"])}</h2>'
            for cat, label in g["subs"]:
                sp = sorted([p for p in gp if p["cat"] == cat], key=lambda p: (COND_ORDER.get(p.get("cond"), 9), p["price"]))
                if sp: body += f'<h3>{esc(label)}</h3><ol class="pl np">' + "".join(row(p, compact=True) for p in sp) + "</ol>"
        body += market(c, ps)
        body += neighbors(c, ps)
        rel = []
        if c.get("pref") in PREF_SLUG:
            ps_ = PREF_SLUG[c["pref"]]
            rel = [f'<a href="/{ps_}/{g["id"]}/">{esc(c["pref"])}の{esc(g["name"])}料金比較</a>' for g in gs]
        else:
            rel = [f'<a href="/{g["id"]}/">{esc(g["name"])}の料金相場(全国)</a>' for g in gs]
        body += f'<a class="cta" href="{esc(c.get("web"))}" rel="nofollow noopener" target="_blank">公式サイトで予約・問い合わせ ›</a><h2>近くのクリニックと比べる</h2><div class="links">{"".join(rel)}</div>'
        where = "全国" if c.get("scope") == "national" else c.get("pref", "")
        title = f'{c["name"]}の料金一覧｜{"・".join(g["short"] for g in gs[:3])}【{lastj}更新】｜キレイネ'
        desc = f'{c["name"]}({where})の{"・".join(g["short"] for g in gs)}の料金を公式サイトの料金表から掲載。製剤・単位・初回価格の違いもわかります。'
        crumbs = [("トップ", "/")] + ([(c["pref"], f'/{PREF_SLUG[c["pref"]]}/')] if c.get("pref") in PREF_SLUG else []) + [(c["name"], f'/clinic/{c["id"]}/')]
        write(f'clinic/{c["id"]}', title, desc, crumbs, body)

    # ---- nationwide treatment pages ----
    for g in groups:
        gp = [p for p in P if CAT2G.get(p["cat"]) is g]
        if not gp: continue
        ncl = len({p["clinicId"] for p in gp})
        prefs = []
        for pref, slug in PREFS:
            n = len({p["clinicId"] for p in gp if C[p["clinicId"]].get("pref") == pref})
            if n: prefs.append(f'<a href="/{slug}/{g["id"]}/">{esc(pref)}<small>{n}院</small></a>')
        body = (f'<h1>{esc(g["name"])}の料金相場と最安値【全国{ncl}院】</h1><p class="lead">全国{ncl}院の公式サイトに掲載された{esc(g["name"])}の料金{len(gp)}件をもとに、相場(中央値)と安い順の一覧をまとめました。{lastj}更新。</p>'
                + insights(gp, g, "全国") + gsections(gp, g, limit=15) + f'<h2>都道府県から探す</h2><div class="links grid">{"".join(prefs)}</div>' + app_cta() + facts(g))
        fq, fld = faq(gp, g, "全国")
        body += fq
        st0 = stats([p for p in gp if p["cat"] == g["subs"][0][0]])
        title = (f'{g["name"]}の料金相場 {TPRE.get(g["subs"][0][0], "")}最安{yen(st0[0])}円・中央値{yen(st0[1])}円【全国{ncl}院・{sdate}更新】｜キレイネ' if st0 else
                 f'{g["name"]}の料金相場と安い順一覧【全国{ncl}院・{lastj}更新】｜キレイネ')
        st = stats([p for p in gp if p["cat"] == g["subs"][0][0]])
        desc = f'{g["name"]}の料金を全国{ncl}院の公式サイトから比較。' + (f'{g["subs"][0][1]}の中央値は{yen(st[1])}円、最安は{yen(st[0])}円。' if st else "") + "安い順の一覧と都道府県別の料金がわかります。"
        write(g["id"], title, desc, [("トップ", "/"), (g["name"], f'/{g["id"]}/')], body, extra_head=fld)

    # ---- prefecture hubs and prefecture x treatment ----
    for pref, slug in PREFS:
        ids = set(local.get(pref, []))
        if not ids: continue
        areas = {}
        if pref == "東京都":
            for cid in ids:
                for k in area_keys(C[cid]): areas.setdefault(k[2], [k[0], k[1], set()])[2].add(cid)
        gl = []
        for g in groups:
            lp = [p for p in P if p["clinicId"] in ids and CAT2G.get(p["cat"]) is g]
            if not lp: continue
            nloc = len({p["clinicId"] for p in lp})
            np_ = [p for p in P if p["clinicId"] in national and CAT2G.get(p["cat"]) is g]
            gl.append(f'<a href="/{slug}/{g["id"]}/">{esc(g["name"])}<small>{nloc}院</small></a>')
            sub_areas = []
            for aslug, (kind, label, cids) in sorted(areas.items(), key=lambda x: (-len(x[1][2]), x[0])):
                n = len({p["clinicId"] for p in lp if p["clinicId"] in cids})
                if n >= 2: sub_areas.append(f'<a href="/{slug}/{aslug}/{g["id"]}/">{esc(label)}<small>{n}院</small></a>')
            body = (f'<h1>{esc(pref)}の{esc(g["name"])}料金比較【{nloc}院・安い順】</h1>'
                    f'<p class="lead">{esc(pref)}で{esc(g["name"])}を受けられるクリニック{nloc}院の料金を、各院の公式サイトの料金表から安い順に並べました。{lastj}更新。</p>'
                    + (f'<h2>エリアで絞り込む</h2><div class="links grid">{"".join(sub_areas)}</div>' if sub_areas else "")
                    + insights(lp, g, pref) + gsections(lp, g))
            if np_:
                body += (f'<h2>全国チェーンの{esc(g["name"])}料金</h2><p class="note">全国展開のクリニックの共通料金です。{esc(pref)}内に院があるか、院ごとに料金が異なるかは各公式サイトでご確認ください。</p>'
                         + gsections(np_, g, limit=10, show_stats=False))
            other = [f'<a href="/{s2}/{g["id"]}/">{esc(p2)}</a>' for p2, s2 in PREFS if p2 != pref and local.get(p2) and any(p["clinicId"] in local[p2] and CAT2G.get(p["cat"]) is g for p in P)]
            fq, fld = faq(lp, g, pref)
            body += app_cta() + fq + facts(g) + f'<h2>他の都道府県の{esc(g["name"])}料金</h2><div class="links grid">{"".join(other)}</div><p><a href="/{g["id"]}/">{esc(g["name"])}の全国相場を見る ›</a></p>'
            st = stats([p for p in lp if p["cat"] == g["subs"][0][0]])
            title = ptitle(pref, g, nloc, lp)
            desc = f'{pref}の{g["name"]}の料金を{nloc}院の公式サイトから比較。' + (f'{g["subs"][0][1]}は最安{yen(st[0])}円・中央値{yen(st[1])}円。' if st else "") + "製剤・単位・初回価格の違いもわかります。"
            write(f'{slug}/{g["id"]}', title, desc, [("トップ", "/"), (pref, f'/{slug}/'), (g["name"], f'/{slug}/{g["id"]}/')], body, extra_head=fld, noindex=nloc < MIN_INDEX)
            # area x treatment
            for aslug, (kind, label, cids) in areas.items():
                ap = [p for p in lp if p["clinicId"] in cids]
                n = len({p["clinicId"] for p in ap})
                if n < 2: continue
                where = label if kind == "ward" else f"{label}周辺"
                fq, fld = faq(ap, g, where)
                body = (f'<h1>{esc(where)}の{esc(g["name"])}料金比較【{n}院・安い順】</h1>'
                        f'<p class="lead">{esc(pref)}{esc(where)}で{esc(g["name"])}を受けられるクリニック{n}院の公式料金を安い順に掲載しています。{lastj}更新。</p>'
                        + insights(ap, g, where) + gsections(ap, g) + app_cta() + fq + f'<p><a href="/{slug}/{g["id"]}/">{esc(pref)}全体の{esc(g["name"])}料金を見る ›</a></p>' + facts(g))
                st = stats([p for p in ap if p["cat"] == g["subs"][0][0]])
                title = ptitle(label, g, n, ap)
                desc = f'{where}の{g["name"]}の料金を{n}院の公式サイトから比較。' + (f'{g["subs"][0][1]}は最安{yen(st[0])}円。' if st else "") + "安い順にわかります。"
                write(f'{slug}/{aslug}/{g["id"]}', title, desc, [("トップ", "/"), (pref, f'/{slug}/'), (g["name"], f'/{slug}/{g["id"]}/'), (label, f'/{slug}/{aslug}/{g["id"]}/')], body, extra_head=fld, noindex=n < MIN_INDEX)
        cl = sorted(ids, key=lambda i: (C[i]["name"], i))
        clinic_links = "".join(f'<a href="/clinic/{esc(i)}/">{esc(C[i]["name"])}<small>{esc(C[i].get("area",""))}</small></a>' for i in cl if any(p["clinicId"] == i for p in P))
        area_links = "".join(f'<a href="/{slug}/{a}/{g["id"]}/">{esc(v[1])}の{esc(g["short"])}</a>' for a, v in sorted(areas.items(), key=lambda x: (-len(x[1][2]), x[0])) for g in groups
                             if len({p["clinicId"] for p in P if p["clinicId"] in v[2] and CAT2G.get(p["cat"]) is g}) >= 2)
        body = (f'<h1>{esc(pref)}の美容皮膚科 料金比較【{len(ids)}院】</h1><p class="lead">{esc(pref)}の美容皮膚科・美容クリニック{len(ids)}院の料金を、公式サイトの料金表から施術別に比較できます。{lastj}更新。</p>'
                + pref_table(pref, ids)
                + f'<h2>施術から探す</h2><div class="links grid">{"".join(gl)}</div>'
                + (f'<h2>エリア×施術から探す</h2><div class="links grid">{area_links}</div>' if area_links else "")
                + f'<h2>{esc(pref)}のクリニック一覧</h2><div class="links grid">{clinic_links}</div>' + app_cta())
        write(slug, f'{pref}の美容皮膚科 料金比較【{len(ids)}院｜{lastj}更新】｜キレイネ', f'{pref}の美容皮膚科{len(ids)}院のボトックス・ヒアルロン酸・リジュラン・シミ治療・医療脱毛の料金を公式サイトから比較。', [("トップ", "/"), (pref, f"/{slug}/")], body)

    return urls

def home_links(clinics, prices, groups):
    """Static link block appended to index.html so crawlers can reach the generated pages."""
    have = {c["id"] for c in clinics}
    loc = {}
    for c in clinics:
        if c.get("scope") != "national" and c.get("pref") in PREF_SLUG: loc[c["pref"]] = loc.get(c["pref"], 0) + 1
    g = "".join(f'<a href="/{x["id"]}/">{html.escape(x["name"])}の料金相場</a>' for x in groups)
    p = "".join(f'<a href="/{PREF_SLUG[k]}/">{html.escape(k)}</a>' for k, _ in PREFS if k in loc)
    return f'<footer class="kn-seo"><b>施術から探す</b><nav>{g}</nav><b>都道府県から探す</b><nav>{p}</nav><nav class="kn-legal"><a href="/guide/">料金の見方ガイド</a><a href="/guide/method/">編集方針</a><a href="/report/">料金相場レポート</a><a href="/about">運営者情報</a><a href="/terms">利用規約</a><a href="/privacy">プライバシーポリシー</a><a href="/contact">お問い合わせ</a></nav></footer>'
