"""月間 料金相場レポート (/report/YYYY-MM/ と /report/)。

終わった月ごとに、その月が明けた最初のビルドで数字を tools/reports/YYYY-MM.json に固定し、
以後はそのスナップショットからページを作る(毎日のデータ更新でレポートの数字が動かないように)。
2026-11 が最初のレポート。
"""
import os, json, html, statistics, datetime

FIRST = "2026-11"
HERE = os.path.dirname(os.path.abspath(__file__))
SNAP = os.path.join(HERE, "reports")
esc = lambda s: html.escape(str(s if s is not None else ""), quote=True)
yen = lambda n: f"{int(round(n)):,}"
TOKYO, OSAKA = "東京都", "大阪府"


def months_done(today):
    y, m = map(int, FIRST.split("-"))
    out = []
    while (y, m) < (today.year, today.month):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def unit(p):
    return p["price"] / p["cc"] if p["cat"] == "rejuran" and p.get("cc") else p["price"]


def snapshot(ym, clinics, prices, updates, groups):
    C = {c["id"]: c for c in clinics}
    P = [p for p in prices if p.get("clinicId") in C and isinstance(p.get("price"), (int, float))]
    ups = sorted([u for u in updates if u.get("date", "").startswith(ym)], key=lambda u: u["date"])
    before = sorted([u for u in updates if u.get("date", "") < ym + "-01"], key=lambda u: u["date"])
    start = before[-1] if before else (ups[0] if ups else {})
    end = ups[-1] if ups else {}
    rows = []
    for g in groups:
        for cat, sub in g["subs"]:
            def sv(pref=None):
                v = [unit(p) for p in P if p["cat"] == cat and p.get("cond") == "通常"
                     and (pref is None or (C[p["clinicId"]].get("pref") == pref and C[p["clinicId"]].get("scope") != "national"))]
                return {"n": len(v), "min": min(v), "med": statistics.median(v), "max": max(v)} if v else None
            rows.append({"group": g["name"], "short": g["short"], "gid": g["id"], "cat": cat, "sub": sub,
                         "all": sv(), "tokyo": sv(TOKYO), "osaka": sv(OSAKA)})
    SUBN = {cat: f'{g["short"]} {sub}' for g in groups for cat, sub in g["subs"]}
    changes = []
    for p in P:
        ch = p.get("changed")
        if isinstance(ch, dict) and str(ch.get("date", "")).startswith(ym) and ch.get("from"):
            c = C[p["clinicId"]]
            changes.append({"date": ch["date"], "clinic": c["name"], "clinicId": c["id"], "pref": c.get("pref", ""),
                            "item": p.get("product") or "", "cat": p["cat"], "sub": SUBN.get(p["cat"], ""), "from": ch["from"], "to": p["price"]})
    changes.sort(key=lambda x: (x["date"], x["clinic"], x["item"]))
    prefs = {}
    for c in clinics:
        if c.get("scope") != "national" and c.get("pref"):
            prefs[c["pref"]] = prefs.get(c["pref"], 0) + 1
    return {"month": ym, "asof": datetime.date.today().isoformat(),
            "clinics_start": start.get("clinics"), "clinics_end": end.get("clinics"),
            "prices_start": start.get("prices"), "prices_end": end.get("prices"),
            "added": sum(u.get("added") or 0 for u in ups), "changed": sum(u.get("changed") or 0 for u in ups),
            "days": len(ups), "rows": rows, "changes": changes,
            "prefs": sorted(prefs.items(), key=lambda kv: -kv[1])[:5]}


