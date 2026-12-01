# -*- coding: utf-8 -*-
"""コアロジックのテスト: `python3 tests/test_core.py` または `pytest tests/`"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import sim_core as sc  # noqa: E402


def approx(a, b, tol):
    return abs(a - b) <= tol


def test_fx_on_date():
    assert approx(sc.fx_on_date("2000-01-01"), 105.10, 0.01)
    assert approx(sc.fx_on_date("2012-06-01"), 79.46, 0.01)
    assert approx(sc.fx_on_date("2026-11-15"), sc.FX[-1][2], 0.01)
    assert approx(sc.fx_on_date("2030-01-01"), sc.FX[-1][2], 0.01)   # 範囲外→最新値


def test_brokerage():
    assert sc.brokerage_jpy(65_000_000) == 2_211_000
    assert sc.brokerage_jpy(50_000_000) == 1_716_000


def _default_params(**kw):
    p = dict(buyDS="2012-06-01", sellDS="2026-11-30", buyPriceJPY=50_000_000,
             salePriceJPY=65_000_000, buyRate=sc.fx_on_date("2012-06-01"),
             sellRate=sc.fx_on_date("2026-11-30"), annualRentJPY=2_800_000,
             costPct=7.0, futureRate=sc.fx_on_date("2026-11-30"))
    p.update(kw)
    return p


def test_main_scenario():
    r = sc.calc(_default_params())
    assert approx(r["plUSD"], 54140, 100)
    assert approx(r["plJPY"], 47_768_607, 5000)
    assert approx(r["fxPL"], -336758, 2)
    # 内訳の合計 = ドル損益
    assert approx(r["fxPL"] + r["pricePL"] + r["rentUSD"], r["plUSD"], 1)
    ann = sc.annualize(r["irrUSD"])
    assert ann is not None and approx(ann, 0.0073, 0.003)


def test_short_term_tax():
    r = sc.calc(_default_params(buyDS="2022-06-01"))
    assert not r["longTerm"]
    assert approx(r["taxRate"], 0.3963, 1e-9)


def test_future_sale_irr():
    r = sc.calc(_default_params(sellDS="2035-04-01", salePriceJPY=70_000_000,
                                sellRate=170.0, futureRate=170.0))
    assert r["irrUSD"] is not None


def test_breakeven_consistency():
    st_ = _default_params()
    ctx = sc.be_context(st_, "2026-11-30")
    assert ctx is not None
    # 分岐価格で損益ゼロ
    p = ctx["bePrice"](st_["sellRate"])
    assert approx(ctx["plUSD"](p, st_["sellRate"]), 0.0, 1.0)
    # 分岐レートで損益ゼロ
    r0 = ctx["beRate"](st_["salePriceJPY"])
    assert approx(ctx["plUSD"](st_["salePriceJPY"], r0), 0.0, 1.0)
    # 既知シナリオ (2012年買・家賃280万/年) の妥当な範囲
    assert 150 < r0 < 260
    assert 30_000_000 < p < 70_000_000


def test_object_only_mode():
    """賃貸なし (物件単体) モード: 家賃0で計算"""
    p = _default_params(annualRentJPY=0)
    r = sc.calc(p)
    assert r["rentUSD"] == 0 and r["rentJPY"] == 0
    # 内訳 = 為替 + 価格 のみ
    assert approx(r["fxPL"] + r["pricePL"], r["plUSD"], 1)
    # BE も家賃なしの分岐点になる
    ctx = sc.be_context(p, "2026-11-30")
    rate0 = p["sellRate"]
    p0 = ctx["bePrice"](rate0)
    assert approx(ctx["plUSD"](p0, rate0), 0.0, 1.0)
    # 家賃ありより分岐価格が高い (家賃の分だけ黒字になりにくい)
    p_rent = sc.be_context(_default_params(), "2026-11-30")["bePrice"](rate0)
    assert p0 > p_rent


def test_breakeven_always_positive():
    ctx = sc.be_context(_default_params(annualRentJPY=50_000_000), "2026-11-30")
    assert ctx["denom"] <= 0
    assert ctx["bePrice"](100.0) == 0.0


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print(f"All {len(fns)} tests passed")
