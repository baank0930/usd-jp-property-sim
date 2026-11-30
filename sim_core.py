# -*- coding: utf-8 -*-
"""
ドル建て投資家の日本不動産シミュレーター — コア計算ロジック (UI非依存)

為替データ: 欧州中央銀行 (ECB) 参考レート由来の月次平均 (2000-01〜)
            data/fx_monthly.csv  [year, month, rate]
"""
import csv
import math
import os
from datetime import date

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(_BASE_DIR, "data", "fx_monthly.csv")

BASE_ABS = 2000 * 12                     # 2000-01 の絶対月index (年*12 + 月-1)
TODAY = date.today().isoformat()


def _load_fx():
    rows = []
    with open(DATA_PATH, encoding="utf-8") as f:
        for rec in csv.DictReader(f):
            rows.append((int(rec["year"]), int(rec["month"]), float(rec["rate"])))
    return rows


FX = _load_fx()
_LAST = len(FX) - 1
_LAST_AVG = FX[_LAST][2]
_ORD = [date(y, m, 15).toordinal() for y, m, _ in FX]   # 月15日を代表点に補間


def mi(y: int, m: int) -> int:
    """年月 → 0始まりの月index"""
    return y * 12 + (m - 1) - BASE_ABS


def fx_on_date(ds: str) -> float:
    """'YYYY-MM-DD' → 補間レート (データ範囲外は端の値)"""
    y, m, d = int(ds[:4]), int(ds[5:7]), int(ds[8:10])
    t = date(y, m, d).toordinal()
    if t <= _ORD[0]:
        return FX[0][2]
    if t >= _ORD[_LAST]:
        return FX[_LAST][2]
    i = 0
    while i < _LAST and _ORD[i + 1] <= t:
        i += 1
    r0, r1 = FX[i][2], FX[i + 1][2]
    return r0 + (r1 - r0) * (t - _ORD[i]) / (_ORD[i + 1] - _ORD[i])


def monthly_rate_at(i: int, fut: float) -> float:
    """月indexの換算レート: データ内=月平均, 未来=fut"""
    return FX[i][2] if i <= _LAST else fut


def _js_round(x: float) -> int:
    """JS Math.round 相当 (正数の0.5は切上げ)"""
    return int(math.floor(x + 0.5))


def brokerage_jpy(sale_price: float) -> int:
    """売却仲介手数料: 代金×3%+6万円 ×1.1 (簡易)"""
    return _js_round((sale_price * 0.03 + 60000) * 1.1)


def holding_years(buy_ds: str, sell_ds: str) -> float:
    """1月1日基準の保有年数 (譲渡税の長期/短期判定用)"""
    by, bm, bd = int(buy_ds[:4]), int(buy_ds[5:7]), int(buy_ds[8:10])
    sy = int(sell_ds[:4])
    return (date(sy, 1, 1).toordinal() - date(by, bm, bd).toordinal()) / 365.25


def irr(cf):
    """内部利益率 (月次キャッシュフロー → 月次IRR, bisection)。不能なら None"""
    def f(r):
        s = 0.0
        for i, c in enumerate(cf):
            if c == 0:
                continue
            d = (1 + r) ** i
            t = c / d if d > 0 else (1e300 if c > 0 else -1e300)
            s += t
            if math.isinf(s) or math.isnan(s):
                s = 1e300 if s > 0 else -1e300
        return s

    lo, hi = -0.95, 5.0
    flo, fhi = f(lo), f(hi)
    if not (math.isfinite(flo) and math.isfinite(fhi)) or flo * fhi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        fm = f(mid)
        if abs(fm) < 1e-8:
            return mid
        if flo * fm <= 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return (lo + hi) / 2


def annualize(mIRR):
    """月次IRR → 年率"""
    return None if mIRR is None else (1 + mIRR) ** 12 - 1