def generate(clinics, prices, updates, groups, page, today=None):
    today = today or datetime.date.today()
    os.makedirs(SNAP, exist_ok=True)
    reps = []
    for ym in months_done(today):
        f = os.path.join(SNAP, f"{ym}.json")
        if not os.path.exists(f):
            json.dump(snapshot(ym, clinics, prices, updates, groups), open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        reps.append(json.load(open(f, encoding="utf-8")))
    urls = []
    for r in reps:
        urls.append(render(r, groups, page))
    if reps:
        items = "".join(f'<a class="gc" href="/report/{r["month"]}/"><b>{label(r["month"])} 美容医療 料金相場レポート</b>'
                        f'<span>掲載{r["clinics_end"]}院・{r["prices_end"]}件の公式料金から。料金改定{len(r["changes"])}件。</span></a>' for r in reversed(reps))
        page("report", "美容医療 料金相場レポート(月間)｜キレイネ",
             "キレイネが毎日確認している美容クリニック公式料金から、毎月の料金相場と料金改定をまとめた月間レポートです。",
             [("トップ", "/"), ("料金相場レポート", "/report/")],
             f'<h1>美容医療 料金相場レポート</h1><p class="lead">毎月はじめに、前の月の掲載料金から相場(中央値)と料金改定をまとめています。</p><div class="gcs">{items}</div>',
             og_type="website")
        urls.append("report/")
    return urls


def label(ym):
    y, m = ym.split("-")
    return f"{int(y)}年{int(m)}月"


def render(r, groups, page):
    L = label(r["month"])
    asof = r["asof"].replace("-", "/")
    def cell(s, rej):
        if not s: return "—"
        return f'{yen(s["med"])}円<small>{s["n"]}件</small>'
    trs = ""
    for x in r["rows"]:
        if not x["all"]: continue
        rej = x["cat"] == "rejuran"
        u = "(1ccあたり)" if rej and "あたり" not in x["sub"] else ""
        trs += (f'<tr><td><a href="/{esc(x["gid"])}/">{esc(x["short"])}</a> {esc(x["sub"])}{u}</td><td>{yen(x["all"]["min"])}円</td>'
                f'<td>{cell(x["all"], rej)}</td><td>{cell(x["tokyo"], rej)}</td><td>{cell(x["osaka"], rej)}</td></tr>')
    table = (f'<div class="tw"><table class="gt nb rp"><thead><tr><th>施術</th><th>全国最安</th><th>全国 中央値</th><th>東京都 中央値</th><th>大阪府 中央値</th></tr></thead>'
             f'<tbody>{trs}</tbody></table></div><p class="note">通常価格(初回・モニター・キャンペーンを除く)。件数は料金の件数。東京都・大阪府は全国チェーンを除く単独院。{asof}時点。</p>')
    ch = ""
    if r["changes"]:
        up = sum(1 for c in r["changes"] if c["to"] > c["from"]); dn = len(r["changes"]) - up
        lis = "".join(f'<tr><td>{esc(c["date"][5:].replace("-", "/"))}</td><td><a href="/clinic/{esc(c["clinicId"])}/">{esc(c["clinic"])}</a><small>{esc(c["pref"])}</small></td>'
                      f'<td>{esc(c.get("sub", ""))}<small>{esc(c["item"])}</small></td><td>{yen(c["from"])}円 → {yen(c["to"])}円</td></tr>' for c in r["changes"])
        ch = (f'<h2>{L}の料金改定 {len(r["changes"])}件</h2><p>値下げ{dn}件・値上げ{up}件。毎日の確認で公式料金表の金額が変わったものです。</p>'
              f'<div class="tw"><table class="gt nb"><thead><tr><th>日付</th><th>クリニック</th><th>料金項目</th><th>変更</th></tr></thead><tbody>{lis}</tbody></table></div>')
    pf = "・".join(f"{esc(k)}{v}院" for k, v in r["prefs"])
    grow = ""
    if r.get("clinics_start") and r.get("clinics_end"):
        grow = (f'<p>{L}は{r["days"]}日間、各院の公式サイトを確認しました。掲載院は{r["clinics_start"]}院から{r["clinics_end"]}院に、'
                f'掲載料金は{r["prices_start"]}件から{r["prices_end"]}件に増えています(期間中に追加した料金{r["added"]}件)。単独院の多い都道府県は{pf}です。</p>')
    body = (f'<h1>{L} 美容医療 料金相場レポート</h1>'
            f'<p class="lead">キレイネが毎日確認している美容クリニック公式サイトの料金から、{L}に変わった料金と、月明け({asof})時点の相場(中央値)をまとめました。</p>'
            f'<h2>施術別の料金相場</h2>{table}{ch}<h2>データについて</h2>{grow}'
            f'<p>料金は各院の公式料金表に掲載された金額で、税込かどうかが確認できないものも含みます。製剤・単位数・部位が院によって異なるため、詳しくは各施術ページの一覧で確認してください。<a href="/guide/method/">編集方針</a></p>'
            f'<p><a href="/report/">レポート一覧</a></p>')
    desc = f'{L}の美容医療の料金相場を、掲載{r["clinics_end"]}院・{r["prices_end"]}件の公式料金から施術別にまとめました。東京・大阪の中央値、料金改定{len(r["changes"])}件も掲載。'
    page(f'report/{r["month"]}', f'{L} 美容医療 料金相場レポート｜ボトックス・ヒアルロン酸ほか｜キレイネ', desc,
         [("トップ", "/"), ("料金相場レポート", "/report/"), (L, f'/report/{r["month"]}/')], body)
    return f'report/{r["month"]}/'
