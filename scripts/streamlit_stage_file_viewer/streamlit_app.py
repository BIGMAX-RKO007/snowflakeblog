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
