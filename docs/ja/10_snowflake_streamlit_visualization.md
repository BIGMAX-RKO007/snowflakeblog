# 第 10 章：Streamlit in Snowflake (SiS) 現代データ可視化完全実践 —— ワークスペース開発・ワンクリックデプロイ(展開)から本番ダッシュボードまで

> 本章は **《尚硅谷技術講義執筆規範 (shangguigu-style)》** に基づき根本から再構成されています：
> - **冒頭極簡比較**：コンテナランタイム (SPCS) vs 従来型ウェアハウスランタイム (Warehouse) の本質的差異と約 90% のコスト格差を直撃；
> - **近代的ライフサイクル確立**：モダンワークスペース（Workspace）を軸とする **Dev（安全隔離開発） $\to$ Test（即時検証） $\to$ Deploy（ワンクリック展開）** の標準リリースフローを確立；
> - **本番の落とし穴回避**：15 分 WebSocket 自動切断スリープ機能と `.streamlit/config.toml` による課金防護壁を完全解説；
> - **環境前提ゼロの事実主義**：東京リージョンの実稼働 Snowflake アカウント（`mvfryvt-nv04752`）で全コードを検証済み。再現可能な本番水準のスキーマ探査ダッシュボード（Schema Table Inspector）を提供します。
> - **非構造化ファイルの実践**：10.1 / 10.2 を追加。ローカルと SiS のデュアルモードで動作する Stage ファイルビューア（PDF / Excel / CSV / HTML）を提供し、8 種類のサンプルでローカル検証済み。

---

## 🎯 導入：開門見山、極限までシンプルなメンタルモデル

外部 API データの取り込みが完了したデータエンジニアが次に直面する核心的課題は、**「無機質な SQL テーブルを、いかにして迅速に操作性と即時応答性を備えたダッシュボードへ昇華させるか？」** です。

従来、可視化ダッシュボードの構築には外部 BI ツール（Tableau、PowerBI 等）の導入や Web アプリの自作が必要でした。これらは接続文字列の管理負荷だけでなく、**データ参照のたびに公衆網を経由してデータを移動させる必要があり、遅延とセキュリティ漏洩の温床**となっていました。

Snowflake が投入した **Streamlit in Snowflake（略称 SiS）** は、この旧来の構成を根底から覆しました。世界標準の Python 可視化フレームワーク Streamlit が、**Snowflake のコア計算エンジン内部へネイティブ統合**されたのです！

### 外部 BI vs Streamlit in Snowflake (SiS) のアーキテクチャ対比

```
【従来の外部 BI 構成（長大な経路・資格情報露出・データ外部移送）】
  ┌─────────────────┐      ODBC/JDBC 接続         ┌──────────────────┐     公衆網転送     ┌─────────────────┐
  │  Snowflake DWH  │ <═════════════════════════> │   外部 BI サーバ  │ ══════════════> │ ユーザーブラウザ │
  └─────────────────┘                              └──────────────────┘                  └─────────────────┘
                                                     ▲ 接続アカウントの管理漏洩リスク
                                                     ▲ 表示遅延が大きく、ガバナンス境界外へ流出

【Streamlit in Snowflake ネイティブ構成（外部不要・パスワード不要・倉内即時描画）】
  ┌────────────────────────────────────────────────────────────────────────┐
  │ Snowflake ガバナンス・計算境界内部                                     │
  │                                                                        │
  │   Streamlit 実行基盤（SPCS コンテナ または 仮想ウェアハウス）            │
  │       │                                                                │
  │       ├───── 1. パスワード不要でセッション取得 ──> conn = st.connection("snowflake") │
  │       │                                                                │
  │       └───── 2. 倉内メモリで即時レンダリング ───> st.metric / st.line_chart │
  │                       │                                                │
  │   【近代的開発フロー】：ワークスペース (Dev) ──> 即時プレビュー (Test) ──> 右上 [展開] (Deploy)│
  └───────────────────────┼────────────────────────────────────────────────┘
                          ▼ Snowsight Web UI 内部にセキュアに埋め込み描画
                  ┌─────────────────┐
                  │ ユーザーブラウザ │ (アクセス者自身の Snowflake RBAC 権限を完全継承)
                  └─────────────────┘
```

---

## ⚖️ 1. 2大ランタイムの徹底選定：コンテナで実行 (Container) vs ウェアハウスで実行 (Warehouse)

Snowflake 上で Streamlit アプリを構築する際、最初に直面する最も重要な技術判断は、**「どの実行基盤（Python Runtime）を選択するか？」** です。

新規作成ウィザードにおいて、**Snowflake 公式は左側の「コンテナで実行 (Run on Container)」に最初からデフォルトの青いチェックマーク（✔️ Default）を付与しています**。これはプラットフォーム全体の戦略的進化を象徴しています：

![Snowflake ウィザード内の2種類のPython環境選択（コンテナで実行 vs ウェアハウスで実行）](../images/10_06_repository_creation_modal_runtimes.png)

### 📊 核心的技術仕様と実際のコスト対比

| 比較評価軸 | 左カード：コンテナで実行 (Run on Container)<br/>*(次世代 SPCS コンテナランタイム · **✔️ 公式デフォルト**)* | 右カード：ウェアハウスで実行 (Run on Warehouse)<br/>*(従来型 DWH 単体仮想マシン · ⚠️ レガシー指定)* |
| :--- | :--- | :--- |
| **公式の戦略的位置づけ** | **Snowflake が全社的に推進する次世代の標準ランタイム**：<br/>UI で事前選択されており、今後の機能拡張の主軸。 | **下位互換性のための移行用選択肢 (Legacy)**：<br/>作成入口に `レガシー` 表記が付与され、段階的に主流から外れる旧方式。 |
| **実際のランニングコスト（費用対効果）** | **圧倒的な低コスト（約 0.11 credits/時から）**：<br/>Snowpark Container Services (SPCS) の計算プールを利用し、最小構成（`CPU_X64_XS`）では **約 0.11 credits / node / 時**。仮想ウェアハウス（1.0 credit/時）と比較して **約 90% のコスト削減** が可能！軽量な Web ダッシュボードにとって極めて経済的。 | **高止まりする固定コスト（最低 1.0 credit/時）**：<br/>最小スペックの `X-Small` 仮想ウェアハウスであっても、1 時間稼働するごとに固定で **1.0 credit** を消費するため、長時間の開発や待機におけるコストがコンテナより格段に高くなります。 |
| **外部 Python パッケージエコシステム** | **フルオープン自由導入（全 PyPI エコシステム解放）**：<br/>UI 説明: *“さらに多くのパッケージリソースが含まれます”*。<br/>`pyproject.toml` や `requirements.txt` を通じて任意の pip パッケージを導入可能。C/Rust 拡張やコンパイルを要する機械学習・LLM ライブラリ（PyTorch、Transformers、LangChain、DuckDB など）もネイティブ動作。 | **厳格な Anaconda ホワイトリスト制**：<br/>UI 説明: *“Snowflake Anacondaのパッケージをサポートします”*。<br/>Snowflake 審査済みの Anaconda チャネル内のパッケージに限定（`environment.yml` で宣言）。チャネルに存在しない pip ライブラリはインポート不可でエラーとなります。 |
| **インスタンス共有モデル** | **単一サービス常駐共有モデル (Shared App Service)**：<br/>複数ユーザーが同一のコンテナサービスを共有。初回起動後のレンダリングが即時応答し、社内共有大画面に最適。 | **閲覧者ごとの独立セッションモデル (Per-viewer Session)**：<br/>ユーザーごとにウェアハウス内で個別の Python 実行環境が立ち上がるため、アクセス集中時にメモリ負荷が増大。 |
| **ハードウェアと拡張性** | CPU プールに加え、高性能 **GPU** ノードの割り当てが可能。倉内でのローカル LLM や画像生成を直接サポート。 | 標準的な CPU 仮想マシンのみに限定。 |

> 📌 **アーキテクチャ選定の結論**：
> 公式が「コンテナで実行 (Container Runtime)」をデフォルトに定めた理由は明白であり、**「圧倒的に安価（約 0.11 vs 1.0 credit/h）」「PyPI 全面開放による圧倒的なパッケージ自由度」「GPU 対応」** にあります。SPCS クォータが利用可能な環境では、公式推奨に従いコンテナランタイムを最優先に採用すべきです。コンテナプールが未割り当ての旧来の制限環境においてのみ、右側の Warehouse モードを下位互換の代替策として選択します。

---

## 🛠️ 2. 近代的開発の王道：ワークスペース全ライフサイクル実践（`Dev` $\to$ `Test` $\to$ `展開 / Deploy`）

現代の Snowflake エンジニアリングでは、検証前のコードを本番スキーマに直接書き込む行為は推奨されません。公式が推奨する標準的な開発フローは、**「個人ワークスペースのサンドボックスで安全にコーディング（Dev） $\to$ 即時プレビュー（Test） $\to$ 右上ボタンで一発『展開』（Deploy）」** です。

### Step 1: 正確な画面ナビゲーションとワークスペースへの進入

Snowsight コンソールへログインし、左側メニューの **「ワークスペース (Workspaces)」 $\to$ 「Streamlit」** を選択します（URL: `#/streamlit-apps`）：

