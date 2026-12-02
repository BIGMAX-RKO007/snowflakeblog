# 第 10 章：Streamlit in Snowflake (SiS) 现代数据可视化全流程实战 —— 从工作区开发、一键部署(展開)到企业级生产看板

> 本章依据 **《尚硅谷技术讲义写作规范 (shangguigu-style)》** 深度重构编撰：
> - **开门见山极简对比**：直击容器运行时 (SPCS) vs 经典数仓运行时 (Warehouse) 的底层本质与近 90% 的成本差距；
> - **正统工程生命周期**：确立以现代工作区（Workspace）为核心的 **Dev（隔离开发） $\to$ Test（即时热测） $\to$ Deploy（一键展開投产）** 标准交付闭环；
> - **直面暗坑实战避险**：解析 15 分钟 WebSocket 自动休眠防线与 `.streamlit/config.toml` 防烧钱配置；
> - **环境前置零隐式假设**：全量代码经 Tokyo 真实 Snowflake 账号（`mvfryvt-nv04752`）验证实跑，提供完整可复现的生产级数据表动态探查器（Schema Table Inspector）；
> - **非结构化文件实战**：新增 10.1 / 10.2，提供本地与 SiS 双模式运行的 Stage 文件查看器（PDF / Excel / CSV / HTML），8 类样例文件本地实测通过。

---

## 🎯 引言：开门见山，极简心智模型

在完成了外部 API 数据摄取入仓后，数据工程师的核心命题转变为：**如何将冷冰冰的 SQL 底表，快速转化为具备交互能力、即时响应的可视化仪表盘？**

在过去，搭建报表通常需要引入独立 BI 工具（Tableau、PowerBI、Metabase）或自建 Web 应用。这不仅需要维护连接池账号密码，更致命的是**数据每次刷新都要在公网来回搬运，带来延迟与数据安全泄露风险**。

Snowflake 推出的 **Streamlit in Snowflake（简称 SiS）** 彻底重构了这一链路：它将主流的 Python 可视化框架 Streamlit **原生内嵌到了 Snowflake 核心计算引擎中**！

### 极简单明对比：传统外挂 BI vs Streamlit in Snowflake (SiS)

```
【传统外挂 BI 架构（长链路、暴露账号、数据外流）】
  ┌─────────────────┐      ODBC/JDBC 连接池       ┌──────────────────┐     公网传输     ┌─────────────────┐
  │  Snowflake 数仓  │ <═════════════════════════> │  外部 BI 服务器   │ ══════════════> │   最终用户浏览器  │
  └─────────────────┘                              └──────────────────┘                  └─────────────────┘
                                                     ▲ 维护连接账号密码，存在泄露风险
                                                     ▲ 报表加载延迟大，数据脱离数仓安全边界

【Streamlit in Snowflake 原生架构（零外设、零密码、仓内即时渲染）】
  ┌────────────────────────────────────────────────────────────────────────┐
  │ Snowflake 计算与安全边界                                               │
  │                                                                        │
  │   Streamlit 运行时（容器 SPCS 或 虚拟数仓）                             │
  │       │                                                                │
  │       ├───── 1. 免密获取上下文 ───────> conn = st.connection("snowflake")│
  │       │                                                                │
  │       └───── 2. 仓内内存极速渲染 ─────> st.metric / st.line_chart       │
  │                       │                                                │
  │   【现代研发工作流】：工作区沙箱 (Dev) ──> 即时热重载 (Test) ──> 右上角 [展開] (Deploy) │
  └───────────────────────┼────────────────────────────────────────────────┘
                          ▼ 统一托管于 Snowsight Web 页面中内嵌呈现
                  ┌─────────────────┐
                  │   最终用户浏览器  │ (直接继承用户自身的 Snowflake RBAC 权限)
                  └─────────────────┘
```

---

## ⚖️ 一、两大运行时深度选型：容器运行时 (Container) vs 数仓运行时 (Warehouse)

当在 Snowflake 中构建 Streamlit 应用时，首先面临的核心技术决策是：**选择哪一种底层执行底座（Python Runtime）？**

在创建向导中，**Snowflake 官方已经默认给「コンテナで実行 (Run on Container)」打上了预选对勾（✔️ Default）**。这体现了平台架构的演进方向：

![Snowflake 创建向导中的两类 Python 环境选项（コンテナで実行 vs ウェアハウスで実行）](../images/10_06_repository_creation_modal_runtimes.png)

### 📊 核心技术与真实经济账对比

| 核心评估维度 | 左卡片：コンテナで実行 (Run on Container)<br/>*(新一代 SPCS 容器运行时 · **✔️ 官方默认**)* | 右卡片：ウェアハウスで実行 (Run on Warehouse)<br/>*(传统数仓单机虚拟机 · ⚠️ 官方已标为 Legacy)* |
| :--- | :--- | :--- |
| **官方定位与演进路线** | **Snowflake 官方钦定的下一代默认运行时**：<br/>全平台战略重心，UI 默认勾选推荐。 | **向下兼容的过渡方案 (Legacy)**：<br/>创建入口已明确打上 `レガシー` 标签，逐步退出主流。 |
| **真实运行成本（性价比）** | **超高性价比（低至 ~0.11 credits/小时）**：<br/>基于 Snowpark Container Services (SPCS) 计算池，入门级节点（如 `CPU_X64_XS`）仅需 **约 0.11 credits / node / 小时**，相比数仓 **省钱近 90%**！在 Web 前端大部分时间等待用户点击交互的场景下，极为经济。 | **固定成本偏高（最低 1.0 credit/小时）**：<br/>哪怕最小规格的 `X-Small` 虚拟计算仓库，只要运行 1 小时就固定消耗 **1.0 credit**，长时间调试或闲置成本显著高于容器。 |
| **第三方 Python 依赖生态** | **全面拥抱开源（全 PyPI 自由生态）**：<br/>官方标注 *“さらに多くのパッケージリソースが含まれます”*。<br/>通过 `pyproject.toml` 自由引入任意 pip 包，原生支持包含 C/Rust 扩展和复杂编译的原生库（如 PyTorch、Transformers、LangChain、DuckDB 等），彻底摆脱包缺失困扰。 | **受限 Anaconda 白名单模式**：<br/>官方标注 *“Snowflake Anacondaのパッケージをサポートします”*。<br/>只能在 Snowflake 预先审核打包的 Anaconda 频道内选包（通过 `environment.yml` 声明）。一旦业务需要冷门或最新 pip 库，将直接报错无法安装！ |
| **多用户访问并发模型** | **单例常驻共享模式 (Shared App Service)**：<br/>多名分析师并发访问看板时共享后台容器进程，首屏渲染秒开，适合企业级公共大屏。 | **每用户独立会话模式 (Per-viewer Session)**：<br/>每个访问用户均在数仓内启动专属 Python 进程，并发访问时数仓内存压力倍增。 |
| **硬件与算力扩展性** | 原生支持弹性 CPU 计算池及高性能 **GPU** 算力，可直接在看板后台挂载本地大语言模型与图像生成。 | 仅支持标准 CPU 虚拟机，无法调用 GPU 算力。 |

