# -*- coding: utf-8 -*-
"""ドル建て投資家の日本不動産シミュレーター (Streamlit版)

「円では儲かったのに、ドルでは…?」を可視化する投資シミュレーター。
FT (フィナンシャル・タイムズ) 風の色彩で、現状分析・ブレークイーブン・感度分析を提供します。
"""
import math
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

import sim_core as sc

st.set_page_config(page_title="ドル建て日本不動産シミュレーター", page_icon="🏠",
                   layout="wide", initial_sidebar_state="collapsed")

# ---- FT風カラー ----
INK, GRAY = "#33302E", "#8C8577"
TEAL, CLARET = "#0D7680", "#990F3D"
GOLD, OXFORD = "#A9761C", "#0F5499"
PAPER, LINEC, GRIDC = "#FFF1E5", "#CCC1B7", "#E7DCCE"

st.markdown("""<style>
.block-container{padding:1.1rem 1rem 2.5rem;}
[data-testid="stMetricValue"]{font-size:1.35rem;}
[data-testid="stMetricLabel"] p{font-size:.78rem;}
[data-testid="stSidebar"] .block-container{padding-top:.9rem;}
hr{margin:.35rem 0;}
</style>""", unsafe_allow_html=True)


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_live_rate():
    """最新レートを取得 (失敗時 None → 埋め込み値にフォールバック)"""
    for url in ("https://api.frankfurter.dev/v1/latest?base=USD&symbols=JPY",
                "https://api.frankfurter.app/latest?from=USD&to=JPY"):
        try:
            j = requests.get(url, timeout=4).json()
            v = j.get("rates", {}).get("JPY")
            if v and 50 < float(v) < 400:
                return float(v), j.get("date")
        except Exception:
            continue
    return None


def jpy(v):
    s = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1e8:
        return f"{s}{a / 1e8:.2f}億円"
    if a >= 1e4:
        return f"{s}{round(a / 1e4):,.0f}万円"
    return f"{s}{round(a):,.0f}円"


def usd_abs(v):
    s = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1e6:
        return f"{s}${a / 1e6:.2f}M"
    if a >= 1e4:
        return f"{s}${a / 1e3:.1f}k"
    return f"{s}${round(a):,}"


def usd_pl(v):
    return ("+" if v >= 0 else "-") + usd_abs(v).lstrip("-")


def pct_s(x, d=1):
    return ("+" if x >= 0 else "") + f"{x:.{d}f}%"


def irr_s(x):
    return "— (計算不能)" if x is None else pct_s(x * 100)


def base_layout(fig, h=340):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=INK, size=12,
                  family="'Hiragino Kaku Gothic ProN','Noto Sans JP',sans-serif"),
        height=h, margin=dict(l=10, r=14, t=34, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
    )
    fig.update_xaxes(gridcolor=GRIDC, zeroline=False)
    fig.update_yaxes(gridcolor=GRIDC, zeroline=False)
    return fig


TODAY = date.today()
LIVE = fetch_live_rate()
LIVE_RATE = LIVE[0] if LIVE else None
LAST_AVG = sc.FX[-1][2]

ss = st.session_state
ss.setdefault("sale_price", 6500)
ss.setdefault("sell_date", TODAY)
ss.setdefault("be_date", TODAY + timedelta(days=1826))
ss.setdefault("manual_rate", 160.0)