![Snowsight ナビゲーション：ワークスペース -> Streamlit 入口](../images/10_01_navigation_workspaces_streamlit.png)

Streamlit アプリ管理の一覧画面（`#/streamlit-apps`）が表示され、作成・デプロイ済みの全 Streamlit 資産が集中管理されています：

![Streamlit アプリ管理一覧画面と作成エントリー](../images/10_02_streamlit_app_management_list.png)

画面右上の青色メインボタン **`+ Streamlit アプリ`** を直接クリックします：
システムは即座に現在のユーザー専用のプライベート領域（`USER$<USER_NAME>.PUBLIC.DEFAULT$`）内に近代的な開発サンドボックスを展開し、オンライン IDE を起動します：

![Snowsight Streamlit オンラインワークスペース全景（左側プロジェクトツリー・中央エディタ・右側リアルタイム描画）](../images/10_04_workspace_ide_scaffold_and_preview.png)

---

### Step 2: 近代プロジェクト構成 4 点セットの解読（Snowflake CLI v2 標準）

左側のファイルツリーには、近代ソフトウェア工学の標準に準拠した 4 つのコアファイルが表示されます：

| ファイル名 | 準拠規格 | 役割と詳細 |
| :--- | :--- | :--- |
| **`streamlit_app.py`** | Python 3.11 コアスクリプト | **メインエントリーポイント**：Streamlit の UI コンポーネント（`st.title`、`st.slider`、`st.metric` 等）とデータ取得ロジックを記述。ユーザー操作のたびにリアクティブに自頂下方へ再評価されます。 |
| **`snowflake.yml`** | YAML (Snowflake CLI v2) | **プロジェクト定義ファイル**：アプリ名（`title: "無題"`）、メインファイル指定、コンピュート定義、パッケージ対象ファイルリスト（`artifacts`）を定義。端末からの `snow streamlit deploy` 自動デプロイに完全対応。 |
| **`pyproject.toml`** | TOML (PEP 517/518/621) | **近代パッケージ・バージョン管理**：旧来の脆弱な `environment.yml` を刷新。Python バージョンとコア依存（`streamlit[snowflake]`）を明示し、超高速パッケージマネージャ `uv`（`[tool.uv]`）と統合。 |
| **`.streamlit/config.toml`** | TOML (Streamlit 公式設定) | **テーマとタイムアウト制御**：ダッシュボードの表示色設定、および最重要となる **`[snowflake.sleep]` アプリ単位スリープ時間設定**（例: `streamlitSleepTimeoutMinutes = 15`）を保持。 |

---

### Step 3: オンライン編集・ホットリロード検証と上部 4 大アクションボタン

Monaco エディタ画面上部には、開発の中枢となる 4 つのボタンが配置されています：

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ 自分のワークスペース > 無題 > streamlit_app.py                                     │
│ [ 実行 ]              [ ⚙️ 設定 ]         [ 📤 共有 ]        [ 🚀 展開 (Deploy) ] │
└──────────────────────────────────────────────────────────────────────────────────┘
```

1. **`[ 実行 ]` (Run)**：現在の Python コードを再評価し、右側のプレビュー画面を即時リロード。
2. **`[ ⚙️ 設定 ]` (Settings)**：アプリのタイトル、コンピュートリソース、コンテキストを変更。
3. **`[ 📤 共有 ]` (Share)**：チームメンバーへの共同編集・閲覧権限を設定。
4. **`[ 🚀 展開 ]` (Deploy · 現代デプロイの中核！)**：**開発完了後の正式リリースボタン**！

#### 公式デフォルトテンプレートのコアロジック解説 (`streamlit_app.py`)

ワークスペース初期生成時のテンプレートコードは、公式の最新標準に準拠しています：

```python
# 1. コアライブラリのインポート
import streamlit as st
import os

# 2. タイトルとバージョン表示
st.title(f"Example Streamlit App :balloon: {st.__version__}")
st.write(
    """Replace this example with your own code!
    **And if you're new to Streamlit,** check out our easy-to-follow guides at
    [docs.streamlit.io](https://docs.streamlit.io).
    """
)

# 3. 倉内標準セッション取得 (Snowflake Connection)
# st.connection 経由で現在のログインユーザーのセッションを取得（接続タイムアウト TTL 自動管理）
conn = st.connection("snowflake", ttl=os.getenv("SNOWFLAKE_CONNECTION_TTL"))
session = conn.session()

# 4. スライダー入力コンポーネント
hifives_val = st.slider(
    "Number of high-fives in Q3",
    min_value=0,
    max_value=90,
    value=60,
    help="Use this to enter the number of high-fives you gave in Q3",
)

# 5. 棒グラフの即時レンダリング
# スライダーを動かすとスクリプトが再実行され、グラフがダイナミックに連動
st.subheader("Number of high-fives")
st.bar_chart({
    "high-fives": [50, 20, hifives_val],
})
```

---

### Step 4: 核心のハイライト · ワンクリック本番リリース (`[ 🚀 展開 (Deploy) ]`)

ワークスペースで動作検証を完了したら、煩雑な DDL コマンドやファイル転送を手動実行する必要はありません：

1. エディタ右上の青色ボタン **`「展開 (Deploy)」`** をクリック；
2. 表示されるデプロイウィザード（下図）で配備先を指定：
   - **ターゲット名 (Target Name)**：デプロイ対象の識別名（例: `streamlit_app`）；
   - **アプリタイトル (App Title)**：正式なアプリ名称；
   - **アプリの場所 (App Location)**：物理配置先の Database と Schema（例: `DEV_DEMO_DB.API_INTEGRATION`）；
   - **コンピュートプール (Compute Pool)**：背後で稼働するコンテナ計算プール（デフォルト `SYSTEM_COMPUTE_POOL_CPU`）；
   - **クエリウェアハウス (Query Warehouse)**：データクエリを実行する仮想ウェアハウス（例: `COMPUTE_WH`）；
3. 保存して展開を実行すると、コードが自動パッケージングされ、指定のネームスペース配下に永続化された Streamlit オブジェクトが正式生成されます！

![Snowflake 近代ワークスペース展開 (Deploy) とデプロイ設定ダイアログ](../images/10_05_workspace_deploy_modal.png)

#### 実機メタデータの証跡検証（実環境クエリ検証結果）

バックエンドで `SHOW STREAMLITS;` を実行すると、ワークスペースから展開されたアプリのメタデータが明確に記録されていることが分かります：

```text
Name: ST658619B1D62298C0E9E309D122F8B666CDD245F4 
DB: USER$FANXIAO | Schema: PUBLIC | Owner: 無題 
Metadata: {
  "sourceWorkspaceUri": "workspace:/USER%2524.PUBLIC.DEFAULT%2524/無題",
  "sourceWorkspacePath": "/ws/USER%24/PUBLIC/DEFAULT%24/無題/streamlit_app.py",
  "sourceWorkspaceUserId": "FANXIAO",
  "createActionSource": "create-app"
}
```
これは、ワークスペースが単なる一時メモではなく、**正式なデプロイパイプラインを備えた近代的な開発資産**であることを完全に証明しています。

---

## 🧭 3. 分岐パスの解明：ドロップダウン 2 大メニューの役割と境界

右上の **`+ Streamlit アプリ`** ボタンの右側にある矢印をクリックすると、2 つの補足エントリーが展開されます：

![Streamlit 作成ボタンとドロップダウン選択肢](../images/10_03_create_dropdown_options.png)

### 1. エントリー A：`リポジトリから作成 (Create from Repository)` —— Git CI/CD 連携
- **技術的位置づけ**：成熟したデータ基盤チーム向け。ソースコードを外部 Git（GitHub / GitLab）で一元管理し、Web 画面での手作業による改変を排除します。
- **操作概要**：
  1. 「リポジトリから作成」を選択し、「メインファイルを選択」をクリック；
  2. Git Repository オブジェクトを含むデータベースとブランチ内のエントリーポイントを指定：
     
     ![Git リポジトリファイル選択ダイアログ](../images/10_07_repository_file_picker_database.png)
     
  3. 配置先スキーマと Python 環境（公式デフォルトの **「コンテナで実行」** 推奨）を選択して連携を完了します。

### 2. エントリー B：`ウェアハウスで作成 (レガシー)` —— 過去資産の下位互換モード
- **技術的位置づけ**：Snowflake 初期仕様の作成方式であり、公式に **`レガシー (Legacy)`** と指定されています。
- **特徴と制約**：
  - ワークスペースを経由せず、最初から本番スキーマ配下にオブジェクトを直接書き込む旧来型；
  - 仮想ウェアハウス（最低 1.0 credit/h）の単体 VM 実行に限定；
  - 旧式の Conda `environment.yml` を使用し、Anaconda 公式ホワイトリスト内のライブラリに制限される；
  - **適用場面**：数年前に作成された古い単一ファイルスクリプトの改修や、SPCS クォータが利用できない旧環境でのみ代替利用します。

![旧版ウェアハウス基準の Streamlit 作成ダイアログ（レガシー）](../images/10_08_legacy_warehouse_creation_modal.png)

---

## 💻 4. 本番水準実践：倉内データ表ダイナミック探査ダッシュボード (Schema Table Inspector)

実際のデータ分析や DWH 運用において、**「各データベースやスキーマ配下の全テーブル一覧をスキャンし、即座に前 50 行のサンプルデータとカラム型を調査できる」** ツールは極めて実用的です。

以下に、最新のベストプラクティスに基づき設計された完全な本番コードを示します。

### Step 1: テスト用テーブルとデータの準備 (`DEV_DEMO_DB.API_INTEGRATION`)

```sql
USE DATABASE DEV_DEMO_DB;
USE SCHEMA API_INTEGRATION;