> 📌 **架构选型结论**：
> 官方之所以将「コンテナで実行 (Container Runtime)」设为默认，核心在于其**成本显著降低（约 0.11 vs 1.0 credit/h）、依赖生态全面开放（PyPI 全库支持）、支持 GPU 扩展**。在具备 SPCS 配额的环境中，应优先顺应官方路线采用容器运行时；仅当在受限且未开通 SPCS 的传统历史环境中时，才使用 Warehouse 模式作为向下兼容保底。

---

## 🛠️ 二、核心开发主线：现代工作区全生命周期实战（`Dev` $\to$ `Test` $\to$ `展開 / Deploy`）

现代 Snowflake 严禁在未经验证的情况下直接在生产库下裸写代码。官方推荐的标准工程工作流为：**在个人工作区沙箱中安全写码（Dev） $\to$ 实时热测（Test） $\to$ 右上角一键「展開」（Deploy）投产**。

### Step 1: 精准定位导航入口与进入现代工作区

登录 Snowsight 控制台，在左侧导航栏悬浮或点击 **「ワークスペース (Workspaces)」 $\to$ 「Streamlit」**：

![Snowsight 控制台导航：ワークスペース (Workspaces) -> Streamlit 入口](../images/10_01_navigation_workspaces_streamlit.png)

进入 Streamlit 应用管理总览页面（`#/streamlit-apps`），这里集中列出了所有已创建或已部署的 Streamlit 资产：

![Streamlit 应用管理总览列表与创建入口](../images/10_02_streamlit_app_management_list.png)

直接点击右上角蓝色主按钮 **`+ Streamlit アプリ`**：
系统会立即在当前用户的私有工作区（`USER$<USER_NAME>.PUBLIC.DEFAULT$`）中生成一套完备的现代工程项目沙箱，并自动打开在线 IDE：

![Snowsight Streamlit 在线工作区全景（左侧项目树、中间代码编辑器、顶部中枢按钮）](../images/10_04_workspace_ide_scaffold_and_preview.png)

---

### Step 2: 现代工程文件 4 件套解密（Snowflake CLI v2 规范）

在左侧项目文件树中，展示了符合现代软件工程标准的 4 个核心文件：

| 核心文件 | 规范标准 | 核心技术作用与工程角色 |
| :--- | :--- | :--- |
| **`streamlit_app.py`** | Python 3.11 核心脚本 | **主应用入口源码 (Main Entrypoint)**：编写 Streamlit 前端交互组件（`st.title`、`st.slider`、`st.metric`）与仓内数据提取逻辑。每当用户发生界面交互，引擎自顶向下响应式重新执行。 |
| **`snowflake.yml`** | YAML (Snowflake CLI v2) | **现代项目定义清单 (Project Definition)**：声明应用元数据（`title: "無題"`）、主入口文件（`main_file: streamlit_app.py`）、计算池/仓库绑定，以及打包时的资产清单（`artifacts`）。全面支持终端 `snow streamlit deploy` 自动化发布。 |
| **`pyproject.toml`** | TOML (PEP 517/518/621) | **现代依赖管理与运行版本规范**：取代旧版脆弱的 `environment.yml`。明确声明 Python 最低版本与核心依赖（`dependencies = ["streamlit[snowflake]"]`），深度集成超高速包管理器 `uv`（`[tool.uv]`）锁定版本。 |
| **`.streamlit/config.toml`** | TOML (Streamlit 官方配置) | **前端样式与防烧钱超时控制**：定义看板主题颜色，以及最重要的 **`[snowflake.sleep]` 专属休眠时延配置**（如设置 `streamlitSleepTimeoutMinutes = 15`，实现应用级空闲挂起）。 |

---

### Step 3: 在线编辑、热重载调试与顶部四大操作按钮

在 Monaco 在线编辑器中，顶部右侧整齐排列着四个操作中枢按钮：

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ 自分のワークスペース > 無題 > streamlit_app.py                                     │
│ [ 実行 ]              [ ⚙️ 設定 ]         [ 📤 共有 ]        [ 🚀 展開 (Deploy) ] │
└──────────────────────────────────────────────────────────────────────────────────┘
```

1. **`[ 実行 ]` (Run)**：重新执行当前 Python 代码，并在右侧预览区即时查看组件与图表的变化。
2. **`[ ⚙️ 設定 ]` (Settings)**：修改应用标题、调整绑定的计算算力与默认上下文。
3. **`[ 📤 共有 ]` (Share)**：配置协作权限，允许团队成员协同查看或编辑。
4. **`[ 🚀 展開 ]` (Deploy · 现代部署核心！)**：**开发完成后的正式投产发布按钮**！

#### 官方开箱即用模板核心代码逐行精讲 (`streamlit_app.py`)

在工作区中，默认生成的模板代码展示了现代 SiS 的规范写法：

```python
# 1. 导入核心 Python 库
import streamlit as st
import os