# ================= 入力 (サイドバー) =================
with st.sidebar:
    st.markdown("### 🏠 ドル建て日本不動産")
    st.caption(f"為替データ: 2000-01〜{sc.FX[-1][0]}-{sc.FX[-1][1]:02d} 月次 (ECB参考レート)")

    st.markdown("**1) いつ買ったか**")
    buy_date = st.date_input("購入日 (2000年以降)", value=date(2012, 6, 1),
                             min_value=date(2000, 1, 1), max_value=date(2050, 12, 31))
    buy_man = st.number_input("物件価格 (万円)", min_value=1, value=5000, step=100)
    has_rent = st.radio(
        "賃貸収入", ["あり (賃貸運用)", "なし (物件単体)"], horizontal=True, index=0,
        help="「なし」は家賃収入0として、値上がり益と為替のみで物件単体を評価します") == "あり (賃貸運用)"
    if has_rent:
        rent_man = st.number_input("年間家賃 グロス (万円)", min_value=0, value=280, step=10)
    else:
        rent_man = 0
    cost_pct = st.number_input("購入諸費用 (%)", min_value=0.0, max_value=30.0,
                               value=7.0, step=0.5,
                               help="仲介手数料・登記・不動産取得税等の合計目安")

    buy_rate_auto = sc.fx_on_date(buy_date.isoformat())
    st.info(f"購入時レート: **{buy_rate_auto:.2f} 円/USD** (自動取得)")
    override = st.checkbox("購入レートを手動上書き")
    if override:
        buy_rate = st.number_input("購入時レート (円/USD)", min_value=1.0, max_value=400.0,
                                   value=float(round(buy_rate_auto, 2)), step=0.1)
    else:
        buy_rate = buy_rate_auto

    st.divider()
    st.markdown("**2) 売る**")
    sc1, sc2 = st.columns([3, 1])
    sell_date = sc1.date_input("売却日 (未来も可)", min_value=date(2000, 1, 1),
                               max_value=date(2050, 12, 31), key="sell_date")
    if sc2.button("今日", ):
        ss["sell_date"] = TODAY
        st.rerun()
    if sell_date < buy_date:
        sell_date = buy_date
        ss["sell_date"] = sell_date

    max_man = int(max(100, buy_man * 3))
    ss["sale_price"] = st.slider("売却価格 (万円)", 0, max_man,
                                 value=int(min(ss["sale_price"], max_man)),
                                 step=max(1, int(max_man / 200)))

    is_future = sell_date > TODAY
    fx_mode = st.selectbox("売却時の為替", ["自動 (データ / ライブ)", "手動で設定"])
    manual_rate = ss["manual_rate"]
    if fx_mode.startswith("手動") or is_future:
        manual_rate = st.slider("想定レート (円/USD)", 60.0, 280.0, manual_rate, 0.5)
        ss["manual_rate"] = manual_rate

    st.divider()
    if LIVE:
        st.caption(f"ライブレート: **{LIVE_RATE:.2f}円** ({LIVE[1]}) ✅")
    else:
        st.caption(f"ライブ取得不可 → 埋め込み最新 {LAST_AVG:.2f}円 を使用")

# ================= 計算 =================
buy_ds, sell_ds = buy_date.isoformat(), sell_date.isoformat()

if is_future:
    sell_rate, fx_src = manual_rate, "未来日付 → 想定入力"
elif fx_mode.startswith("自動"):
    if sell_date == TODAY and LIVE_RATE:
        sell_rate, fx_src = LIVE_RATE, f"ライブ ({LIVE[1]})"
    else:
        sell_rate, fx_src = sc.fx_on_date(sell_ds), "データ補間"
else:
    sell_rate, fx_src = manual_rate, "手動設定"

future_rate = sell_rate if is_future else (LIVE_RATE if LIVE_RATE else LAST_AVG)

P = dict(buyDS=buy_ds, sellDS=sell_ds, buyPriceJPY=buy_man * 10000,
         salePriceJPY=ss["sale_price"] * 10000, buyRate=buy_rate, sellRate=sell_rate,
         annualRentJPY=rent_man * 10000, costPct=float(cost_pct), futureRate=future_rate)
R = sc.calc(P)

# ================= 現状分析 =================
st.markdown("# 🏠 ドル建て投資家の日本不動産シミュレーター")
st.caption("「円では儲かったのに、ドルでは…?」— 購入時のレートで買い、売る時のレートで換算します。")

