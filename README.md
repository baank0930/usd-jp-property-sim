# 🏠 ドル建て投資家の日本不動産シミュレーター (Streamlit版)

「**円では儲かったのに、ドルでは…?**」を可視化する投資シミュレーター。
日本不動産をドル建てで評価し、為替の波が損益・IRR・損益分岐点をどう左右するかを見える化します。
FT (フィナンシャル・タイムズ) 風のペーパーピンク × ティール × クラレットの色彩。

同梱の `standalone.html` はサーバー不要の単一HTML版 (オフライン動作) です。

## 機能

- **現状分析**: 購入日(2000年以降)から当時のUSD/JPYを自動取得 → 売却(今日 or 未来日付+想定レート)で
  ドル損益・円損益・IRRを並列表示。為替/価格/家賃に分解したウォーターフォール付き
- **家賃収入**: 年間グロス額を入力。各月の実績レート(未来分は想定レート)でドル換算
- **税・経費**: 購入諸費用% / 売却仲介手数料(代金×3%+6万円×1.1) / 譲渡所得税(5年超=20.315%、5年以下=39.63%を自動判定)
- **ブレークイーブン分析**: 売却予定日を固定し、①損益分岐レート ②損益分岐売却価格 ③分岐曲線(黒字/赤字領域塗り分け) ④レート別分岐価格表
- **感度マトリクス**: 売却為替 × 売却価格 → ドル損益率のヒートマップ
- 為替データ: ECB参考レート由来の月次平均 2000-01〜 内蔵 (`data/fx_monthly.csv`) + 起動時にライブ取得を試みる

## 構成

```
├── app.py               # Streamlit UI
├── sim_core.py          # 純粋計算ロジック (UI非依存・単体テスト対象)
├── data/fx_monthly.csv  # 月次USD/JPY (2000-01〜)
├── tests/test_core.py   # コアのテスト
├── standalone.html      # 単一HTML版 (サーバー不要)
├── requirements.txt
└── .streamlit/config.toml  # FT風テーマ
```

## クイックスタート (ローカル)

```bash
pip install -r requirements.txt
streamlit run app.py
# → ブラウザで http://localhost:8501
```

## テスト

```bash
python3 tests/test_core.py   # または pytest tests/
```

## GitHubへ公開する手順

このフォルダは既にgitコミット済みです。GitHubで**空のリポジトリ**を作成してから:

```bash
cd usd-jp-property-sim
git remote add origin https://github.com/<あなたのユーザー名>/<リポジトリ名>.git
git push -u origin main
```

GitHub CLI があれば `gh repo create <リポジトリ名> --public --source=. --push` も可能です。

## Streamlit Community Cloud で無料公開 (iOS対応)

1. 上記の手順で GitHub へ push
2. [share.streamlit.io](https://share.streamlit.io) をGitHubアカウントでサインアップ
3. 「New app」→ リポジトリ / ブランチ `main` / メインファイル `app.py` → **Deploy**
4. 数分で `https://<アプリ名>.streamlit.app` が公開されます

### iPhone (iOS) での使い方

- Safari で公開URLを開く → 共有ボタン → **「ホーム画面に追加」** で全画面アプリのように使えます
- 入力項目は左上の **≡ (サイドバー)** にまとめてあります。画面が狭いiOSではレイアウトが自動で縦積みになります
- ※ ネイティブiOSアプリではありません。WebアプリとしてSafari/Chromeで動作します

## 計算仕様・免責

- 為替はECB参考レート由来の**月次平均**を日付間で補間 (日中の変動は反映しない簡易モデル)
- 取得費=購入価格+諸費用、減価償却は未考慮 (税額は保守側)
- 家賃は管理費・固定資産税・空室・修繕・所得税を含まないグロス額
- IRRは「購入時に全額支払 → 毎月家賃受取 → 売却時に手取額受領」の月次キャッシュフローを年率換算。ローン(レバレッジ)は考慮外
- 未来の日付・レートは**想定入力**であり、実際の値を保証しません。投資判断はご自身の責任でお願いします