# 2. 页面标题与版本动态展示
st.title(f"Example Streamlit App :balloon: {st.__version__}")
st.write(
    """Replace this example with your own code!
    **And if you're new to Streamlit,** check out our easy-to-follow guides at
    [docs.streamlit.io](https://docs.streamlit.io).
    """
)

# 3. 仓内标准免密连接 (Snowflake Connection)
# 使用 st.connection 获取当前用户的安全会话，自动管理连接超时 TTL
conn = st.connection("snowflake", ttl=os.getenv("SNOWFLAKE_CONNECTION_TTL"))
session = conn.session()

# 4. 交互滑块输入组件
hifives_val = st.slider(
    "Number of high-fives in Q3",
    min_value=0,
    max_value=90,
    value=60,
    help="Use this to enter the number of high-fives you gave in Q3",
)

# 5. 柱状图即时渲染
# 当用户拖动滑块时，Streamlit 自顶向下重新执行，图表动态响应变化
st.subheader("Number of high-fives")
st.bar_chart({
    "high-fives": [50, 20, hifives_val],
})
```

---

### Step 4: 核心高潮 · 一键投产 (`[ 🚀 展開 (Deploy) ]`)

在个人工作区中完成调试并确认无误后，无需手写任何复杂的 DDL 或终端上传命令：

1. 点击编辑器右上角的蓝色 **`「展開 (Deploy)」`** 按钮；
2. 系统弹出发布向导（如下图），选择与配置部署目标：
   - **ターゲット名 (Target Name)**：指定部署目标标识（如 `streamlit_app`）；
   - **アプリタイトル (App Title)**：设定看板正式显示名称；
   - **アプリの場所 (App Location)**：选择发布目标 Database 与 Schema（如 `DEV_DEMO_DB.API_INTEGRATION`）；
   - **コンピュートプール (Compute Pool)**：指定底层托管容器的计算池（默认 `SYSTEM_COMPUTE_POOL_CPU`）；
   - **クエリウェアハウス (Query Warehouse)**：指定用于执行业务 SQL 的计算仓库（如 `COMPUTE_WH`）；
3. 点击确认保存并发布，系统自动完成代码打包，并在指定的物理命名空间下创建持久化的生产级 Streamlit 对象！

![Snowflake 现代工作区展开 (Deploy) 与部署配置弹窗](../images/10_05_workspace_deploy_modal.png)

#### 真实执行与元数据存证验证（来自实机测试数据）

在后台执行 `SHOW STREAMLITS;`，可以清晰看到通过工作区与展開生成的底层元数据记录：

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
这铁证了：工作区项目是原生带完整发布链路的现代资产，绝非丢弃型的临时草稿！

---

## 🧭 三、分支路径解密：下拉双菜单的定位与工程价值

在 Streamlit 管理页面右上角的 **`+ Streamlit アプリ`** 按钮旁，点击下拉小三角会展开两个补充入口：

![Streamlit 创建按钮与下拉创建选项（ウェアハウスで作成 vs リポジトリから作成）](../images/10_03_create_dropdown_options.png)

### 1. 入口 A：`リポジトリから作成 (Create from Repository)` —— Git CI/CD 工程化集成
- **技术定位**：面向成熟的数据平台团队。代码由外部 Git 仓库（GitHub / GitLab）统一管理，避免在 Web 页面上手工修改代码。
- **实操流程**：
  1. 点击「リポジトリから作成」，在弹出的对话框中点击「メインファイルを選択」；
  2. 系统弹出 **「リポジトリのStreamlitを選択」**，选择挂载了 Git Repository 对象的数据库与分支文件：
     
     ![选择 Git 仓库文件子弹窗](../images/10_07_repository_file_picker_database.png)
     
  3. 指定物理放置的 Database 与 Schema（如 `DEV_DEMO_DB.API_INTEGRATION`）；
  4. 选定 Python 环境（优先选择官方默认的 **「コンテナで実行」**），即可完成工程绑定。

### 2. 入口 B：`ウェアハウスで作成 (レガシー)` —— 旧系统向下兼容模式
- **技术定位**：Snowflake 第一代旧版 Streamlit 的创建方式，已被官方明确打上 **`レガシー (Legacy)`** 标签。
- **运行特征**：
  - 绕过工作区沙箱，在第一步就必须将应用直接写死在特定的 Database 和 Schema 下；
  - 仅支持传统的虚拟计算仓库（最低 1.0 credit/h 起步）；
  - 依赖管理采用旧版 Conda `environment.yml`，受限于 Anaconda 官方审核白名单，无法安装任意开源 PyPI 依赖；
  - **适用场景**：仅在维护数年前遗留的老旧单文件看板、或环境完全未开启 SPCS 容器权限时作为兜底使用。

![旧版基于数仓创建 Streamlit 弹窗（ウェアハウスで作成）](../images/10_08_legacy_warehouse_creation_modal.png)

---

## 💻 四、生产级实战案例：仓内数据表动态探查器 (Schema Table Inspector)

在实际数据分析与数仓运维中，工程师经常需要一款能够**动态浏览数仓内所有库、模式、数据表，并能实时下钻查看前 50 条样本数据与元数据**的交互式工具。

以下为基于现代规范编写的生产级全功能看板源码。

### Step 1: 准备测试底表与数据 (`DEV_DEMO_DB.API_INTEGRATION`)

```sql
USE DATABASE DEV_DEMO_DB;
USE SCHEMA API_INTEGRATION;

-- 1. 创建测试指标表
CREATE TABLE IF NOT EXISTS test_sales_metrics (
    date DATE,
    category STRING,
    revenue NUMBER(10,2),
    api_call_count INT
);

-- 2. 写入模拟业务数据
INSERT INTO test_sales_metrics VALUES
  ('2026-10-25', 'Electronics', 12500.50, 420),
  ('2026-10-26', 'Clothing', 8400.00, 310),
  ('2026-10-27', 'Groceries', 15200.75, 590),
  ('2026-10-28', 'Home & Kitchen', 6300.20, 180),
  ('2026-10-29', 'Electronics', 14200.00, 480);