-- 1. テスト指標テーブル作成
CREATE TABLE IF NOT EXISTS test_sales_metrics (
    date DATE,
    category STRING,
    revenue NUMBER(10,2),
    api_call_count INT
);

-- 2. 模擬データの投入
INSERT INTO test_sales_metrics VALUES
  ('2026-10-25', 'Electronics', 12500.50, 420),
  ('2026-10-26', 'Clothing', 8400.00, 310),
  ('2026-10-27', 'Groceries', 15200.75, 590),
  ('2026-10-28', 'Home & Kitchen', 6300.20, 180),
  ('2026-10-29', 'Electronics', 14200.00, 480);
```

投入後、Horizon Catalog のデータベースエクスプローラーから即座にデータプレビューを確認できます：

![Horizon Catalog の TEST_SALES_METRICS テーブルプレビュー](../images/10_09_database_test_metrics_table.png)

---

### Step 2: 完全な本番アプリコード (`streamlit_schema_inspector.py`)

```python
# ==============================================================================
# ファイル名: streamlit_schema_inspector.py
# 核心用途: 本番水準の倉内データ表ダイナミック探査ツール (10分キャッシュ防護と階層探索)
# ==============================================================================
import streamlit as st
import pandas as pd
from snowflake.snowpark.context import get_active_session

# 1. ワイド画面ページ初期化
st.set_page_config(
    page_title="Snowflake 倉内データ表ダイナミック探査ツール",
    page_icon="🔍",
    layout="wide"
)

st.title("🔍 Snowflake 倉内データ表ダイナミック探査ツール (Schema Table Inspector)")
st.caption("Streamlit in Snowflake ネイティブランタイム · パスワードレス安全認証 · 10分間メモリキャッシュ保護")

# 2. セッションコンテキストの取得
session = get_active_session()

# 3. 課金暴走防止の核心：cache_data によるメタデータ 10 分間強キャッシュ
@st.cache_data(ttl=600)
def get_databases():
    """アカウント内の全データベース一覧を取得"""
    try:
        df = session.sql("SHOW DATABASES").to_pandas()
        name_col = next((c for c in df.columns if str(c).lower() == 'name'), None)
        if name_col:
            dbs = [str(row[name_col]) for _, row in df.iterrows() if not str(row[name_col]).upper().startswith('SNOWFLAKE')]
        else:
            dbs = [str(row.iloc[1]) for _, row in df.iterrows() if not str(row.iloc[1]).upper().startswith('SNOWFLAKE')]
        return sorted(dbs)
    except Exception as e:
        st.error(f"データベース一覧の取得に失敗: {e}")
        return ["AIRBNB", "DEV_DEMO_DB"]

@st.cache_data(ttl=600)
def get_schemas(db_name):
    """指定データベース配下のスキーマ一覧を取得"""
    try:
        df = session.sql(f"SHOW SCHEMAS IN DATABASE \"{db_name}\"").to_pandas()
        name_col = next((c for c in df.columns if str(c).lower() == 'name'), None)
        if name_col:
            schemas = [str(row[name_col]) for _, row in df.iterrows() if str(row[name_col]).upper() != 'INFORMATION_SCHEMA']
        else:
            schemas = [str(row.iloc[1]) for _, row in df.iterrows() if str(row.iloc[1]).upper() != 'INFORMATION_SCHEMA']
        return sorted(schemas)
    except Exception as e:
        st.error(f"スキーマ一覧の取得に失敗: {e}")
        return ["DEV", "PUBLIC"]

def fetch_schema_tables(db_name, schema_name):
    """指定スキーマ配下の全テーブル一覧とメタデータを動的スキャン"""
    try:
        query = f"SHOW TABLES IN SCHEMA \"{db_name}\".\"{schema_name}\""
        df = session.sql(query).to_pandas()
        if df.empty:
            return pd.DataFrame()
        df.columns = [str(c).lower() for c in df.columns]
        if 'name' not in df.columns and len(df.columns) > 1:
            df['name'] = df.iloc[:, 1]
        cols_to_keep = ['name', 'rows', 'bytes', 'owner', 'created_on']
        available_cols = [c for c in cols_to_keep if c in df.columns]
        return df[available_cols] if available_cols else df
    except Exception as e:
        st.error(f"テーブルスキャンに失敗: {e}")
        return pd.DataFrame()

@st.cache_data(ttl=300)
def preview_table_data(db_name, schema_name, table_name, limit=50):
    """テーブル先頭 50 行のサンプルデータを安全に抽出（LIMIT 必須）"""
    try:
        query = f"SELECT * FROM \"{db_name}\".\"{schema_name}\".\"{table_name}\" LIMIT {limit}"
        return session.sql(query).to_pandas()
    except Exception as e:
        st.error(f"プレビューデータの抽出に失敗: {e}")
        return pd.DataFrame({"STATUS": [f"データプレビュー利用不可: {e}"]})

# 4. サイドバー多段連携フィルタ
st.sidebar.header("🧭 ネームスペースナビゲーション")
databases = get_databases()
selected_db = st.sidebar.selectbox("1. データベースを選択 (Database)：", databases, index=0 if 'AIRBNB' not in databases else databases.index('AIRBNB'))

schemas = get_schemas(selected_db)
selected_schema = st.sidebar.selectbox("2. スキーマを選択 (Schema)：", schemas, index=0 if 'RAW' not in schemas else schemas.index('RAW'))

st.sidebar.divider()

# テーブル一覧の動的取得
tables_df = fetch_schema_tables(selected_db, selected_schema)

if tables_df.empty:
    st.warning(f"{selected_db}.{selected_schema} 配下に利用可能なテーブルが存在しません。")