hold_y, hold_m = divmod(R["nMonths"], 12)
mode_note = "" if has_rent else " ・ 評価: **物件単体 (家賃なし)**"
st.caption(f"保有期間: **{hold_y}年{hold_m}ヶ月** ({R['nMonths']}ヶ月) ・ 売却時為替: **{sell_rate:.2f}円** ({fx_src}){mode_note}")

c1, c2, c3, c4 = st.columns(4)
c1.metric("💵 結局ドルでいくら?", usd_pl(R["plUSD"]), f"投資額比 {pct_s(R['plUSDPct'])}")
c2.metric("IRR (ドル・年率)", irr_s(sc.annualize(R["irrUSD"])),
          f"円建て {irr_s(sc.annualize(R['irrJPY']))}", delta_color="off")
if has_rent:
    c3.metric("累計家賃 (ドル)", "+" + usd_abs(R["rentUSD"]),
              f"円建て {jpy(R['rentJPY'])}", delta_color="off")
else:
    c3.metric("評価方式", "物件単体", "家賃収入を含めない", delta_color="off")
c4.metric("投資総額 (ドル)", usd_abs(R["investedUSD"]),
          f"諸費用込み {jpy(R['investedJPY'])}", delta_color="off")

d1, d2 = st.columns(2)
breakdown = f"為替 {usd_pl(R['fxPL'])} / 価格 {usd_pl(R['pricePL'])}"
if has_rent:
    breakdown += f" / 家賃 +{usd_abs(R['rentUSD'])}"
d1.metric("🇺🇸 ドル建ての損益",
          f"{usd_pl(R['plUSD'])} ({pct_s(R['plUSDPct'])})", breakdown, delta_color="off")
d2.metric("🇯🇵 円建ての損益 (参考)",
          f"{jpy(R['plJPY'])} ({pct_s(R['plJPYPct'])})",
          "同じ取引を円のみで評価した場合", delta_color="off")

# 内訳ウォーターフォール
if has_rent:
    wf_measure = ["relative", "relative", "relative", "total"]
    wf_x = ["為替の影響", "価格・売却損益", "家賃収入", "ドル損益 合計"]
    wf_y = [R["fxPL"], R["pricePL"], R["rentUSD"]]
    wf_text = [usd_pl(R["fxPL"]), usd_pl(R["pricePL"]), "+" + usd_abs(R["rentUSD"]), usd_pl(R["plUSD"])]
else:
    wf_measure = ["relative", "relative", "total"]
    wf_x = ["為替の影響", "価格・売却損益", "ドル損益 合計"]
    wf_y = [R["fxPL"], R["pricePL"]]
    wf_text = [usd_pl(R["fxPL"]), usd_pl(R["pricePL"]), usd_pl(R["plUSD"])]
wf = go.Figure(go.Waterfall(
    measure=wf_measure, x=wf_x, y=wf_y, text=wf_text,
    textposition="outside",
    decreasing_marker_color=CLARET, increasing_marker_color=TEAL, totals_marker_color=OXFORD,
    connector_line_color=GRAY,
))
wf.update_layout(title="ドル損益の内訳 (為替 / 価格 / 家賃)")
base_layout(wf, h=330)
st.plotly_chart(wf, width="stretch", config={"displayModeBar": False})

# USD/JPY チャート
fx_dates = [date(y, m, 15) for y, m, _ in sc.FX]
fx_rates = [r for _, _, r in sc.FX]
fig = go.Figure()
fig.add_vrect(x0=buy_date, x1=min(sell_date, fx_dates[-1]),
              fillcolor="rgba(169,118,28,.10)", line_width=0)
fig.add_trace(go.Scatter(x=fx_dates, y=fx_rates, mode="lines", name="USD/JPY (月平均)",
                         line=dict(color=TEAL, width=2)))
fig.add_trace(go.Scatter(x=[buy_date], y=[buy_rate], mode="markers+text",
                         text=[f"購入 @{buy_rate:.1f}"], textposition="top right",
                         marker=dict(color=TEAL, size=12, line=dict(color=PAPER, width=2)),
                         name="購入"))