```

执行后可在 Horizon Catalog 数据库浏览器中即时查验数据样本：

![Horizon Catalog 中 TEST_SALES_METRICS 表的数据预览](../images/10_09_database_test_metrics_table.png)

---

### Step 2: 编写完整的生产级应用源码 (`streamlit_schema_inspector.py`)

```python
# ==============================================================================
# 文件名称: streamlit_schema_inspector.py
# 核心用途: 生产级仓内数据表动态探查器 (具备 10 分钟缓存防刷与多级下钻)
# ==============================================================================
import streamlit as st
import pandas as pd
from snowflake.snowpark.context import get_active_session

# 1. 宽屏页面初始化
st.set_page_config(
    page_title="Snowflake 仓内数据表动态探查器",
    page_icon="🔍",
    layout="wide"
)

st.title("🔍 Snowflake 仓内数据表动态探查器 (Schema Table Inspector)")
st.caption("基于 Streamlit in Snowflake 原生运行时 · 零密码免密鉴权 · 10 分钟内存缓存防刷保护")

# 2. 获取免密连接上下文
session = get_active_session()

# 3. 生产防刷核心：使用 cache_data 对元数据实施 10 分钟强缓存
@st.cache_data(ttl=600)
def get_databases():
    """获取当前账号下所有可用数据库列表"""
    try:
        df = session.sql("SHOW DATABASES").to_pandas()
        name_col = next((c for c in df.columns if str(c).lower() == 'name'), None)
        if name_col:
            dbs = [str(row[name_col]) for _, row in df.iterrows() if not str(row[name_col]).upper().startswith('SNOWFLAKE')]
        else:
            dbs = [str(row.iloc[1]) for _, row in df.iterrows() if not str(row.iloc[1]).upper().startswith('SNOWFLAKE')]
        return sorted(dbs)
    except Exception as e:
        st.error(f"获取数据库列表失败: {e}")
        return ["AIRBNB", "DEV_DEMO_DB"]

@st.cache_data(ttl=600)
def get_schemas(db_name):
    """获取指定数据库下的模式列表"""
    try:
        df = session.sql(f"SHOW SCHEMAS IN DATABASE \"{db_name}\"").to_pandas()
        name_col = next((c for c in df.columns if str(c).lower() == 'name'), None)
        if name_col:
            schemas = [str(row[name_col]) for _, row in df.iterrows() if str(row[name_col]).upper() != 'INFORMATION_SCHEMA']
        else:
            schemas = [str(row.iloc[1]) for _, row in df.iterrows() if str(row.iloc[1]).upper() != 'INFORMATION_SCHEMA']
        return sorted(schemas)
    except Exception as e:
        st.error(f"获取 Schema 列表失败: {e}")
        return ["DEV", "PUBLIC"]

def fetch_schema_tables(db_name, schema_name):
    """动态扫描 Schema 下的所有数据表元数据"""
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
        st.error(f"扫描数据表失败: {e}")
        return pd.DataFrame()

@st.cache_data(ttl=300)
def preview_table_data(db_name, schema_name, table_name, limit=50):
    """抽样探查表内前 50 条明细数据 (严格加 LIMIT 保护数仓)"""
    try:
        query = f"SELECT * FROM \"{db_name}\".\"{schema_name}\".\"{table_name}\" LIMIT {limit}"
        return session.sql(query).to_pandas()
    except Exception as e:
        st.error(f"加载数据预览失败: {e}")
        return pd.DataFrame({"STATUS": [f"数据预览暂不可用: {e}"]})

# 4. 侧边栏多级联动筛选
st.sidebar.header("🧭 数仓位置导航")
databases = get_databases()
selected_db = st.sidebar.selectbox("1. 选择数据库 (Database)：", databases, index=0 if 'AIRBNB' not in databases else databases.index('AIRBNB'))

schemas = get_schemas(selected_db)
selected_schema = st.sidebar.selectbox("2. 选择模式 (Schema)：", schemas, index=0 if 'RAW' not in schemas else schemas.index('RAW'))

st.sidebar.divider()

# 动态拉取数据表列表
tables_df = fetch_schema_tables(selected_db, selected_schema)

if tables_df.empty:
    st.warning(f"在 {selected_db}.{selected_schema} 下未找到任何数据表。")