else:
    table_list = sorted(tables_df['name'].tolist())
    st.sidebar.subheader("📋 スキャンされたテーブル一覧")
    selected_table = st.sidebar.selectbox("3. 探査対象テーブルを選択：", table_list)

    # 選択テーブルのメタデータ抽出
    current_meta = tables_df[tables_df['name'] == selected_table].iloc[0]
    row_count = int(current_meta.get('rows') or current_meta.get('ROWS') or 0)
    size_bytes = int(current_meta.get('bytes') or current_meta.get('BYTES') or 0)
    size_kb = size_bytes / 1024.0
    owner = current_meta.get('owner') or current_meta.get('OWNER') or 'N/A'

    # メイン画面：KPI メトリックカード
    kpi_col1, kpi_col2, kpi_col3, kpi_col4 = st.columns(4)
    with kpi_col1:
        st.metric(label="現在探査中のテーブル", value=selected_table)
    with kpi_col2:
        st.metric(label="総レコード件数", value=f"{row_count:,} 行")
    with kpi_col3:
        st.metric(label="ストレージ占有容量", value=f"{size_kb:.2f} KB")
    with kpi_col4:
        st.metric(label="所有者ロール (Owner)", value=str(owner))

    st.divider()

    # 5. サンプルデータドリルダウン
    st.subheader(f"📊 データ表 `{selected_table}` リアルタイムサンプルデータ (先頭 50 行)")
    with st.spinner("プレビューを読み込み中..."):
        preview_df = preview_table_data(selected_db, selected_schema, selected_table, limit=50)

    st.dataframe(preview_df, use_container_width=True)

    # アクションバー：ダウンロードとキャッシュクリア
    btn_col1, btn_col2, _ = st.columns([2, 2, 6])
    with btn_col1:
        csv_data = preview_df.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 先頭 50 行を CSV ダウンロード",
            data=csv_data,
            file_name=f"{selected_table}_sample.csv",
            mime="text/csv",
            use_container_width=True
        )
    with btn_col2:
        if st.button("🔄 キャッシュをクリアして再スキャン", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

# 画面下部安全通知
st.info("🔒 **本番環境コスト防護**：主要メタデータクエリは `@st.cache_data(ttl=600)` により 10 分間メモリ保持され、画面操作時の無駄な DWH 呼び出しをゼロ化しています。ウェアハウスの `AUTO_SUSPEND = 60` 秒休眠と併せて不測の課金を徹底防止します。")
```

---

### Step 3: デプロイ済み資産の確認と組織内共有

ワークスペースから **「展開」** を実行して `DEV_DEMO_DB.API_INTEGRATION` へリリースすると、アプリ一覧に正式な永続化オブジェクトとして登録されます：

![Streamlit アプリ一覧画面で正式オブジェクトとして登録されている様子](../images/10_10_deployed_streamlit_app_list.png)

アクセス権を持つ組織メンバー全員がカタログ経由でアプリを起動可能となり、全ての SQL クエリは Snowflake の安全なガバナンス境界内で完結します。パスワードレスかつキャッシュ保護された直感的なデータ探査環境がここに完成します：

![全画面稼働中の倉内データ表ダイナミック探査ダッシュボード (Schema Table Inspector)](../images/10_11_schema_table_inspector_running.png)

---

## 🛡️ 5. 費用精算と課金暴走防止の安全装置（Cost & Anti-Burn Governance）

ダッシュボード運用にあたり、アーキテクトは **「ストレージ費用」** と **「コンピュート費用」** の 2 つを明確に区別して設計する必要があります。

### 1. ストレージ費用の真実：月額 0.000001 ドル未満（懸念無用）
- **課金体系**：コードファイルは標準クラウドオブジェクトストレージ単価（約 **$23.00 / TB / 月**）で課金；
- **ファイルサイズ**：Streamlit Python コードは通常 **10 KB ~ 30 KB** 程度；
- **精算結果**：
  $$\text{月間ストレージ費用} = \frac{30 \text{ KB}}{1024 \times 1024 \times 1024 \text{ KB}} \times \$23.00 \approx \$0.00000065 \text{ USD / 月}$$
  ダッシュボードを 100 本保管しても、年間コストは **1 セント未満** です。コードの保存容量による課金は実質ゼロとみなして問題ありません。

---

### 2. コンピュート課金の防護線と公式 15 分タイムアウト機構
実際の費用は**計算リソース（コンピュート）**で発生します：
- **コンテナランタイム (SPCS)**：最小構成 `CPU_X64_XS` は **約 0.11 credits/h**。非アクティブ時の自動サスペンドに対応；
- **ウェアハウスランタイム (Warehouse)**：最小構成 `X-Small` でも **1.0 credit/h**。`AUTO_SUSPEND = 60`（1 分で自動停止）が必須。

#### 公式標準防衛：デフォルト 15 分の WebSocket タイムアウト切断
ブラウザを開いたまま離席した際の空転を防ぐため、Snowflake はプラットフォーム標準で安全弁を備えています：

> 📖 **公式ドキュメント**：
> - [Manage sleep timeout for a Streamlit app](https://docs.snowflake.com/ja/developer-guide/streamlit/manage-sleep-timeout)
> - [WebSocket timeout in Streamlit in Snowflake](https://docs.snowflake.com/ja/developer-guide/streamlit/about-streamlit#websocket-timeout)

1. **デフォルト 15 分無操作切断**：
   15 分間ユーザー操作が検知されない場合、サーバ側から WebSocket 接続を切断し、アプリは **スリープ（Sleep）** 状態へ移行してコンピュート消費を停止します。
2. **アクティブ判定**：
   マウスカーソルを画面上で**移動・操作**するだけで探活エンジンが検知し、15 分タイマーがリセットされます。
3. **アプリ個別スリープ制御 (`.streamlit/config.toml`)**：
   プロジェクト設定ファイル内でスリープまでの猶予時間（5〜240分）を明示的に指定可能：
   ```toml
   [snowflake.sleep]
   streamlitSleepTimeoutMinutes = 15
   ```

---

### 3. コスト浪費を防ぐ 5 大安全基準
1. **公式標準のコンテナランタイムを最優先**（約 0.11 credits/h でウェアハウス比 90% 削減）；
2. **データ取得関数には必ず `@st.cache_data(ttl=600)` を付与**（メモリキャッシュで不要な重複クエリを遮断）；
3. **明細クエリには必ず `LIMIT 50` などの上限を設ける**（数千万行のスキャンを防止）；
4. **仮想ウェアハウスを利用する場合は `AUTO_SUSPEND = 60` を厳守**；
5. **`.streamlit/config.toml` に `streamlitSleepTimeoutMinutes = 15` を定義する**。

---

## 10.1 拡張実践：Stage 多形式ファイルビューア（ローカル開発とテスト）

> 前節の Schema Table Inspector は「**構造化テーブル**」の探索でした。本節では「**Stage 上の非構造化ファイル**（PDF、Excel、CSV、HTML など）を直接プレビューする」という、もう一つの頻出要件を扱います。しかも、同じコードが SiS でもローカル開発機でも動作することを前提にします。

### 10.1.0 本節の作業順序（何を先に、何を後に）

| 順序 | やること | 対応する小節 |
| :---: | :--- | :--- |
| 1 | 対応形式と上限を確認する | 10.1.1 |
| 2 | ディレクトリを作り、`streamlit_app.py` と `requirements-local.txt` を配置 | 10.1.2 / 10.1.4 |
| 3 | `sample_files/` にローカル検証用データを用意 | 10.1.4 |
| 4 | mise + uv で `.venv` を作成し、依存関係をインストール | 10.1.5 |
| 5 | Streamlit を起動し、「ローカルサンプル」で順番に確認 | 10.1.5 |
| 6 | テストマトリクスで 8 形式すべての合格を確認 | 10.1.6 |
| 7 | Stage を作成し、ファイルをアップロードして SiS へデプロイ | 10.2 |

> 1 → 7 の順で進めてください。10.1.4 のソースコードは長いため、最初はファイルごとコピーし、その後 10.1.3 の設計説明へ戻る読み方でも構いません。

### 10.1.1 業務要件と対応形式

| ファイル形式 | プレビュー実装 | 保護上限 |
| :--- | :--- | :--- |
| **PDF** | `st.pdf` による埋め込み → 不可時は base64 iframe → さらに `pypdf` でテキスト抽出 | 15 MB / 先頭 20 ページ |
| **Excel** | `openpyxl` / `xlrd` で解析。複数シートは自動でタブ化 | 各シート先頭 500 行 |
| **CSV** | `pandas` + 区切り文字の自動判定 + 6 種類のエンコーディングフォールバック | 先頭 500 行 |
| **HTML** | サンドボックス iframe で描画。ソース表示付き | 高さ 640px |
| **JSON / Markdown / テキスト** | `st.json` / `st.markdown` / `st.code` | 先頭 20,000 文字 |
| **画像** | `st.image`。SVG のみサンドボックス iframe | 15 MB |
| **その他バイナリ** | 解析せず、元ファイルのダウンロードのみ提供 | — |

設計上の制約：

1. ファイルは**ローカルディスクに保存せず**、`SnowflakeFile` で Stage から直接バイトストリームを読み込む；
2. ファイル一覧は `LIST @stage` を使用し、サブディレクトリの再帰・拡張子フィルタ・ファイル名キーワードに対応；
3. 一覧と解析結果は `@st.cache_data(ttl=300)` でキャッシュし、無駄なコンピュート起動を防ぐ；
4. 権限は Snowflake ユーザーを完全に継承し、アプリ内に認証情報を保存しない。

### 10.1.2 プロジェクト構成

```text
scripts/streamlit_stage_file_viewer/
├── streamlit_app.py                 # メインアプリ（ローカル / SiS デュアルモード）
├── requirements-local.txt           # ローカル uv 環境の依存関係
├── snowflake.yml                    # Snowflake CLI v2 プロジェクト定義（SiS 用）
├── pyproject.toml                   # コンテナランタイムの依存関係（SiS 用）
├── .streamlit/
│   └── config.toml                  # テーマ + SiS 15 分スリープ（SiS 用）
├── setup_stage_and_data.sql         # Database / Stage / 権限 / アップロード例
└── sample_files/                    # ローカル検証用サンプル（Stage を模擬）
    ├── sales_2026.csv
    ├── monthly_report.html
    ├── config.json
    ├── readme.md
    ├── logo.svg
    ├── summary.xlsx
    ├── sample.pdf
    └── finance/summary.csv
```

用途別の最小構成：

- **ローカルで動かすだけ**：`streamlit_app.py` + `requirements-local.txt` + `sample_files/` の 3 点；
- **SiS へデプロイ**：さらに `pyproject.toml`、`.streamlit/config.toml`、`snowflake.yml`；
- **Stage の準備**：`setup_stage_and_data.sql` を実行。

### 10.1.3 デュアル実行モード：なぜ `get_active_session()` を直接呼べないのか

`get_active_session()` は SiS ランタイムでのみ利用できます。ローカルで直接 import すると、`snowflake-snowpark-python` が無い場合に失敗します。そこでメインアプリは次の 3 段階で判定します：

```python
try:
    from snowflake.snowpark.context import get_active_session
except ImportError:          # ローカルに Snowpark が無い場合
    get_active_session = None

@st.cache_resource
def detect_sis_session():
    if get_active_session is None:
        return None
    try:
        return get_active_session()
    except Exception:
        return None

SIS_SESSION = detect_sis_session()
```

- **SiS モード**：`SIS_SESSION` が非 NULL。データソースは Stage 固定で、サイドバーに Stage 設定を表示；
- **ローカルモード**：`SIS_SESSION` が NULL。サイドバーに「ローカルサンプル / Snowflake Stage」のラジオボタンを表示。
  - 「ローカルサンプル」：`sample_files/` を読み込み、Snowflake の認証情報は不要；
  - 「Snowflake Stage」：`st.connection("snowflake")` で実 Stage を読み込み。`connections.toml` の設定が必要。

Stage ファイル読み込みの核心は次の 2 行だけです：

```python
from snowflake.snowpark.files import SnowflakeFile

with SnowflakeFile.open("@DB.SCHEMA.DOC_STAGE/finance/report.pdf", "rb") as f:
    data = f.read()
```

### 10.1.4 プロジェクトファイルの作成（まずファイル、次に実行）

> 以下のアプリ本体は中国語版と共通のため、**コメントと UI 文言は中国語**です。ロジックは言語非依存で、そのまま動作します。日本語 UI にしたい場合は、この節の末尾にある対応表を参考に文字列を置換してください。

#### ① ローカル依存関係：`requirements-local.txt`

```text
# ローカル開発・テスト用（SiS デプロイには使用しない）
# SiS コンテナランタイムは pyproject.toml で依存関係をインストールする
streamlit>=1.50
pandas>=2.2
openpyxl>=3.1
xlrd>=2.0.1
pypdf>=4.0
```

`requirements-local.txt`（UTF-8）として保存します。

#### ② メインプログラム：`streamlit_app.py`

ソースは 6 つのブロックに分かれています。まず以下の地図を確認してから読むと理解しやすくなります：

| ブロック | 主な関数 | 役割 |
| :--- | :--- | :--- |
| ランタイム判定 | `detect_sis_session` | SiS かローカルかを判定 |
| 基本ユーティリティ | `normalize_stage` / `to_stage_url` | Stage 名の検証、LIST パスの正規化 |
| ファイル一覧 | `list_stage_files` / `list_demo_files` | `LIST @stage` またはローカル走査 |
| ファイル読み込み | `read_stage_bytes` / `read_file_bytes` | `SnowflakeFile` によるバイトストリーム読み込み |
| 形式解析 | `load_csv` / `load_excel` / `load_pdf_text` | キャッシュ付きの形式解析 |
| 画面本体 | サイドバー → 一覧 → 選択 → プレビュー → ダウンロード | インタラクションと描画 |

完全なコードは以下です。`streamlit_app.py`（UTF-8、BOM なし）として保存してください：

```python
# ==============================================================================
# 文件名称: streamlit_app.py
# 核心用途: Streamlit in Snowflake —— Stage 多格式文件查看器
# 适用环境: SiS 容器运行时（Container Runtime） / 本地 Streamlit（示例文件模式）
# 支持格式: PDF / Excel / CSV / HTML / JSON / Markdown / 文本 / 图片 / 其他二进制
# 运行机理:
#   1. SiS 内通过 get_active_session() 复用当前用户的 Snowflake 会话
#   2. 本地未登录 Snowflake 时自动进入示例文件模式，直接读取 sample_files/
#   3. Stage 文件通过 SnowflakeFile 读取字节流，不落本地磁盘
#   4. 列表与解析结果均带缓存，避免交互时重复扫描与唤醒算力
# ==============================================================================
from __future__ import annotations

import base64
import io
import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

try:
    from snowflake.snowpark.context import get_active_session
except ImportError:  # 本地未安装 snowflake-snowpark-python 时走示例文件模式
    get_active_session = None

# ---------------------------- 全局参数（按需调整） ----------------------------
DEFAULT_STAGE = "@DOC_VIEWER_DB.DOCS.DOC_STAGE"  # 默认 Stage，可在侧边栏覆盖
BASE_DIR = Path(__file__).resolve().parent
SAMPLE_DIR = BASE_DIR / "sample_files"  # 本地示例文件目录

MAX_PREVIEW_ROWS = 500          # 表格类文件最多预览行数
MAX_TEXT_CHARS = 20_000         # 文本类文件最多展示字符数
MAX_PDF_PAGES = 20              # PDF 最多提取页数
MAX_INLINE_BYTES = 15 * 1024 * 1024  # 超过 15 MB 不做浏览器内嵌预览

STAGE_RE = re.compile(r"^@?[A-Za-z0-9_$.\-]+$")
PREFIX_RE = re.compile(r"^[A-Za-z0-9_$.\-/]*$")

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
EXCEL_EXTS = {".xlsx", ".xlsm", ".xls"}
TEXT_EXTS = {".txt", ".log", ".sql", ".xml", ".yaml", ".yml", ".ini", ".conf"}

MIME_TYPES = {
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls": "application/vnd.ms-excel",
    ".csv": "text/csv",
    ".html": "text/html",
    ".htm": "text/html",
    ".json": "application/json",
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
}

st.set_page_config(page_title="Stage 文件查看器", page_icon="📂", layout="wide")


# ---------------------------- 运行时探测 ----------------------------
@st.cache_resource(show_spinner=False)
def detect_sis_session():
    """在 SiS 中返回当前会话；本地运行时返回 None。"""
    if get_active_session is None:
        return None
    try:
        return get_active_session()
    except Exception:
        return None


SIS_SESSION = detect_sis_session()


def get_local_snowflake_session():
    """本地通过 connections.toml 连接 Snowflake，供真实 Stage 调试使用。"""
    connection = st.connection("snowflake", type="snowflake")
    return connection.session()


# ---------------------------- 基础工具 ----------------------------
def normalize_stage(stage: str) -> str:
    """校验并规范化 Stage 名称，避免 LIST 语句被注入。"""
    stage = stage.strip()
    if not stage:
        raise ValueError("Stage 名称不能为空")
    if not stage.startswith("@"):
        stage = "@" + stage
    if not STAGE_RE.match(stage):
        raise ValueError("Stage 名称包含非法字符")
    return stage.rstrip("/")


def stage_leaf(stage: str) -> str:
    """取 Stage 的叶子名称，例如 @DB.SCHEMA.DOC_STAGE -> DOC_STAGE。"""
    return normalize_stage(stage).lstrip("@").split(".")[-1].strip('"')


def to_stage_url(stage: str, listed_name: str) -> str:
    """把 LIST 返回的相对名称拼成 SnowflakeFile 可读取的 @stage/path 地址。

    LIST 的 name 列可能带叶子 Stage 名（DOC_STAGE/...），也可能带全限定名
    （DB.SCHEMA.DOC_STAGE/...），这里统一剥离后拼回界面上的完整 Stage，
    避免依赖当前会话的 DATABASE/SCHEMA 上下文。
    """
    stage = normalize_stage(stage)
    listed_name = str(listed_name)
    if listed_name.startswith("@"):
        return listed_name

    stage_path = stage.lstrip("@")
    lower_name = listed_name.lower()
    if lower_name.startswith(stage_path.lower() + "/"):
        relative = listed_name[len(stage_path) + 1:]
    elif lower_name.startswith(stage_leaf(stage).lower() + "/"):
        relative = listed_name.split("/", 1)[1]
    else:
        relative = listed_name.lstrip("/")
    return f"{stage}/{relative}"


def fmt_size(num: int) -> str:
    """把字节数格式化为易读单位。"""
    size = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def mime_for(name: str) -> str:
    return MIME_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")


def decode_text(data: bytes) -> str:
    """按常见编码依次尝试解码，覆盖日文/中文业务文件。"""
    for encoding in ("utf-8-sig", "utf-8", "cp932", "shift_jis", "euc_jp"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


# ---------------------------- 文件清单 ----------------------------
@st.cache_data(ttl=300, show_spinner=False, max_entries=16)
def list_stage_files(stage: str, prefix: str, _session) -> pd.DataFrame:
    """列出 Stage 下的文件；LIST 默认递归，prefix 可限定子目录。"""
    stage = normalize_stage(stage)
    prefix = prefix.strip().strip("/")
    if prefix and not PREFIX_RE.match(prefix):
        raise ValueError("子目录前缀包含非法字符")
    target = f"{stage}/{prefix}" if prefix else stage

    df = _session.sql(f"LIST {target}").to_pandas()
    df.columns = [str(c).lower() for c in df.columns]
    if "name" not in df.columns:
        return pd.DataFrame(columns=["name", "size", "last_modified"])

    if "type" in df.columns:
        df = df[df["type"].astype(str).str.upper() == "FILE"]
    df = df[~df["name"].astype(str).str.endswith("/")].copy()
    if "size" not in df.columns:
        df["size"] = 0
    if "last_modified" not in df.columns:
        df["last_modified"] = ""

    df["size"] = pd.to_numeric(df["size"], errors="coerce").fillna(0).astype("int64")
    return df[["name", "size", "last_modified"]].sort_values("name").reset_index(drop=True)


@st.cache_data(ttl=300, show_spinner=False, max_entries=16)
def list_demo_files() -> pd.DataFrame:
    """本地示例模式：扫描 sample_files/ 目录，模拟 Stage 文件清单。"""
    rows = []
    if SAMPLE_DIR.exists():
        for path in sorted(SAMPLE_DIR.rglob("*")):
            if not path.is_file():
                continue
            stat = path.stat()
            rows.append(
                {
                    "name": path.relative_to(SAMPLE_DIR).as_posix(),
                    "size": stat.st_size,
                    "last_modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
    return pd.DataFrame(rows, columns=["name", "size", "last_modified"])


# ---------------------------- 文件读取 ----------------------------
@st.cache_data(ttl=300, show_spinner=False, max_entries=32)
def read_stage_bytes(stage_url: str, _session) -> bytes:
    """直接从 Stage 读取文件字节流，不落本地磁盘。"""
    from snowflake.snowpark.files import SnowflakeFile

    try:
        with SnowflakeFile.open(stage_url, "rb") as file_obj:
            return file_obj.read()
    except Exception:
        # 兼容部分运行时：SnowflakeFile 不可用时回退到 Snowpark 文件流
        stream = _session.file.get_stream(stage_url)
        try:
            return stream.read()
        finally:
            stream.close()


def read_file_bytes(source: str, file_ref: str, session_obj) -> bytes:
    """source=demo 读本地样例；其余读 Stage。"""
    if source == "demo":
        return (SAMPLE_DIR / file_ref).read_bytes()
    return read_stage_bytes(file_ref, session_obj)


# ---------------------------- 各格式解析（带缓存） ----------------------------
@st.cache_data(ttl=300, show_spinner=False, max_entries=16)
def load_csv(source: str, file_ref: str, size: int, _session) -> pd.DataFrame:
    """size 仅用于让文件更新后缓存自动失效。"""
    data = read_file_bytes(source, file_ref, _session)
    errors: list[str] = []
    for encoding in ("utf-8-sig", "utf-8", "cp932", "shift_jis", "euc_jp", "latin-1"):
        try:
            return pd.read_csv(
                io.BytesIO(data),
                encoding=encoding,
                nrows=MAX_PREVIEW_ROWS,
                sep=None,          # 自动嗅探分隔符
                engine="python",
            )
        except Exception as exc:  # 编码错误、分隔符错误都在这里兜底
            errors.append(f"{encoding}: {exc}")
    raise ValueError("CSV 解析失败：" + errors[-1])


@st.cache_data(ttl=300, show_spinner=False, max_entries=8)
def load_excel(source: str, file_ref: str, size: int, _session) -> dict[str, pd.DataFrame]:
    data = read_file_bytes(source, file_ref, _session)
    return pd.read_excel(io.BytesIO(data), sheet_name=None, nrows=MAX_PREVIEW_ROWS)


@st.cache_data(ttl=300, show_spinner=False, max_entries=8)
def load_pdf_text(source: str, file_ref: str, size: int, _session) -> tuple[int, list[str]]:
    """返回总页数与已提取的前 N 页文本；扫描版 PDF 可能为空。"""
    from pypdf import PdfReader

    data = read_file_bytes(source, file_ref, _session)
    reader = PdfReader(io.BytesIO(data))
    pages = reader.pages[:MAX_PDF_PAGES]
    return len(reader.pages), [(page.extract_text() or "") for page in pages]


# ---------------------------- 预览渲染 ----------------------------
def render_pdf(source: str, file_ref: str, name: str, size: int, session_obj) -> None:
    data = read_file_bytes(source, file_ref, session_obj)

    rendered_inline = False
    if len(data) <= MAX_INLINE_BYTES and hasattr(st, "pdf"):
        try:
            st.pdf(data, height=760)
            rendered_inline = True
        except Exception:
            rendered_inline = False

    if not rendered_inline and len(data) <= MAX_INLINE_BYTES:
        encoded = base64.b64encode(data).decode("ascii")
        components.html(
            f'<iframe src="data:application/pdf;base64,{encoded}" width="100%" height="760" '
            'style="border:1px solid #DADDE3;border-radius:8px;"></iframe>',
            height=780,
        )
        rendered_inline = True

    if not rendered_inline:
        st.info("PDF 超过 15 MB 或当前运行时不支持内嵌预览，已跳过浏览器预览。")

    with st.spinner("正在提取 PDF 文本..."):
        try:
            page_count, pages = load_pdf_text(source, file_ref, size, session_obj)
        except Exception as exc:
            st.info(f"PDF 文本提取不可用（{exc}），上方预览与下方下载仍可正常使用。")
            return
    st.caption(f"共 {page_count} 页，已提取前 {len(pages)} 页文本")
    for index, text in enumerate(pages, start=1):
        with st.expander(f"第 {index} 页", expanded=(index == 1)):
            st.text(text[:MAX_TEXT_CHARS] or "（无可提取文本，可能是扫描版 PDF）")


def render_excel(source: str, file_ref: str, size: int, session_obj) -> None:
    with st.spinner("正在解析 Excel..."):
        sheets = load_excel(source, file_ref, size, session_obj)
    st.caption(f"共 {len(sheets)} 个工作表，每个工作表最多预览 {MAX_PREVIEW_ROWS} 行")
    for tab, (sheet_name, df) in zip(st.tabs(list(sheets.keys())), sheets.items()):
        with tab:
            st.caption(f"{len(df)} 行 × {len(df.columns)} 列")
            st.dataframe(df, width="stretch", hide_index=True)


def render_csv(source: str, file_ref: str, size: int, session_obj) -> None:
    with st.spinner("正在解析 CSV..."):
        df = load_csv(source, file_ref, size, session_obj)
    st.caption(f"预览前 {len(df)} 行 × {len(df.columns)} 列")
    st.dataframe(df, width="stretch", hide_index=True)


def render_html(source: str, file_ref: str, session_obj) -> None:
    text = decode_text(read_file_bytes(source, file_ref, session_obj))
    st.caption("HTML 在 Streamlit 沙盒 iframe 中渲染，请仅预览可信来源的文件。")
    components.html(text, height=640)
    with st.expander("查看 HTML 源码"):
        st.code(text[:MAX_TEXT_CHARS], language="html")


def render_text(source: str, file_ref: str, session_obj) -> None:
    text = decode_text(read_file_bytes(source, file_ref, session_obj))
    st.code(text[:MAX_TEXT_CHARS], language="text")


def render_download(source: str, file_ref: str, name: str, session_obj) -> None:
    try:
        data = read_file_bytes(source, file_ref, session_obj)
    except Exception as exc:
        st.warning(f"无法读取文件用于下载：{exc}")
        return
    st.download_button(
        "下载原始文件",
        data=data,
        file_name=Path(name).name,
        mime=mime_for(name),
    )


# ---------------------------- 页面主体 ----------------------------
st.title("📂 Stage 多格式文件查看器")
st.caption("直接从 Snowflake 内部 Stage 读取 PDF / Excel / CSV / HTML 并在线预览 · 文件不落地")

session_obj = None
if SIS_SESSION is not None:
    source = "stage"
    session_obj = SIS_SESSION
    with st.sidebar:
        st.success("运行环境：Streamlit in Snowflake")
        stage_input = st.text_input("Stage 名称", value=DEFAULT_STAGE, help="支持 @DB.SCHEMA.STAGE")
        prefix_input = st.text_input("子目录前缀", value="", placeholder="例如 finance/2026")
else:
    with st.sidebar:
        st.info("本地运行环境")
        source_label = st.radio(
            "数据源",
            ["本地示例文件", "Snowflake Stage"],
            index=0,
            help="先看示例文件确认渲染效果；接真实数据时切换为 Snowflake Stage。",
        )
        source = "demo" if source_label == "本地示例文件" else "stage"
        if source == "demo":
            stage_input = ""
            prefix_input = ""
            st.caption(f"示例目录：`{SAMPLE_DIR}`")
        else:
            stage_input = st.text_input("Stage 名称", value=DEFAULT_STAGE, help="支持 @DB.SCHEMA.STAGE")
            prefix_input = st.text_input("子目录前缀", value="", placeholder="例如 finance/2026")

with st.sidebar:
    ext_filter = st.multiselect(
        "扩展名过滤",
        ["pdf", "xlsx", "xls", "csv", "html", "htm", "json", "md", "txt", "png", "jpg", "jpeg", "gif", "svg"],
        default=[],
    )
    keyword = st.text_input("文件名关键字", value="")
    if st.button("刷新列表", width="stretch"):
        st.cache_data.clear()
        st.rerun()

if source == "stage" and not SIS_SESSION:
    try:
        session_obj = get_local_snowflake_session()
    except Exception as exc:
        st.error(
            "本地连接 Snowflake 失败。请先安装 `snowflake-snowpark-python`，"
            f"并在 `~/.snowflake/connections.toml` 配置默认连接。错误信息：{exc}"
        )
        st.stop()

try:
    files = list_demo_files() if source == "demo" else list_stage_files(stage_input, prefix_input, session_obj)
except Exception as exc:
    st.error(f"读取文件列表失败：{exc}")
    st.stop()

if files.empty:
    if source == "demo":
        st.warning("示例目录为空，请确认 `sample_files/` 下是否已放置测试文件。")
    else:
        st.warning("该 Stage 下没有找到文件，请确认 Stage 名称、子目录前缀与 READ 权限。")
    st.stop()

files["ext"] = files["name"].map(lambda item: Path(str(item)).suffix.lower().lstrip("."))
view = files.copy()
if ext_filter:
    view = view[view["ext"].isin(ext_filter)]
if keyword.strip():
    view = view[view["name"].str.contains(keyword.strip(), case=False, na=False)]

metric_col1, metric_col2 = st.columns(2)
metric_col1.metric("文件数量", f"{len(view)}")
metric_col2.metric("合计大小", fmt_size(int(view["size"].sum())))

with st.expander("文件清单", expanded=True):
    listing = view[["name", "size", "last_modified"]].copy()
    listing["size"] = listing["size"].map(fmt_size)
    st.dataframe(
        listing.rename(columns={"name": "文件名", "size": "大小", "last_modified": "最后修改"}),
        width="stretch",
        hide_index=True,
    )

if view.empty:
    st.info("当前过滤条件下没有匹配文件，请调整扩展名或关键字。")
    st.stop()

size_map = dict(zip(view["name"], view["size"]))
selected_name = st.selectbox(
    "选择要预览的文件",
    view["name"].tolist(),
    format_func=lambda item: f"{Path(str(item)).name}  ({fmt_size(int(size_map[item]))})",
)

selected_row = view[view["name"] == selected_name].iloc[0]
selected_size = int(selected_row["size"])
if source == "demo":
    file_ref = selected_name
    location_text = str(SAMPLE_DIR / selected_name)
else:
    file_ref = to_stage_url(stage_input, selected_name)
    location_text = file_ref

st.subheader(Path(str(selected_name)).name)
st.caption(f"`{location_text}` · {fmt_size(selected_size)} · 最后修改 {selected_row['last_modified']}")

extension = Path(str(selected_name)).suffix.lower()
try:
    if extension == ".svg":
        # st.image 对 SVG 字节流支持不稳定，这里放进沙盒 iframe 渲染
        svg = decode_text(read_file_bytes(source, file_ref, session_obj))
        components.html(
            f'<div style="display:flex;justify-content:center;padding:8px">{svg}</div>',
            height=180,
        )
    elif extension in IMAGE_EXTS:
        st.image(read_file_bytes(source, file_ref, session_obj), caption=Path(str(selected_name)).name)
    elif extension == ".pdf":
        render_pdf(source, file_ref, selected_name, selected_size, session_obj)
    elif extension in EXCEL_EXTS:
        render_excel(source, file_ref, selected_size, session_obj)
    elif extension == ".csv":
        render_csv(source, file_ref, selected_size, session_obj)
    elif extension in {".html", ".htm"}:
        render_html(source, file_ref, session_obj)
    elif extension == ".json":
        raw = decode_text(read_file_bytes(source, file_ref, session_obj))
        try:
            st.json(json.loads(raw))
        except json.JSONDecodeError:
            st.code(raw[:MAX_TEXT_CHARS], language="json")
    elif extension in {".md", ".markdown"}:
        st.markdown(decode_text(read_file_bytes(source, file_ref, session_obj))[:MAX_TEXT_CHARS])
    elif extension in TEXT_EXTS:
        render_text(source, file_ref, session_obj)
    else:
        st.info(f"`{extension or '无扩展名'}` 暂不支持在线预览，可下载后使用本地工具打开。")
except Exception as exc:
    st.error(f"预览失败：{exc}")

st.divider()
render_download(source, file_ref, selected_name, session_obj)

st.caption(
    "成本提示：列表与解析结果均使用 `@st.cache_data(ttl=300)` 缓存，"
    "表格最多预览 500 行，PDF 最多提取 20 页；SiS 中人员权限完全继承当前 Snowflake 用户。"
)
```

**日本語 UI にしたい場合の主な置換対象：**

| 中国語 | 日本語 |
| :--- | :--- |
| `Stage 文件查看器` | `Stage ファイルビューア` |
| `文件数量` | `ファイル数` |
| `合计大小` | `合計サイズ` |
| `文件清单` | `ファイル一覧` |
| `选择要预览的文件` | `プレビューするファイルを選択` |
| `下载原始文件` | `元ファイルをダウンロード` |
| `本地示例文件` | `ローカルサンプル` |
| `Stage 名称` | `Stage 名` |
| `子目录前缀` | `サブディレクトリ接頭辞` |
| `刷新列表` | `一覧を更新` |

#### ③ ローカルサンプル：`sample_files/`

リポジトリには 8 個のサンプルファイルを同梱しています。ゼロから作る場合は、最低限 `sample_files/` を作成し、CSV と HTML を 1 つずつ配置してください：

```powershell
New-Item -ItemType Directory -Force sample_files | Out-Null

@"
取引日,顧客ID,商品,数量,単価
2026-11-01,C0001,国内株式,100,1520.50
2026-11-02,C0002,投資信託,20000,1.0234
"@ | Set-Content -Encoding utf8 sample_files\demo.csv

@"
<!DOCTYPE html>
<html><body>
  <h1>Stage Viewer Demo</h1>
  <p>HTML プレビュー成功。</p>
</body></html>
"@ | Set-Content -Encoding utf8 sample_files\demo.html
```

- Excel / PDF はバイナリのため、テキストでは作成できません。リポジトリの `summary.xlsx`、`sample.pdf` をコピーするか、業務ファイルに差し替えてください；
- `sample_files/` が空の場合、ローカルモードは「サンプルディレクトリが空です」と表示し、例外は発生しません。

これで「ファイル一覧 → CSV テーブル → HTML iframe」の最小閉ループが完成します。Excel、PDF、JSON などは後から追加すれば十分です。

#### ④ その他の設定ファイル

`pyproject.toml`、`.streamlit/config.toml`、`snowflake.yml` は SiS デプロイ専用で、ローカルサンプルモードでは不要です。完全な内容は **10.2.4** を参照してください。

### 10.1.5 ローカル実行（mise + uv + venv）

ローカル開発では **mise 管理の Python** と **uv で作成するプロジェクト内 `.venv`** に統一し、グローバル Python へパッケージを入れません：

```powershell
cd scripts/streamlit_stage_file_viewer

# 1. mise の Python でプロジェクト内仮想環境を作成
uv venv .venv --python (mise which python)

# 2. ローカルプレビュー用の依存関係をインストール
#    （snowflake-snowpark-python は入れない）
uv pip install --python .venv\Scripts\python.exe -r requirements-local.txt

# 3. アプリ起動
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

仮想環境を有効化してから実行する場合：

```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run streamlit_app.py
```

ブラウザで `http://localhost:8501` を開き、サイドバーの「ローカルサンプル」を選択して、サンプルファイルを順番に確認します。

> **実行時に出る 2 つの想定内メッセージ：**
> 1. `pyproject.toml` は SiS コンテナランタイム用（`requires-python ~=3.11.0`）です。ローカルの mise が 3.12 の場合、`uv venv` がバージョン制約の不一致を警告しますが、サンプルコードは 3.11/3.12 共通構文のみを使用しているためローカルで問題なく動作します。SiS と完全に揃えたい場合は `mise install python@3.11` の後に `uv venv .venv --python 3.11` を実行してください。
> 2. ローカル起動時に `"snowflake.sleep" is not a valid config option` と表示されます。この設定は SiS 専用のため、ローカルでは無視して問題ありません。

ローカルから実 Stage に接続する場合は、同じ `.venv` に Snowpark を追加します：

```powershell
uv pip install --python .venv\Scripts\python.exe snowflake-snowpark-python
```

```toml
# ~/.snowflake/connections.toml
[default]
account = "<ORG>-<ACCOUNT>"
user = "<USER>"
authenticator = "externalbrowser"   # または password / key_pair
warehouse = "COMPUTE_WH"
database = "DOC_VIEWER_DB"
schema = "DOCS"
```

その後、サイドバーのデータソースを「Snowflake Stage」に切り替え、`@DOC_VIEWER_DB.DOCS.DOC_STAGE` を入力します。

### 10.1.6 ローカル検証結果（合格）

検証環境：mise Python 3.12.15 + uv で作成した `.venv` / Streamlit 1.68.0 / pandas 3.1.2 / pypdf 7.2.0。依存関係はすべてプロジェクト内 `.venv` にインストールされ、グローバル Python 環境とは分離されています。

Streamlit 公式の `AppTest` でサンプルファイルを順に切り替えた結果：

| サンプルファイル | 解析経路 | 結果 |
| :--- | :--- | :---: |
| `config.json` | `st.json` | ✅ PASS |
| `summary.csv` | CSV 解析 | ✅ PASS |
| `logo.svg` | サンドボックス iframe | ✅ PASS |
| `monthly_report.html` | サンドボックス iframe | ✅ PASS |
| `readme.md` | Markdown 描画 | ✅ PASS |
| `sales_2026.csv` | CSV エンコーディング / 区切り文字 | ✅ PASS |
| `sample.pdf` | PDF 埋め込み + テキスト抽出 | ✅ PASS |
| `summary.xlsx` | 2 シート Excel | ✅ PASS |

初期描画と各ファイルへの切り替えはいずれも `exceptions=[]、errors=[]`。ローカルの `streamlit run` 起動後、HTTP は `200` を返しました。

検証中に実際に修正した問題は次の 2 点です（コードには反映済み）：

1. **SVG を `st.image` に直接渡せない**：`cannot identify image file` が発生するため、SVG テキストをサンドボックス iframe で描画する方式に変更；
2. **`use_container_width` は非推奨化が進行**：`width="stretch"` に統一し、将来の Streamlit バージョンアップに備えた。

---

## 10.2 Streamlit in Snowflake へのデプロイ

### 10.2.0 デプロイ順序（何を先に、何を後に）

| 順序 | やること | 対応する小節 |
| :---: | :--- | :--- |
| 1 | Database / Schema / Stage を作成し、権限を付与 | 10.2.2 |
| 2 | SnowSQL / CLI で PDF、Excel、CSV、HTML をアップロード | 10.2.3 |
| 3 | `streamlit_app.py` などのプロジェクトファイルを配置 | 10.2.4 |
| 4 | ワークスペースまたは Snowflake CLI でデプロイ | 10.2.5 |
| 5 | リリース前チェックリストで確認 | 10.2.7 |

> 10.1 のローカル検証を飛ばして本番投入しないでください。ローカルで動作確認してからデプロイする方が、トラブルシュートのコストを大幅に下げられます。

### 10.2.1 前提条件

| 項目 | 要件 |
| :--- | :--- |
| Python ランタイム | **コンテナで実行（Container Runtime）**。Legacy Warehouse は不可 |
| コンピュートプール | `SYSTEM_COMPUTE_POOL_CPU` または自前の CPU コンピュートプール |
| クエリウェアハウス | `LIST` などを実行する仮想ウェアハウス（例：`COMPUTE_WH`） |
| ロール権限 | 対象 Database / Schema の `USAGE`、Stage の `READ` |
| 依存関係 | コンテナランタイムが `pyproject.toml` に従い `openpyxl`、`xlrd`、`pypdf` をインストール |

> 旧 Warehouse ランタイムでは Anaconda ホワイトリストのパッケージしか使えず、`pypdf` などが欠落する可能性があります。その場合でも PDF の埋め込みプレビューは利用できますが、テキスト抽出はフォールバックします。

### 10.2.2 Database、Schema、Stage の初期化

Snowsight のワークシートで実行します：

```sql
-- ==============================================================================
-- Stage ファイルビューア：Database、Stage、権限の初期化
-- Snowsight ワークシートで実行。アップロード（PUT）は SnowSQL / Snowflake CLI で実行
-- ==============================================================================

-- 1. Database と Schema
CREATE DATABASE IF NOT EXISTS DOC_VIEWER_DB;
CREATE SCHEMA IF NOT EXISTS DOC_VIEWER_DB.DOCS;

-- 2. 内部 Stage（ディレクトリテーブルを有効化し、メタデータ検索に備える）
CREATE STAGE IF NOT EXISTS DOC_VIEWER_DB.DOCS.DOC_STAGE
  DIRECTORY = (ENABLE = TRUE)
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')
  COMMENT = 'Streamlit Stage ファイルビューアのソースファイル格納先';

-- 3. ファイルアップロード（以下は SnowSQL / Snowflake CLI 専用。ワークシート不可）
--    重要：バイナリファイルは AUTO_COMPRESS=FALSE 必須（gzip バイト列になるため）
-- PUT file://C:\data\*.pdf   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\*.xlsx  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\*.csv   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\*.html  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\finance\* @DOC_VIEWER_DB.DOCS.DOC_STAGE/finance AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

-- 4. ディレクトリテーブル有効時、アップロード後にリフレッシュ
ALTER STAGE DOC_VIEWER_DB.DOCS.DOC_STAGE REFRESH;

-- 5. 実行ロールへの権限付与（<APP_ROLE> を実ロールに置換）
-- GRANT USAGE ON DATABASE DOC_VIEWER_DB TO ROLE <APP_ROLE>;
-- GRANT USAGE ON SCHEMA DOC_VIEWER_DB.DOCS TO ROLE <APP_ROLE>;
-- GRANT READ ON STAGE DOC_VIEWER_DB.DOCS.DOC_STAGE TO ROLE <APP_ROLE>;

-- 6. Stage にファイルが入ったか確認
LIST @DOC_VIEWER_DB.DOCS.DOC_STAGE;
```

### 10.2.3 ファイルのアップロード

`PUT` は **SnowSQL / Snowflake CLI** でのみ実行できます。Snowsight のワークシートでは使えません。バイナリファイルは必ず `AUTO_COMPRESS=FALSE` を付けます：

```sql
PUT file://C:\data\*.pdf   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
PUT file://C:\data\*.xlsx  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
PUT file://C:\data\*.csv   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
PUT file://C:\data\*.html  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
PUT file://C:\data\finance\* @DOC_VIEWER_DB.DOCS.DOC_STAGE/finance AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
```

アップロード後に `ALTER STAGE ... REFRESH;` を実行し、`LIST @DOC_VIEWER_DB.DOCS.DOC_STAGE;` でファイルを確認します。

### 10.2.4 設定ファイル 3 点セット

**`snowflake.yml`**

```yaml
definition_version: 2
entities:
  streamlit_app:
    type: streamlit
    main_file: streamlit_app.py
    title: "Stage ファイルビューア"
    query_warehouse: "COMPUTE_WH"
    compute_pool: "SYSTEM_COMPUTE_POOL_CPU"
    artifacts:
      - pyproject.toml
      - streamlit_app.py
      - .streamlit/config.toml
```

**`pyproject.toml`**

```toml
[project]
name = "streamlit-stage-file-viewer"
requires-python = "~=3.11.0"
version = "0.1.0"
description = "Streamlit in Snowflake app to browse and preview PDF/Excel/CSV/HTML files stored in a stage"
dependencies = [
    "streamlit[snowflake]",
    "pandas",
    "openpyxl>=3.1",
    "xlrd>=2.0.1",
    "pypdf>=4.0",
]
```

**`.streamlit/config.toml`**

```toml
[theme]
base = "light"
primaryColor = "#0FDC78"

[snowflake.sleep]
streamlitSleepTimeoutMinutes = 15
```

### 10.2.5 デプロイ方法

**方法 A：Snowsight ワークスペース（初心者向け）**

1. Workspaces → Streamlit → 新規アプリを作成し、Python 環境で **「コンテナで実行」** を選択；
2. `streamlit_app.py`、`pyproject.toml`、`.streamlit/config.toml` をワークスペースに配置；
3. 「実行」で検証し、右上の「展開 (Deploy)」をクリック。対象 Database / Schema と `COMPUTE_WH` を選択；
4. Streamlit 一覧からデプロイ済みアプリを開き、Stage 名を実環境の値に変更。

**方法 B：Snowflake CLI（Git 管理向け）**

```powershell
cd scripts/streamlit_stage_file_viewer
snow streamlit deploy
```

### 10.2.6 権限・コスト・制約

- **権限**：アプリ内の `LIST` とファイル読み込みはすべて**ログイン中のユーザー**として実行され、権限昇格はありません。対象ロールに `READ ON STAGE` を付与するだけで十分です。
- **コスト**：一覧と解析結果は 5 分間キャッシュ。テーブル 500 行、PDF 20 ページ、埋め込み 15 MB の 3 重上限を設けています。`streamlitSleepTimeoutMinutes = 15` とウェアハウスの `AUTO_SUSPEND = 60` を併用し、アイドル時の課金を抑えます。
- **大容量ファイル**：15 MB を超える PDF はブラウザ埋め込みをスキップしますが、テキスト抽出とダウンロードは可能です。超大容量ファイルは `GET_PRESIGNED_URL` または SnowSQL の `GET` を利用してください。
- **セキュリティ**：Stage 上の HTML はスクリプトを含む可能性があります。アプリはサンドボックス iframe で描画しますが、信頼できる提供元のファイルだけを Stage に置いてください。
- **エンコーディング**：CSV は `UTF-8 / CP932 / Shift_JIS / EUC-JP` に対応。他のエンコーディングが必要な場合は、`decode_text` と `load_csv` の候補リストに追加してください。

### 10.2.7 リリース前チェックリスト

- [ ] `LIST @stage` でファイルが見え、アプリの一覧と一致する；
- [ ] PDF が埋め込み表示され、テキスト抽出も空でない（スキャン PDF を除く）；
- [ ] Excel の複数シートを切り替えられ、行数が 500 を超えない；
- [ ] CSV の日本語が文字化けせず、区切り文字も正しく認識される；
- [ ] HTML が描画され、ソースも展開できる；
- [ ] ダウンロードボタンで元ファイルを取得できる；
- [ ] 権限のないロールに切り替えた場合、白画面ではなく明確な権限エラーが出る；
- [ ] 15 分アイドル後にアプリがスリープし、ウェアハウスも自動停止する。

> 本節を完了すると、第 10 章は「構造化テーブル探索（第 4 節）+ 非構造化ファイルプレビュー（10.1 / 10.2）」という可視化能力の閉ループを形成します。

---

## 🧭 本章のまとめと次章への接続

本章の抜本的再構成を通じて、Streamlit in Snowflake の近代的な全体像が完全に整理されました：
1. **認識の刷新**：**コンテナランタイム（SPCS・公式標準・約 0.11 credits/h）** と **ウェアハウスランタイム（Legacy・1.0 credit/h）** の圧倒的なコスト・機能格差を把握；
2. **正統派フローの確立**：**モダンワークスペース（`snowflake.yml` ＋ `pyproject.toml`）** で安全に開発し、右上の **`「展開 (Deploy)」`** ボタンで本番 DWH へ一括配備するリリースサイクルを体得；
3. **防護策の完備**：`@st.cache_data`、15 分 WebSocket タイムアウト、`streamlitSleepTimeoutMinutes` による多重防衛壁を構築。
4. **非構造化ファイルの可視化**：Stage 上の PDF / Excel / CSV / HTML をプレビューするアプリを、ローカルと SiS の両方で動作する形で実装。

次章では、本プロジェクト全体の総仕上げとなるコストガバナンスの最終章へ進みます：
👉 **[第 11 章：Snowflake コスト計算とリソースモニターガバナンス実践（Resource Monitor とクレジット消費の精密管理）](./11_snowflake_cost_management.md)**！