sell_style = (dict(color=CLARET, size=12, symbol="circle-open", line=dict(color=CLARET, width=2.5))
              if is_future else
              dict(color=CLARET, size=12, line=dict(color=PAPER, width=2)))
fig.add_trace(go.Scatter(x=[sell_date], y=[sell_rate], mode="markers+text",
                         text=[f"売却{'想定' if is_future else ''} @{sell_rate:.1f}"],
                         textposition="top right", marker=sell_style,
                         name="売却" + ("(未来)" if is_future else "")))
fig.update_layout(title="USD/JPY と購入・売却ポイント")
base_layout(fig, h=330)
st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

# 明細
rows = [
    ("購入価格", P["buyPriceJPY"], P["buyPriceJPY"] / P["buyRate"], f"レート {P['buyRate']:.2f}円"),
    ("購入諸費用", R["costsJPY"], R["costsJPY"] / P["buyRate"], f"{P['costPct']:g}% (仲介・登記・取得税等)"),
    ("投資総額", R["investedJPY"], R["investedUSD"], "購入時レートで換算"),
    ("売却価格", P["salePriceJPY"], P["salePriceJPY"] / P["sellRate"], f"レート {P['sellRate']:.2f}円"),
    ("売却仲介手数料", -R["brokJPY"], -R["brokJPY"] / P["sellRate"], "代金×3%+6万円×1.1"),
    ("譲渡所得税等", -R["taxJPY"], -R["taxJPY"] / P["sellRate"],
     f"{'長期(5年超)' if R['longTerm'] else '短期'} {R['taxRate'] * 100:.3f}%・課税譲渡益 {jpy(R['gainJPY'])}"),
    ("売却手取額", R["netSaleJPY"], R["netSaleUSD"], "売却価格−仲介−譲渡税"),
    ("ドル建て損益", None, R["plUSD"], f"IRR 年率 {irr_s(sc.annualize(R['irrUSD']))}"),
    ("円建て損益", R["plJPY"], None, f"IRR 年率 {irr_s(sc.annualize(R['irrJPY']))}"),
]
if has_rent:
    rows.insert(3, ("家賃収入 (グロス)", R["rentJPY"], R["rentUSD"],
                    f"{R['nMonths']}ヶ月 × 月額{jpy(R['rentM'])}・受取月レート換算"))
df = pd.DataFrame(
    [[lbl, "—" if j is None else jpy(j), "—" if u is None else usd_pl(u), note]
     for lbl, j, u, note in rows],
    columns=["項目", "円 (JPY)", "ドル (USD)", "備考"],
)
st.dataframe(df, hide_index=True, width="stretch")

# ================= ブレークイーブン分析 =================
st.subheader("⚖ ブレークイーブン分析 — 将来の為替×価格の損益分岐点")
st.caption("簡素推測: 売却予定日を固定し、ドル損益がゼロになる境界を計算。"
           "過去分の家賃は実績レートで確定済み、未来分は想定レートで換算します。"
           + ("" if has_rent else " **現在は家賃なし(物件単体)の分岐点です。**"))

bc1, bc2 = st.columns([1, 2])
default_be = max(ss["be_date"], buy_date + timedelta(days=1))
be_date = bc1.date_input("売却予定日 (未来を推奨)", value=default_be,
                         min_value=buy_date + timedelta(days=1), max_value=date(2050, 12, 31))
ss["be_date"] = be_date
if bc2.button("↺ 上の売却日に合わせる"):
    ss["be_date"] = sell_date
    st.rerun()

ctx = sc.be_context(P, be_date.isoformat())

if ctx is None:
    st.warning("売却予定日を購入日より後に設定してください。")
elif ctx["denom"] <= 0:
    st.success("✅ **常に黒字** — 確定済み家賃 (ドル) が投資額を上回り、損益分岐点は存在しません。")