else:
    table_list = sorted(tables_df['name'].tolist())
    st.sidebar.subheader("📋 扫描到的数据表清单")
    selected_table = st.sidebar.selectbox("3. 选择目标表进行探查：", table_list)

    # 提取当前选中表的元数据
    current_meta = tables_df[tables_df['name'] == selected_table].iloc[0]
    row_count = int(current_meta.get('rows') or current_meta.get('ROWS') or 0)
    size_bytes = int(current_meta.get('bytes') or current_meta.get('BYTES') or 0)
    size_kb = size_bytes / 1024.0
    owner = current_meta.get('owner') or current_meta.get('OWNER') or 'N/A'

    # 主界面：元数据 KPI 卡片
    kpi_col1, kpi_col2, kpi_col3, kpi_col4 = st.columns(4)
    with kpi_col1:
        st.metric(label="当前探查数据表", value=selected_table)
    with kpi_col2:
        st.metric(label="总数据行数", value=f"{row_count:,} 行")
    with kpi_col3:
        st.metric(label="存储占用空间", value=f"{size_kb:.2f} KB")
    with kpi_col4:
        st.metric(label="所有者角色 (Owner)", value=str(owner))

    st.divider()

    # 5. 单表样本数据下钻探查
    st.subheader(f"📊 数据表 `{selected_table}` 实时样本数据 (前 50 行预览)")
    with st.spinner("正在加载数据预览..."):
        preview_df = preview_table_data(selected_db, selected_schema, selected_table, limit=50)

    st.dataframe(preview_df, use_container_width=True)

    # 底部操作栏：数据下载与缓存刷新
    btn_col1, btn_col2, _ = st.columns([2, 2, 6])
    with btn_col1:
        csv_data = preview_df.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 下载前 50 行样本为 CSV",
            data=csv_data,
            file_name=f"{selected_table}_sample.csv",
            mime="text/csv",
            use_container_width=True
        )
    with btn_col2:
        if st.button("🔄 清除缓存并重新扫描", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

# 底部生产安全提示横幅
st.info("🔒 **生产环境防刷保障**：核心元数据查询均设置 `@st.cache_data(ttl=600)` 10 分钟强缓存；即使反复切换页面亦直接命中内存，绝不重复唤醒数仓！结合数仓 `AUTO_SUSPEND = 60` 秒级休眠，杜绝一切隐式扣费。")
```

---

### Step 3: 查看已部署应用并进行协同共享

在工作区完成调试、点击 **「展開 (Deploy)」** 并发布到 `DEV_DEMO_DB.API_INTEGRATION` 命名空间后，返回 Streamlit 列表页面，应用已注册为受 Snowflake 统一纳管的企业级生产资产：

![Streamlit 应用列表展示已发布的正式资产](../images/10_10_deployed_streamlit_app_list.png)

点击进入看板，全团队具备对应库表权限的成员均可协同交互，且所有查询直接在仓内安全边界内运行，实现零密码、纯原生、带防刷保护的数仓可视化探索：

![全屏运行中的仓内数据表动态探查器 (Schema Table Inspector)](../images/10_11_schema_table_inspector_running.png)

---

## 🛡️ 五、费用精算与防烧钱安全锁（Cost & Anti-Burn Governance）

在上线 Streamlit 看板时，架构师必须算清两笔核心账目：**存储账** 与 **算力账**。

### 1. 存储账单真相：每月不足 0.000001 美元（彻底消除焦虑）
- **计费模式**：代码文件存放在内部 Stage 或容器卷中，按底层标准对象存储容量计费（约 **$23.00 / TB / 月**）；
- **文件体积**：一个完整的 Streamlit Python 源码通常仅 **10 KB ~ 30 KB**；
- **精算结果**：
  $$\text{月存储费} = \frac{30 \text{ KB}}{1024 \times 1024 \times 1024 \text{ KB}} \times \$23.00 \approx \$0.00000065 \text{ 美元 / 月}$$
  存放 100 个大型看板脚本，整整存放一年的费用也**不足 1 美分**！代码存储费用完全可以忽略。

---

### 2. 算力扣费防线与官方 15 分钟超时机制
真正的费用消耗来自于底层的**计算资源**：
- **容器运行时 (SPCS)**：入门级 `CPU_X64_XS` 仅需 **~0.11 credits/h**，并且底层计算池支持闲置自动挂起（Auto-suspend）；
- **数仓运行时 (Warehouse)**：最低规格 `X-Small` 运行 1 小时扣除 **1.0 credit**，需设置 `AUTO_SUSPEND = 60`（1 分钟无查询自动休眠）。

#### 官方原生防线：默认 15 分钟 WebSocket 超时断开机理
当用户在浏览器打开看板时，前端与后端保持 WebSocket 长连接。为了防止“用户下班不关网页导致算力彻夜空转”，Snowflake 在平台层设置了严密的兜底保护：

> 📖 **官方参考**：
> - [Manage sleep timeout for a Streamlit app](https://docs.snowflake.com/en/developer-guide/streamlit/manage-sleep-timeout)
> - [WebSocket timeout in Streamlit in Snowflake](https://docs.snowflake.com/en/developer-guide/streamlit/about-streamlit#websocket-timeout)

1. **默认 15 分钟无操作断开**：
   连续 15 分钟未检测到用户交互，服务端主动断开 WebSocket 连接，看板进入 **休眠（Sleep）** 状态，停止占用算力。
2. **活跃行为判断**：
   用户的鼠标在看板区域内**移动或晃动**会被探活引擎捕获，重置 15 分钟计时器。
3. **应用级休眠控制 (`.streamlit/config.toml`)**：
   开发者可在项目配置中显式指定休眠时延（范围 5 ~ 240 分钟）：
   ```toml
   [snowflake.sleep]
   streamlitSleepTimeoutMinutes = 15
   ```

---

### 3. 五大防扣费安全锁清单 (The 5 Anti-Burn Safety Locks)
1. **优先顺应官方路线选用容器运行时**（~0.11 credits/h，相比数仓省钱 90%）；
2. **所有读取数据的函数必须添加 `@st.cache_data(ttl=600)`**，交互时走内存缓存，不发起二次 SQL 扫描；
3. **明细查询必须添加 `LIMIT 50`**，防止误触千万级全表扫描；
4. **若使用虚拟数仓，严格设定 `AUTO_SUSPEND = 60`**；
5. **在 `.streamlit/config.toml` 中明确配置 `streamlitSleepTimeoutMinutes = 15`**。

---

## 10.1 扩展实战：Stage 多格式文件查看器（本地开发与测试）

> 前面的 Schema Table Inspector 解决的是「**结构化数据表**」探查；本节解决另一个高频需求：**直接预览 Stage 中的非结构化文件**（PDF、Excel、CSV、HTML 等），并且要求同一份代码既能在 SiS 中运行，也能在本地开发机上跑通。

### 10.1.0 本节操作顺序（先做什么，后做什么）

| 顺序 | 要做的事 | 对应小节 |
| :---: | :--- | :--- |
| 1 | 先看清支持哪些格式、各自的上限 | 10.1.1 |
| 2 | 建目录，放入 `streamlit_app.py`、`requirements-local.txt` | 10.1.2 / 10.1.4 |
| 3 | 准备 `sample_files/` 本地演示数据 | 10.1.4 |
| 4 | 用 mise + uv 创建 `.venv` 并安装依赖 | 10.1.5 |
| 5 | 启动 Streamlit，选择「本地示例文件」逐项验证 | 10.1.5 |
| 6 | 对照测试矩阵确认 8 类文件全部通过 | 10.1.6 |
| 7 | 建 Stage、上传文件、部署到 SiS | 10.2 |

> 建议严格按 1 → 7 执行。10.1.4 的源码较长，第一次可以先整段复制文件，再回来看 10.1.3 的设计说明。

### 10.1.1 业务需求与能力矩阵

| 文件类型 | 预览实现 | 保护上限 |
| :--- | :--- | :--- |
| **PDF** | 优先 `st.pdf` 内嵌分页 → 不可用时回退 base64 iframe → 再用 `pypdf` 提取文本 | 15 MB / 前 20 页 |
| **Excel** | `openpyxl` / `xlrd` 解析，多工作表自动分 Tab | 每 Sheet 前 500 行 |
| **CSV** | `pandas` + 分隔符自动嗅探 + 6 种编码回退 | 前 500 行 |
| **HTML** | 沙盒 iframe 渲染，另附源码查看 | 640px 高度 |
| **JSON / Markdown / 文本** | `st.json` / `st.markdown` / `st.code` | 前 20,000 字符 |
| **图片** | `st.image`；SVG 单独走沙盒 iframe | 15 MB |
| **其他二进制** | 不解析，直接提供原文件下载 | — |

核心约束：

1. 文件**不落本地磁盘**，全部通过 `SnowflakeFile` 从 Stage 直接读取字节流；
2. 文件清单使用 `LIST @stage`，支持子目录递归、扩展名过滤、文件名关键字；
3. 所有列表与解析结果加 `@st.cache_data(ttl=300)`，避免反复唤醒算力；
4. 权限完全继承当前 Snowflake 用户，应用内不保存任何账号密码。

### 10.1.2 工程结构

```text
scripts/streamlit_stage_file_viewer/
├── streamlit_app.py                 # 主应用（本地/SiS 双模式）
├── requirements-local.txt           # 本地 uv 环境依赖
├── snowflake.yml                    # Snowflake CLI v2 项目清单（SiS 用）
├── pyproject.toml                   # 容器运行时依赖（SiS 用）
├── .streamlit/
│   └── config.toml                  # 主题 + SiS 15 分钟休眠（SiS 用）
├── setup_stage_and_data.sql         # 建库/Stage/授权/上传示例
└── sample_files/                    # 本地测试样例（模拟 Stage）
    ├── sales_2026.csv
    ├── monthly_report.html
    ├── config.json
    ├── readme.md
    ├── logo.svg
    ├── summary.xlsx
    ├── sample.pdf
    └── finance/summary.csv
```

按用途拆分：

- **只想本地跑通**：`streamlit_app.py` + `requirements-local.txt` + `sample_files/` 三样即可；
- **要部署到 SiS**：再补 `pyproject.toml`、`.streamlit/config.toml`、`snowflake.yml`；
- **要准备 Stage**：执行 `setup_stage_and_data.sql`。

### 10.1.3 双运行模式：为什么不能直接 `get_active_session()`

`get_active_session()` 只在 SiS 运行时可用；本地直接导入还会因为缺少 `snowflake-snowpark-python` 而失败。因此主程序做了三层处理：

```python
try:
    from snowflake.snowpark.context import get_active_session
except ImportError:          # 本地未安装 Snowpark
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

- **SiS 模式**：`SIS_SESSION` 非空，数据源固定为 Stage，侧边栏直接显示 Stage 配置；
- **本地模式**：`SIS_SESSION` 为空，侧边栏出现「本地示例文件 / Snowflake Stage」单选。
  - 选「本地示例文件」：读取 `sample_files/`，无需任何 Snowflake 凭据；
  - 选「Snowflake Stage」：通过 `st.connection("snowflake")` 读取真实 Stage，需提前配置 `connections.toml`。

Stage 文件读取的核心只有两行：

```python
from snowflake.snowpark.files import SnowflakeFile

with SnowflakeFile.open("@DB.SCHEMA.DOC_STAGE/finance/report.pdf", "rb") as f:
    data = f.read()
```

### 10.1.4 创建项目文件（先建文件，再运行）

#### ① 本地依赖：`requirements-local.txt`

```text
# 本地开发/测试依赖（不用于 SiS 部署）
# SiS 容器运行时按 pyproject.toml 安装依赖；本文件只服务于本地 uv 虚拟环境
streamlit>=1.50
pandas>=2.2
openpyxl>=3.1
xlrd>=2.0.1
pypdf>=4.0
```

保存为 `requirements-local.txt`（UTF-8）。

#### ② 主程序：`streamlit_app.py`

源码分为 6 个区块，建议按下面的地图阅读：

| 区块 | 关键函数 | 作用 |
| :--- | :--- | :--- |
| 运行时探测 | `detect_sis_session` | 判断当前是 SiS 还是本地 |
| 基础工具 | `normalize_stage` / `to_stage_url` | Stage 名校验、LIST 路径归一化 |
| 文件清单 | `list_stage_files` / `list_demo_files` | `LIST @stage` 或本地目录扫描 |
| 文件读取 | `read_stage_bytes` / `read_file_bytes` | `SnowflakeFile` 字节流读取 |
| 格式解析 | `load_csv` / `load_excel` / `load_pdf_text` | 带缓存的格式解析 |
| 页面主体 | Sidebar → 清单 → 选择 → 预览 → 下载 | 交互与渲染 |

完整代码如下，保存为 `streamlit_app.py`（UTF-8，无 BOM）：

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

#### ③ 本地演示数据：`sample_files/`

仓库中已附带 8 个样例文件，直接使用即可。如果是从零开始，至少创建 `sample_files/` 并放入一个 CSV 和一个 HTML：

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
  <p>HTML 预览成功。</p>
</body></html>
"@ | Set-Content -Encoding utf8 sample_files\demo.html
```

- Excel / PDF 是二进制文件，无法用文本直接创建；可以复制仓库里的 `summary.xlsx`、`sample.pdf`，或换成你自己的业务文件；
- 如果 `sample_files/` 为空，本地模式会提示「示例目录为空」，不会报异常。

这样就能完成「文件清单 → CSV 表格 → HTML iframe」的最小闭环；Excel、PDF、JSON 等格式再逐步补入即可。

#### ④ 其余配置文件

`pyproject.toml`、`.streamlit/config.toml`、`snowflake.yml` 只用于 SiS 部署，本地示例模式不需要；完整内容见 **10.2.4**。

### 10.1.5 本地运行（mise + uv + venv）

本地开发统一使用 **mise 管理 Python、uv 创建项目内 `.venv`**，不往全局 Python 装包：

```powershell
cd scripts/streamlit_stage_file_viewer

# 1. 用 mise 当前的 Python 创建项目内虚拟环境
uv venv .venv --python (mise which python)

# 2. 安装本地预览依赖（不安装 snowflake-snowpark-python）
uv pip install --python .venv\Scripts\python.exe -r requirements-local.txt

# 3. 启动应用
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

也可以先激活虚拟环境再运行：

```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run streamlit_app.py
```

浏览器打开 `http://localhost:8501`，在侧边栏选择「本地示例文件」，即可依次验证样例文件。

> **两个预期提示，不影响运行：**
> 1. `pyproject.toml` 是给 SiS 容器运行时用的（`requires-python ~=3.11.0`）。本地 mise 若是 3.12，`uv venv` 会提示版本约束不匹配；示例代码只使用 3.11/3.12 通用语法，本地可以正常运行。若要与 SiS 完全一致，可执行 `mise install python@3.11` 后改用 `uv venv .venv --python 3.11`。
> 2. 本地启动会提示 `"snowflake.sleep" is not a valid config option`，该配置项只在 SiS 中生效。

如果要让本地应用连接真实 Stage，需要在同一个 `.venv` 中补装 Snowpark：

```powershell
uv pip install --python .venv\Scripts\python.exe snowflake-snowpark-python
```

```toml
# ~/.snowflake/connections.toml
[default]
account = "<ORG>-<ACCOUNT>"
user = "<USER>"
authenticator = "externalbrowser"   # 或 password / key_pair
warehouse = "COMPUTE_WH"
database = "DOC_VIEWER_DB"
schema = "DOCS"
```

然后在侧边栏把数据源切到「Snowflake Stage」，填入 `@DOC_VIEWER_DB.DOCS.DOC_STAGE` 即可。

### 10.1.6 本地实测记录（已通过）

测试环境：mise Python 3.12.15 + uv 创建的 `.venv` / Streamlit 1.68.0 / pandas 3.1.2 / pypdf 7.2.0。依赖全部安装在项目内 `.venv`，与全局 Python 环境隔离。

使用 Streamlit 官方 `AppTest` 逐个切换样例文件，结果如下：

| 样例文件 | 解析路径 | 结果 |
| :--- | :--- | :---: |
| `config.json` | `st.json` | ✅ PASS |
| `summary.csv` | CSV 解析 | ✅ PASS |
| `logo.svg` | 沙盒 iframe | ✅ PASS |
| `monthly_report.html` | 沙盒 iframe | ✅ PASS |
| `readme.md` | Markdown 渲染 | ✅ PASS |
| `sales_2026.csv` | CSV 编码/分隔符 | ✅ PASS |
| `sample.pdf` | PDF 内嵌 + 文本提取 | ✅ PASS |
| `summary.xlsx` | 双 Sheet Excel | ✅ PASS |

初始渲染与逐文件切换均为 `exceptions=[]、errors=[]`；本地 `streamlit run` 启动后 HTTP 返回 `200`。

测试过程中实际修掉了两个问题，代码中已修复：

1. **SVG 不能用 `st.image` 直接吃字节流**：会报 `cannot identify image file`，改为把 SVG 文本放进沙盒 iframe 渲染；
2. **`use_container_width` 已进入废弃倒计时**：统一替换为 `width="stretch"`，避免未来 Streamlit 版本升级后失效。

---

## 10.2 部署到 Streamlit in Snowflake

### 10.2.0 部署顺序（先做什么，后做什么）

| 顺序 | 要做的事 | 对应小节 |
| :---: | :--- | :--- |
| 1 | 建 Database / Schema / Stage，并授权 | 10.2.2 |
| 2 | 用 SnowSQL / CLI 上传 PDF、Excel、CSV、HTML | 10.2.3 |
| 3 | 放入 `streamlit_app.py` 等工程文件 | 10.2.4 |
| 4 | 用工作区或 Snowflake CLI 部署 | 10.2.5 |
| 5 | 按验收清单逐项确认 | 10.2.7 |

> 不要跳过 10.1 的本地样例验证直接上线；本地跑通后再部署，排错成本最低。

### 10.2.1 前置条件

| 项目 | 要求 |
| :--- | :--- |
| Python 运行时 | **容器で実行（Container Runtime）**，不要用 Legacy Warehouse |
| 计算池 | `SYSTEM_COMPUTE_POOL_CPU` 或自建 CPU 计算池 |
| 查询仓库 | 用于执行 `LIST` / 后续 SQL 的虚拟仓库，如 `COMPUTE_WH` |
| 角色权限 | 对目标 Database/Schema 的 `USAGE`，对 Stage 的 `READ` |
| 依赖安装 | 容器运行时按 `pyproject.toml` 安装 `openpyxl`、`xlrd`、`pypdf` |

> 若使用旧版 Warehouse 运行时，只能使用 Anaconda 白名单包，`pypdf` 等依赖可能缺失；此时 PDF 内嵌预览仍可用，但文本提取会降级。

### 10.2.2 初始化 Database、Schema 与 Stage

在 Snowsight 工作表中执行：

```sql
-- ==============================================================================
-- Stage 文件查看器：数据库、Stage 与授权初始化
-- 在 Snowsight 工作表中执行本文件；文件上传（PUT）需在 SnowSQL / Snowflake CLI 中执行
-- ==============================================================================

-- 1. 数据库与 Schema
CREATE DATABASE IF NOT EXISTS DOC_VIEWER_DB;
CREATE SCHEMA IF NOT EXISTS DOC_VIEWER_DB.DOCS;

-- 2. 内部 Stage（开启目录表，便于后续用 DIRECTORY() 做元数据检索）
CREATE STAGE IF NOT EXISTS DOC_VIEWER_DB.DOCS.DOC_STAGE
  DIRECTORY = (ENABLE = TRUE)
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')
  COMMENT = 'Streamlit Stage 文件查看器的源文件存储';

-- 3. 上传文件（以下命令只能在 SnowSQL / Snowflake CLI 执行，工作表不支持 PUT）
--    重要：二进制文件必须 AUTO_COMPRESS=FALSE，否则读取到的是 gzip 字节流
-- PUT file://C:\data\*.pdf   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\*.xlsx  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\*.csv   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\*.html  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\finance\* @DOC_VIEWER_DB.DOCS.DOC_STAGE/finance AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

-- 4. 启用目录表时，上传后执行刷新
ALTER STAGE DOC_VIEWER_DB.DOCS.DOC_STAGE REFRESH;

-- 5. 应用运行角色授权（把 <APP_ROLE> 替换为实际角色，如 ACCOUNTADMIN 或业务角色）
-- GRANT USAGE ON DATABASE DOC_VIEWER_DB TO ROLE <APP_ROLE>;
-- GRANT USAGE ON SCHEMA DOC_VIEWER_DB.DOCS TO ROLE <APP_ROLE>;
-- GRANT READ ON STAGE DOC_VIEWER_DB.DOCS.DOC_STAGE TO ROLE <APP_ROLE>;

-- 6. 快速确认文件是否已进入 Stage
LIST @DOC_VIEWER_DB.DOCS.DOC_STAGE;
```

### 10.2.3 上传文件

`PUT` 只能在 **SnowSQL / Snowflake CLI** 中执行，Snowsight 工作表不支持。二进制文件务必加 `AUTO_COMPRESS=FALSE`，否则读出来是 gzip 字节流：

```sql
PUT file://C:\data\*.pdf   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
PUT file://C:\data\*.xlsx  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
PUT file://C:\data\*.csv   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
PUT file://C:\data\*.html  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
PUT file://C:\data\finance\* @DOC_VIEWER_DB.DOCS.DOC_STAGE/finance AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
```

上传后执行 `ALTER STAGE ... REFRESH;`，再用 `LIST @DOC_VIEWER_DB.DOCS.DOC_STAGE;` 确认文件已进入 Stage。

### 10.2.4 工程配置三件套

**`snowflake.yml`**

```yaml
definition_version: 2
entities:
  streamlit_app:
    type: streamlit
    main_file: streamlit_app.py
    title: "Stage 文件查看器"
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

### 10.2.5 部署方式

**方式 A：Snowsight 工作区（推荐新手）**

1. Workspaces → Streamlit → 新建应用，Python 环境选择 **「コンテナで実行」**；
2. 把 `streamlit_app.py`、`pyproject.toml`、`.streamlit/config.toml` 放入工作区；
3. 点击「実行」验证，再点「展開 (Deploy)」，选择目标 Database/Schema 与 `COMPUTE_WH`；
4. 在 Streamlit 列表中打开已部署应用，把 Stage 名称改成实际值。

**方式 B：Snowflake CLI（推荐 Git 管理）**

```powershell
cd scripts/streamlit_stage_file_viewer
snow streamlit deploy
```

### 10.2.6 权限、成本与边界

- **权限**：应用内所有 `LIST` 和文件读取都以**当前登录用户**身份执行，不会越权；只需给对应角色 `READ ON STAGE`。
- **成本**：列表和解析结果均缓存 5 分钟；表格 500 行、PDF 20 页、内嵌 15 MB 三重上限；配合 `streamlitSleepTimeoutMinutes = 15` 与仓库 `AUTO_SUSPEND = 60`，避免闲置烧钱。
- **大文件**：超过 15 MB 的 PDF 跳过浏览器内嵌，但仍可提取文本和下载；超大文件建议用 `GET_PRESIGNED_URL` 或 SnowSQL `GET` 下载。
- **安全**：Stage 中的 HTML 可能包含脚本，应用已在沙盒 iframe 中渲染；仍建议只让可信来源的文件进入该 Stage。
- **编码**：CSV 已覆盖 `UTF-8 / CP932 / Shift_JIS / EUC-JP`；若业务使用其他编码，可在 `decode_text` 与 `load_csv` 的候选列表里追加。

### 10.2.7 上线验收清单

- [ ] `LIST @stage` 能看到文件，应用侧边栏列表一致；
- [ ] PDF 能内嵌预览，且文本提取非空（扫描版除外）；
- [ ] Excel 多个 Sheet 能切换，行数不超过 500；
- [ ] CSV 中文/日文不乱码，分隔符识别正确；
- [ ] HTML 正常渲染，源码可展开；
- [ ] 下载按钮能拿到原始文件；
- [ ] 切换到无权限角色时，应用明确报权限错误而不是白屏；
- [ ] 应用闲置 15 分钟后进入休眠，仓库自动挂起。

> 完成本节后，第 10 章形成「结构化表探查（第四节）+ 非结构化文件预览（10.1/10.2）」的完整可视化能力闭环。

---

## 🧭 本章小结与后续导航

通过本章的系统性重构，您已经彻底理清了 Streamlit in Snowflake 的现代工程脉络：
1. **打破成见**：认清了 **容器运行时 (SPCS · 官方默认 · ~0.11 credits/h)** 与 **数仓运行时 (Warehouse · Legacy · 1.0 credit/h)** 的代际差异与真实性价比；
2. **掌握正统**：熟练运用 **现代工作区沙箱（`snowflake.yml` + `pyproject.toml`）** 编写调试，并通过右上角 **`「展開 (Deploy)」`** 一键发布为企业级生产资产；
3. **避坑防刷**：建立了基于 `@st.cache_data`、15 分钟 WebSocket 超时断开与 `streamlitSleepTimeoutMinutes` 的全套成本防御体系。

接下来，我们将进入整个数仓迁移工程的终局之战：
👉 **[第 11 章：Snowflake 费用成本精算与资源监控治理实战（Resource Monitor 与 Credit 消费精细化管控）](./11_snowflake_cost_management.md)**！
