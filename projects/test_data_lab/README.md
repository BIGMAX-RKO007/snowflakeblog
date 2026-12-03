# Test Data Lab

同一个 `test_data` 内容，以 **CSV / Excel / PDF / Excel-HTML** 四种格式存放，本项目用于对比它们在解析、还原和视觉呈现上的差异。

支持两种运行模式：

- **本地模式**：直接读取 `data/` 目录，不需要 Snowflake 账号；
- **SiS 模式**：部署到 Streamlit in Snowflake（Container Runtime），通过 `SnowflakeFile` 读取 Stage。

---

## 1. 功能

| Tab | 内容 |
| :--- | :--- |
| 总览 | 文件大小、解析状态、CSV 与 Excel 表格一致性检查 |
| CSV | 自动识别标题行、表头和「写真」「グラフ」分节；正确处理字段内的逗号 |
| Excel | Sheet、表格、嵌入图片数量、BarChart 识别 |
| PDF | 服务端渲染页面图片，绕开 Chrome 对 iframe 内 PDF 查看器的拦截；支持文本提取和原文件下载 |
| HTML | 渲染 Excel 导出的 `sheet001.htm`，自动处理 Big5 编码、内联 56 张图片、移除跳转脚本 |

---

## 2. 目录结构

```text
projects/test_data_lab/
├── streamlit_app.py          # 主程序（本地 / SiS 双模式）
├── requirements-local.txt    # 本地 uv 依赖
├── pyproject.toml            # SiS 容器运行时依赖
├── snowflake.yml             # Snowflake CLI v2 部署清单
├── .streamlit/
│   └── config.toml           # 主题 + SiS 15 分钟休眠
├── sql/
│   └── setup_stage.sql       # 建库 / Stage / 上传 / 授权示例
└── data/
    ├── test_data.csv
    ├── test_data.xlsx
    ├── test_data.pdf
    ├── test_data.htm
    └── test_data.files/      # HTML 依赖的图片、CSS、sheet001.htm
```

> `test_data.htm` 是 Excel 导出的外层 frameset；应用实际渲染的是 `test_data.files/sheet001.htm`。两者必须保持在同一个目录层级。

---

## 3. 前置条件

### 本地