def calc(p: dict) -> dict:
    """メイン計算。

    p: buyDS, sellDS, buyPriceJPY, salePriceJPY, buyRate, sellRate,
       annualRentJPY, costPct, futureRate
    """
    buy_ds, sell_ds = p["buyDS"], p["sellDS"]
    buy_abs = mi(int(buy_ds[:4]), int(buy_ds[5:7]))
    sell_abs = mi(int(sell_ds[:4]), int(sell_ds[5:7]))
    n = sell_abs - buy_abs

    costs = _js_round(p["buyPriceJPY"] * p["costPct"] / 100)
    invested_jpy = p["buyPriceJPY"] + costs
    invested_usd = invested_jpy / p["buyRate"]

    brok = brokerage_jpy(p["salePriceJPY"])
    hy = holding_years(buy_ds, sell_ds)
    long_term = hy > 5
    tax_rate = 0.20315 if long_term else 0.3963
    gain = p["salePriceJPY"] - brok - invested_jpy          # 取得費=価格+諸費用 (償却は未考慮)
    tax = max(0.0, gain) * tax_rate
    net_sale_jpy = p["salePriceJPY"] - brok - tax
    net_sale_usd = net_sale_jpy / p["sellRate"]

    rent_m = p["annualRentJPY"] / 12
    rent_jpy = rent_m * n
    rent_usd = 0.0
    cf_usd = [0.0] * (n + 1)
    cf_jpy = [0.0] * (n + 1)
    cf_usd[0] = -invested_usd
    cf_jpy[0] = -float(invested_jpy)
    for k in range(1, n + 1):
        rr = monthly_rate_at(buy_abs + k, p["futureRate"])
        rent_usd += rent_m / rr
        cf_usd[k] += rent_m / rr
        cf_jpy[k] += rent_m
    cf_usd[n] += net_sale_usd
    cf_jpy[n] += net_sale_jpy

    pl_usd = net_sale_usd + rent_usd - invested_usd
    pl_jpy = net_sale_jpy + rent_jpy - invested_jpy

    # 内訳 (参考): 為替 = 元本×(1/S−1/B)、価格 = (手取−投資額)/S
    fx_pl = invested_jpy * (1 / p["sellRate"] - 1 / p["buyRate"])
    price_pl = (net_sale_jpy - invested_jpy) / p["sellRate"]

    return dict(
        nMonths=n, costsJPY=costs, investedJPY=invested_jpy, investedUSD=invested_usd,
        brokJPY=brok, taxJPY=tax, taxRate=tax_rate, longTerm=long_term, hYears=hy,
        gainJPY=gain, netSaleJPY=net_sale_jpy, netSaleUSD=net_sale_usd,
        rentJPY=rent_jpy, rentUSD=rent_usd, rentM=rent_m,
        plUSD=pl_usd, plJPY=pl_jpy,
        plUSDPct=pl_usd / invested_usd * 100 if invested_usd > 0 else 0.0,
        plJPYPct=pl_jpy / invested_jpy * 100 if invested_jpy > 0 else 0.0,
        fxPL=fx_pl, pricePL=price_pl,
        irrUSD=irr(cf_usd), irrJPY=irr(cf_jpy),
    )


def be_context(st_: dict, be_ds: str):
    """ブレークイーブン分析用コンテキスト。

    売却予定日 be_ds を固定し、ドル損益がゼロになる組合せを求める。
    過去分の家賃は実績レートで確定 (ドル額固定)、未来分は想定レートで換算。
    st_: calc() と同じキー。日付不備なら None。
    戻り値: beRate(price)→分岐レート, bePrice(rate)→分岐価格, plUSD(price, rate)→損益 ほか
    """
    buy_ds = st_["buyDS"]
    buy_abs = mi(int(buy_ds[:4]), int(buy_ds[5:7]))
    be_abs = mi(int(be_ds[:4]), int(be_ds[5:7]))
    now_abs = mi(int(TODAY[:4]), int(TODAY[5:7]))
    n_b = be_abs - buy_abs
    if n_b <= 0 or st_["buyPriceJPY"] <= 0:
        return None

    costs = _js_round(st_["buyPriceJPY"] * st_["costPct"] / 100)
    invested_jpy = st_["buyPriceJPY"] + costs
    invested_usd = invested_jpy / st_["buyRate"]
    tax_rate = 0.20315 if holding_years(buy_ds, be_ds) > 5 else 0.3963
    rent_m = st_["annualRentJPY"] / 12
    hist_m = max(0, min(be_abs, now_abs) - buy_abs)   # 実績レートで確定済みの月数
    fut_m = max(0, be_abs - now_abs)                  # 未来想定の月数
    rent_usd_h = sum(rent_m / monthly_rate_at(buy_abs + k, st_["futureRate"])
                     for k in range(1, hist_m + 1))
    rent_jpy_f = rent_m * fut_m
    denom = invested_usd - rent_usd_h                 # 家賃でまだ回収できていないドル額

    def net_jpy(price):
        b = brokerage_jpy(price)
        return price - b - max(0.0, price - b - invested_jpy) * tax_rate

    def pl_usd(price, rate):
        return (net_jpy(price) + rent_jpy_f) / rate + rent_usd_h - invested_usd

    def be_rate(price):
        return (net_jpy(price) + rent_jpy_f) / denom if denom > 0 else float("nan")

    def be_price(rate):
        if denom <= 0 or pl_usd(0.0, rate) >= 0:
            return 0.0
        lo = 0.0
        hi = max(float(invested_jpy), float(st_["salePriceJPY"]), denom * rate, 1.0)
        while pl_usd(hi, rate) <= 0 and hi < 1e12:
            hi *= 2
        for _ in range(80):
            mid = (lo + hi) / 2
            if pl_usd(mid, rate) > 0:
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2

    return dict(nB=n_b, histM=hist_m, futM=fut_m, investedJPY=invested_jpy,
                investedUSD=invested_usd, rentUSDh=rent_usd_h, rentJPYf=rent_jpy_f,
                denom=denom, taxRate=tax_rate, netJPY=net_jpy, plUSD=pl_usd,
                beRate=be_rate, bePrice=be_price)