else:
    be_y, be_m = divmod(ctx["nB"], 12)
    rent_info = (f" ・ 確定家賃 {usd_abs(ctx['rentUSDh'])} / 未来家賃 {jpy(ctx['rentJPYf'])}"
                 if has_rent else "")
    st.caption(f"保有: **{be_y}年{be_m}ヶ月** ({ctx['nB']}ヶ月・うち未来分 {ctx['futM']}ヶ月)" + rent_info)

    r_be = ctx["beRate"](P["salePriceJPY"])
    p_be = ctx["bePrice"](P["sellRate"])
    m1, m2 = st.columns(2)
    if math.isfinite(r_be) and 5 < r_be < 900:
        if P["sellRate"] > r_be:
            sub1 = f"現想定 {P['sellRate']:.1f}円 → あと {P['sellRate'] - r_be:.1f}円 の円高まで黒字余裕"
        else:
            sub1 = f"現想定 {P['sellRate']:.1f}円 → あと {r_be - P['sellRate']:.1f}円 の円安で損益ゼロ"
        m1.metric("損益分岐レート (売却価格は現在入力のまま)", f"{r_be:.1f} 円", sub1, delta_color="off")
    else:
        m1.metric("損益分岐レート", "—", "分岐レートが表示範囲を超過", delta_color="off")

    if p_be > 0:
        dp = p_be - P["salePriceJPY"]
        pct_p = pct_s((p_be / P["salePriceJPY"] - 1) * 100) if P["salePriceJPY"] > 0 else "—"
        sub2 = (f"あと {abs(round(dp / 10000)):,}万円 高く売れればゼロ ({pct_p})"
                if dp > 0 else
                f"現想定より {abs(round(dp / 10000)):,}万円 安くてもゼロ ({pct_p})")
        m2.metric("損益分岐売却価格 (レートは現在入力のまま)", jpy(p_be), sub2, delta_color="off")
    else:
        m2.metric("損益分岐売却価格", "0円でも黒字", "このレートでは現条件でもドル黒字", delta_color="off")

    # 分岐曲線チャート
    p_max = max(P["salePriceJPY"], ctx["investedJPY"], 1) * 1.5
    pts_p, pts_r = [], []
    for k in range(73):
        pr = p_max * k / 72
        rr = ctx["beRate"](pr)
        if math.isfinite(rr) and 5 < rr < 500:
            pts_p.append(pr / 10000)   # 万円
            pts_r.append(rr)
    if len(pts_p) >= 2:
        r_lo = max(35.0, math.floor((min([P["sellRate"]] + pts_r) - 14) / 10) * 10)
        r_hi = min(500.0, math.ceil((max([P["sellRate"]] + pts_r) + 14) / 10) * 10)
        if r_hi - r_lo < 60:
            r_hi = r_lo + 60

        bfig = go.Figure()
        clamped = [min(max(v, r_lo), r_hi) for v in pts_r]
        bfig.add_trace(go.Scatter(x=pts_p + [pts_p[-1], pts_p[0]], y=clamped + [r_hi, r_hi],
                                  fill="toself", fillcolor="rgba(153,15,61,.10)", line_width=0,
                                  hoverinfo="skip", showlegend=True, name="ドル赤字領域"))
        bfig.add_trace(go.Scatter(x=pts_p + [pts_p[-1], pts_p[0]], y=clamped + [r_lo, r_lo],
                                  fill="toself", fillcolor="rgba(13,118,128,.16)", line_width=0,
                                  hoverinfo="skip", showlegend=True, name="ドル黒字領域"))
        bfig.add_trace(go.Scatter(x=pts_p, y=pts_r, mode="lines", name="損益分岐ライン",
                                  line=dict(color=INK, width=2.6)))
        for v, lbl in ((sc.FX[0][2] if False else min(r[2] for r in sc.FX), "過去安値"),
                       (max(r[2] for r in sc.FX), "過去高値")):
            if r_lo < v < r_hi:
                bfig.add_hline(y=v, line_dash="dot", line_color=GOLD,
                               annotation_text=f"{lbl} {v:.1f}円",
                               annotation_position="top right",
                               annotation_font_color=GOLD)
        bfig.add_vline(x=ctx["investedJPY"] / 10000, line_dash="dot", line_color=GRAY,
                       annotation_text=f"取得額 {round(ctx['investedJPY'] / 10000):,}万",
                       annotation_position="top left", annotation_font_color=GRAY)
        dot_col = TEAL if ctx["plUSD"](P["salePriceJPY"], P["sellRate"]) > 0 else CLARET
        bfig.add_trace(go.Scatter(x=[P["salePriceJPY"] / 10000], y=[P["sellRate"]],
                                  mode="markers+text", name="現在想定",
                                  text=[f"現在想定 {P['sellRate']:.0f}円・{round(P['salePriceJPY'] / 10000):,}万"],
                                  textposition="top left",
                                  marker=dict(color=dot_col, size=13, line=dict(color=PAPER, width=2))))
        bfig.update_layout(title=f"損益分岐曲線 — 売却予定 {be_date.isoformat()}",
                           xaxis_title="売却価格 (万円)", yaxis_title="売却時レート (円/USD)")
        base_layout(bfig, h=420)
        st.plotly_chart(bfig, width="stretch", config={"displayModeBar": False})

    # レート別 分岐価格テーブル
    be_rows = []
    for r0 in (80, 100, 120, 140, 160, 180, 200):
        p0 = ctx["bePrice"](float(r0))
        diff = p0 - P["salePriceJPY"]
        be_rows.append([
            f"{r0} 円",
            "0円でも黒字" if p0 == 0 else jpy(p0),
            "—" if p0 == 0 else ("+" if diff >= 0 else "−") + f"{abs(round(diff / 10000)):,}万円",
        ])
    st.dataframe(pd.DataFrame(be_rows, columns=["売却時レート", "損益分岐売却価格", "現入力価格との差"]),
                 hide_index=True, width="stretch")
    st.caption("各行 = そのレートで売ればドル損益がゼロになる売却価格。家賃・税・諸費用は現在の設定を使用。")