- Python 3.11+（推荐用 mise 管理）
- [uv](https://docs.astral.sh/uv/)
- 无需 Snowflake 账号

### Snowflake（仅部署时需要）

- Snowflake 账号，具备创建 Database / Schema / Stage 的权限
- 一个可用的虚拟仓库，例如 `COMPUTE_WH`
- SnowSQL 或 Snowflake CLI（用于 `PUT` 上传和 `snow streamlit deploy`）

---

## 4. 本地启动（从零开始）

```powershell
cd projects/test_data_lab

# 1. 用 mise 当前的 Python 创建项目内虚拟环境
uv venv .venv --python (mise which python)

# 2. 安装本地依赖
uv pip install --python .venv\Scripts\python.exe -r requirements-local.txt

# 3. 启动
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

浏览器打开 `http://localhost:8501`。如果 8501 被占用，Streamlit 会自动使用下一个端口，以终端输出为准。

停止服务：在运行终端按 `Ctrl + C`。

### 预期提示

| 提示 | 说明 |
| :--- | :--- |
| `"snowflake.sleep" is not a valid config option` | `.streamlit/config.toml` 中的 SiS 专属配置，本地 Streamlit 不认识，忽略即可 |
| `requested interpreter ... incompatible with ... ==3.11.*` | `pyproject.toml` 是给 SiS 用的；本地 3.12 可以运行。需要完全一致时执行 `mise install python@3.11`，再用 3.11 建 venv |

---

## 5. 部署到 Streamlit in Snowflake

### 5.1 建 Database、Schema 和 Stage

在 Snowsight 工作表中执行 [sql/setup_stage.sql](sql/setup_stage.sql) 的前半部分：

```sql
CREATE DATABASE IF NOT EXISTS TEST_DATA_DB;
CREATE SCHEMA IF NOT EXISTS TEST_DATA_DB.TEST_DATA;

CREATE STAGE IF NOT EXISTS TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE
  DIRECTORY = (ENABLE = TRUE)
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE');
```

### 5.2 上传文件

`PUT` 只能在 **SnowSQL / Snowflake CLI** 中执行，Snowsight 工作表不支持。

```sql
PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.csv
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.xlsx
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.pdf
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.htm
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

-- HTML 依赖的图片、CSS 和子页，必须保留 test_data.files/ 子目录
PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.files/*
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE/test_data.files AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
```

上传后刷新并确认：

```sql
ALTER STAGE TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE REFRESH;
LIST @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE;
LIST @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE/test_data.files;
```

> 二进制文件必须加 `AUTO_COMPRESS=FALSE`，否则读取到的是 gzip 字节流。  
> 如果 `test_data.files/` 没有上传，HTML Tab 会提示图片缺失。

### 5.3 部署应用

**方式 A：Snowsight 工作区**

1. Workspaces → Streamlit → 新建应用；
2. Python 环境选择 **「コンテナで実行」**；
3. 放入 `streamlit_app.py`、`pyproject.toml`、`.streamlit/config.toml`；
4. 点击「実行」验证，再点「展開 (Deploy)」，选择目标 Database / Schema 与 `COMPUTE_WH`。

**方式 B：Snowflake CLI**

```powershell
cd projects/test_data_lab
snow streamlit deploy
```

部署后打开应用，侧边栏默认 Stage 为：

```text
@TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE
```

如果使用其他 Stage，直接在侧边栏修改即可。

### 5.4 授权

给应用运行角色授予 Stage 读取权限：

```sql
GRANT USAGE ON DATABASE TEST_DATA_DB TO ROLE <APP_ROLE>;
GRANT USAGE ON SCHEMA TEST_DATA_DB.TEST_DATA TO ROLE <APP_ROLE>;
GRANT READ ON STAGE TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE TO ROLE <APP_ROLE>;
```

---

## 6. 依赖与 Snowflake 兼容性

| 依赖 | 用途 | 本地 | SiS 容器运行时 |
| :--- | :--- | :---: | :--- |
| `streamlit[snowflake]` | UI + Snowpark | ✅ | ✅ |
| `pandas` | 表格解析 | ✅ | ✅ |
| `openpyxl` | Excel 读取 | ✅ | ✅ |
| `pypdf` | PDF 页数 / 文本 | ✅ | ✅ |
| `pypdfium2` | PDF 页面渲染为 PNG | ✅ | ⚠️ 见下 |

说明：

- 除 `pypdfium2` 外，其余都是纯 Python 包或 Streamlit 自带依赖，Snowflake 容器运行时可以直接安装。
- `pypdfium2` 带有 PDFium 原生库，PyPI 提供 Linux x86_64 wheel，正常情况下可以在容器运行时安装；这是唯一建议首次部署时确认的依赖。
- 如果 `pypdfium2` 在 SiS 中不可用，`load_pdf` 会捕获异常，PDF Tab 自动回退到 `st.pdf`（浏览器内置预览）和文本提取，应用不会崩溃。
- `pyproject.toml` 使用 `requires-python = "~=3.11.0"`，与 SiS 容器运行时保持一致；本地 3.12 仅用于开发。

---

## 7. 数据解析说明

### CSV

- UTF-8 BOM；
- 第 1 行是「テーブル」标题，第 2 行才是表头；
- 使用 `csv.reader` 而不是 `split(",")`，因此 `"NUMBER(9,0)"` 不会被错误拆列；
- 自动识别「写真」「グラフ」分节，CSV 中只有标记，没有图片或图表数据。

### Excel

- 1 个 Sheet：`test_data`；
- 表格 10 行 × 9 列；
- 1 个 `BarChart`，`openpyxl` 无法直接渲染，需查看 PDF 或 HTML Tab；
- 无嵌入图片。

### PDF

- 1 页视觉导出；
- 使用 `pypdfium2` 服务端渲染为 PNG，避免 Chrome 拦截 iframe 内的 PDF 查看器；
- 同时用 `pypdf` 提取文本，并提供原文件下载；
- 默认最多渲染前 10 页。

### HTML

- Excel 导出的 Big5 frameset 子页；
- 应用读取 `test_data.files/sheet001.htm`，而不是外层 `test_data.htm`；
- 自动移除跳转脚本、内联 `stylesheet.css`、把 56 张 `imageNNN.png` 转为 data URI；
- 将 `<meta charset>` 改写为 UTF-8，避免 Big5 解码后再次乱码。

---

## 8. 常见问题

| 现象 | 处理 |
| :--- | :--- |
| PDF Tab 显示 “This page has been blocked by Chrome” | 已改为服务端渲染；如果仍看到旧页面，重启应用或 `Ctrl + F5` |
| HTML Tab 空白或图片缺失 | 确认 `test_data.files/` 已上传到 Stage 的 `test_data.files/` 子目录 |
| CSV 列错位 | 确认使用项目自带解析逻辑，不要用 `split(",")` 处理带引号字段 |
| `snowflake.sleep` 提示 | 本地预期提示，忽略 |
| Stage 权限错误 | 给运行角色 `READ ON STAGE` |
| `pypdfium2` 安装失败 | 从 `pyproject.toml` 移除该依赖后重新部署；PDF Tab 会回退到 `st.pdf` 和文本提取 |
| 上传后文件仍是 gzip | `PUT` 必须加 `AUTO_COMPRESS=FALSE` |

---

## 9. 验收清单

- [ ] 本地 `streamlit run` 正常打开；
- [ ] 总览显示 CSV 10 行、Excel 10 行、PDF 1 页、HTML 56 张图片；
- [ ] CSV 与 Excel 一致性检查为「一致」；
- [ ] CSV 表格 9 列，`NUMBER(9,0)` 未被拆列；
- [ ] Excel 显示 1 个 BarChart 提示；
- [ ] PDF Tab 显示页面图片，无 Chrome 拦截提示；
- [ ] HTML Tab 显示 Excel 导出页面，图片不缺失；
- [ ] 四个 Tab 的下载按钮都能拿到原文件；
- [ ] SiS 模式下侧边栏 Stage 可修改，切换后能重新读取。