# ================= 感度マトリクス =================
st.subheader("🔥 感度マトリクス: 売却為替 × 売却価格 → ドル損益率")
fx_mults = [0.85, 0.925, 1.0, 1.075, 1.15]
pr_mults = [0.7, 0.85, 1.0, 1.15, 1.3]
z, texts, y_labels = [], [], []
for fm in fx_mults:
    row, trow = [], []
    for pm in pr_mults:
        q = dict(P, salePriceJPY=P["salePriceJPY"] * pm, sellRate=P["sellRate"] * fm)
        v = sc.calc(q)["plUSDPct"]
        row.append(v)
        trow.append(pct_s(v))
    z.append(row)
    texts.append(trow)
    y_labels.append(f"{P['sellRate'] * fm:.1f}円 ({fm * 100:.0f}%)")
x_labels = [f"{round(P['salePriceJPY'] * pm / 10000):,}万 ({pm * 100:.0f}%)" for pm in pr_mults]

hfig = go.Figure(go.Heatmap(
    z=z, x=x_labels, y=y_labels, text=texts, texttemplate="%{text}",
    colorscale=[[0, CLARET], [0.5, PAPER], [1, TEAL]], zmid=0,
    showscale=False, xgap=3, ygap=3,
))
hfig.update_layout(title="色がティール(青緑)ほどドル建てで好調、クラレット(赤ワイン)ほど不調")
base_layout(hfig, h=300)
st.plotly_chart(hfig, width="stretch", config={"displayModeBar": False})

st.divider()
st.caption("為替: ECB参考レート由来の月次平均を補間。起動時に最新レートを取得できれば優先使用。 | "
           "税・経費は簡易: 仲介=代金×3%+6万×1.1、譲渡税=長期20.315%/短期39.63% (償却未考慮で保守側)。 | "
           "家賃はグロス額。IRRは現金購入(ローン考慮外)。 | 賃貸なし(物件単体)モードは家賃収入0で評価します。 | "
           "未来の日付は想定入力であり、実際のレート・価格を保証しません。")
