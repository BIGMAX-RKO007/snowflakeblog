"""Test Data Lab: 多格式非结构化数据实验台。

同一份 test_data 内容以 CSV / Excel / PDF / Excel-HTML 四种形式存在：
- CSV：UTF-8 BOM、标题行 + 表头 + 分节标记
- XLSX：1 个 Sheet、表格 + 1 个 BarChart
- PDF：1 页视觉导出，可提取文本
- HTML：Excel 导出的 Big5 frameset 子页，依赖 56 张图片

本地模式读取 data/；SiS 模式通过 SnowflakeFile 读取 Stage。
"""

from __future__ import annotations

import base64
import csv
import io
import re
from pathlib import Path

import openpyxl
import pandas as pd
import pypdf
import streamlit as st
import streamlit.components.v1 as components

try:
    from snowflake.snowpark.context import get_active_session
except ImportError:  # 本地未安装 Snowpark
    get_active_session = None

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"

CSV_NAME = "test_data.csv"
XLSX_NAME = "test_data.xlsx"
PDF_NAME = "test_data.pdf"
HTML_NAME = "test_data.files/sheet001.htm"
HTML_ASSET_DIR = "test_data.files"
DEFAULT_STAGE = "@TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE"

MAX_TEXT_CHARS = 20_000
MAX_PDF_EMBED_BYTES = 15 * 1024 * 1024
MAX_PDF_RENDER_PAGES = 10
PDF_RENDER_SCALE = 2.0
SECTION_MARKERS = ("写真", "グラフ")

st.set_page_config(
    page_title="Test Data Lab",
    page_icon="🧪",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# 运行时与文件访问
# ---------------------------------------------------------------------------
@st.cache_resource
def detect_sis_session():
    if get_active_session is None:
        return None
    try:
        return get_active_session()
    except Exception:
        return None


SIS_SESSION = detect_sis_session()


def normalize_stage(value: str) -> str:
    stage = (value or "").strip()
    if not stage.startswith("@"):
        stage = "@" + stage
    return stage.rstrip("/")


def stage_join(stage: str, rel: str) -> str:
    return f"{normalize_stage(stage)}/{rel.lstrip('/')}"


@st.cache_data(ttl=300, show_spinner=False)
def read_bytes(rel: str, stage: str, is_sis: bool) -> bytes:
    if is_sis:
        from snowflake.snowpark.files import SnowflakeFile

        with SnowflakeFile.open(stage_join(stage, rel), "rb") as handle:
            return handle.read()
    return (DATA_DIR / rel).read_bytes()


def decode_text(
    data: bytes,
    candidates: tuple[str, ...] = ("utf-8-sig", "utf-8", "big5", "gb18030", "cp932", "euc-jp"),
) -> tuple[str, str]:
    for encoding in candidates:
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), "utf-8(replace)"


# ---------------------------------------------------------------------------
# 解析：CSV / Excel 共用同一套分节表格逻辑
# ---------------------------------------------------------------------------
def _first_non_empty(cells: list[str]) -> str:
    return next((cell.strip() for cell in cells if cell and cell.strip()), "")


def parse_sectioned_rows(rows: list[list[str]]) -> dict:
    header_index = None
    start_col = 0

    for index, row in enumerate(rows):
        cells = [str(cell).strip() if cell is not None else "" for cell in row]
        first = _first_non_empty(cells)
        if first.lower().rstrip(".") == "no" and any(cell.lower() == "name" for cell in cells):
            header_index = index
            start_col = next(i for i, cell in enumerate(cells) if cell)
            break

    if header_index is None:
        return {"headers": [], "rows": [], "sections": [], "error": "未找到表头行（No. / name）"}

    header_cells = [str(cell).strip() if cell is not None else "" for cell in rows[header_index]][start_col:]
    headers = [cell or f"col_{i + 1}" for i, cell in enumerate(header_cells)]
    width = len(headers)

    data_rows: list[list[str]] = []
    sections: list[dict] = []

    for row in rows[header_index + 1 :]:
        cells = [str(cell).strip() if cell is not None else "" for cell in row]
        first = _first_non_empty(cells)
        if first in SECTION_MARKERS:
            sections.append({"name": first, "after_row": len(data_rows)})
            continue
        if not first:
            continue
        values = cells[start_col:]
        values = (values + [""] * width)[:width]
        data_rows.append(values)

    return {"headers": headers, "rows": data_rows, "sections": sections, "error": None}


@st.cache_data(ttl=300, show_spinner=False)
def load_csv(stage: str, is_sis: bool) -> dict:
    raw = read_bytes(CSV_NAME, stage, is_sis)
    text, encoding = decode_text(raw)
    rows = list(csv.reader(io.StringIO(text)))
    parsed = parse_sectioned_rows(rows)
    return {"raw": raw, "text": text, "encoding": encoding, **parsed}


@st.cache_data(ttl=300, show_spinner=False)
def load_excel(stage: str, is_sis: bool) -> dict:
    raw = read_bytes(XLSX_NAME, stage, is_sis)
    workbook = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
    sheets: dict[str, dict] = {}

    for worksheet in workbook.worksheets:
        rows = [
            ["" if value is None else str(value) for value in row]
            for row in worksheet.iter_rows(values_only=True)
        ]
        parsed = parse_sectioned_rows(rows)
        sheets[worksheet.title] = {
            **parsed,
            "max_row": worksheet.max_row,
            "max_column": worksheet.max_column,
            "images": len(worksheet._images),
            "charts": [type(chart).__name__ for chart in worksheet._charts],
        }

    return {"raw": raw, "sheets": sheets}


@st.cache_data(ttl=300, show_spinner=False)
def load_pdf(stage: str, is_sis: bool) -> dict:
    raw = read_bytes(PDF_NAME, stage, is_sis)
    reader = pypdf.PdfReader(io.BytesIO(raw))
    text = "\n\n".join((page.extract_text() or "") for page in reader.pages)

    page_images: list[bytes] = []
    render_error = None
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(raw)
        try:
            for index in range(min(len(pdf), MAX_PDF_RENDER_PAGES)):
                page = pdf[index]
                bitmap = page.render(scale=PDF_RENDER_SCALE)
                image = bitmap.to_pil()
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                page_images.append(buffer.getvalue())
                bitmap.close()
                page.close()
        finally:
            pdf.close()
    except Exception as exc:
        render_error = f"{type(exc).__name__}: {exc}"

    return {
        "raw": raw,
        "pages": len(reader.pages),
        "text": text,
        "page_images": page_images,
        "render_error": render_error,
    }


# ---------------------------------------------------------------------------
# 解析：Excel 导出的 HTML（Big5 + 相对图片）
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def build_html_document(stage: str, is_sis: bool) -> dict:
    raw = read_bytes(HTML_NAME, stage, is_sis)
    text, encoding = decode_text(raw)

    text = re.sub(r"<script\b[^>]*>.*?</script>", "", text, flags=re.I | re.S)
    text = re.sub(r"<link\b[^>]*>", "", text, flags=re.I)
    text = re.sub(r"charset\s*=\s*[\"']?[^\"'\s>]+", "charset=utf-8", text, flags=re.I)

    try:
        css_bytes = read_bytes(f"{HTML_ASSET_DIR}/stylesheet.css", stage, is_sis)
        css_text, _ = decode_text(css_bytes)
        text = text.replace("</head>", f"<style>{css_text}</style></head>", 1)
    except Exception:
        pass

    embedded: dict[str, str] = {}
    missing: dict[str, str] = {}

    def replace_src(match: re.Match) -> str:
        prefix, src = match.group(1), match.group(2)
        name = Path(src).name
        if not re.fullmatch(r"image\d+\.png", name, flags=re.I):
            return match.group(0)
        if name in missing:
            return match.group(0)
        if name not in embedded:
            try:
                image_bytes = read_bytes(f"{HTML_ASSET_DIR}/{name}", stage, is_sis)
                embedded[name] = base64.b64encode(image_bytes).decode("ascii")
            except Exception as exc:
                missing[name] = f"{type(exc).__name__}: {exc}"
                return match.group(0)
        return f'{prefix}data:image/png;base64,{embedded[name]}'

    text = re.sub(r'(src\s*=\s*["\']?)([^"\'\s>]+)', replace_src, text, flags=re.I)

    return {
        "raw": raw,
        "document": text,
        "encoding": encoding,
        "embedded_images": len(embedded),
        "missing_images": sorted(missing),
        "missing_details": missing,
    }


# ---------------------------------------------------------------------------
# 渲染工具
# ---------------------------------------------------------------------------
def render_pdf(data: bytes) -> None:
    try:
        st.pdf(data)
        return
    except Exception:
        pass

    encoded = base64.b64encode(data).decode("ascii")
    if hasattr(st, "iframe"):
        st.iframe(f"data:application/pdf;base64,{encoded}", height=820)
    else:
        components.html(
            f'<iframe src="data:application/pdf;base64,{encoded}" '
            'width="100%" height="800" style="border:0"></iframe>',
            height=820,
            scrolling=True,
        )


def format_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / 1024 / 1024:.2f} MB"


def data_source_sidebar() -> tuple[str, bool]:
    with st.sidebar:
        st.header("数据源")

        if SIS_SESSION is not None:
            st.success("SiS 运行环境")
            stage = st.text_input("Stage 名称", value=DEFAULT_STAGE)
            is_sis = True
        else:
            st.info("本地模式")
            st.caption(f"读取目录：`{DATA_DIR}`")
            stage = DEFAULT_STAGE
            is_sis = False

        if st.button("清空缓存并重新读取"):
            st.cache_data.clear()
            st.rerun()

        st.divider()
        st.caption(
            "本地模式读取 data/；SiS 模式通过 SnowflakeFile 读取 Stage。"
            "HTML 预览会自动内联图片并移除跳转脚本。"
        )

    return stage, is_sis


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------
st.title("Test Data Lab · 多格式非结构化数据实验台")
st.caption("同一份 test_data 内容：CSV / Excel / PDF / Excel-HTML 的解析与还原对比")

stage, is_sis = data_source_sidebar()

try:
    with st.spinner("正在读取 test_data 文件..."):
        csv_data = load_csv(stage, is_sis)
        excel_data = load_excel(stage, is_sis)
        pdf_data = load_pdf(stage, is_sis)
        html_data = build_html_document(stage, is_sis)
except Exception as exc:
    st.error(f"读取 test_data 失败：{type(exc).__name__}: {exc}")
    st.stop()

csv_bytes = csv_data["raw"]
excel_bytes = excel_data["raw"]
pdf_bytes = pdf_data["raw"]
html_bytes = html_data["raw"]

first_sheet_name = next(iter(excel_data["sheets"]), None)
first_sheet = excel_data["sheets"].get(first_sheet_name, {}) if first_sheet_name else {}

metric_cols = st.columns(4)
metric_cols[0].metric("CSV 数据行", len(csv_data["rows"]), help="不含标题行和分节标记")
metric_cols[1].metric("Excel 数据行", len(first_sheet.get("rows", [])), help=f"Sheet: {first_sheet_name or '-'}")
metric_cols[2].metric("PDF 页数", pdf_data["pages"])
metric_cols[3].metric("HTML 内联图片", html_data["embedded_images"], help="已转为 data URI 的图片数量")

st.warning(
    "CSV 是分节导出：第 1 行是「テーブル」标题，第 2 行才是表头，"
    "后面还有「写真」「グラフ」分节；解析器已自动识别，不会把标题当数据。"
)
st.info(
    "Excel 中有 1 个 BarChart，openpyxl 无法直接渲染图表；"
    "完整视觉效果请查看 PDF 或 HTML Tab。"
)
if html_data["missing_images"]:
    first_missing = html_data["missing_images"][0]
    detail = html_data.get("missing_details", {}).get(first_missing, "")
    st.error(
        f"HTML 有 {len(html_data['missing_images'])} 张图片未找到："
        f"{', '.join(html_data['missing_images'][:5])}；首个错误：{detail}"
    )

tab_overview, tab_csv, tab_excel, tab_pdf, tab_html = st.tabs(
    ["总览", "CSV", "Excel", "PDF", "HTML"]
)

# ---------------------------------------------------------------------------
# 总览
# ---------------------------------------------------------------------------
with tab_overview:
    st.subheader("文件与解析状态")

    status_rows = [
        {
            "格式": "CSV",
            "文件": CSV_NAME,
            "大小": format_bytes(len(csv_bytes)),
            "解析结果": csv_data["error"] or f"{len(csv_data['rows'])} 行 × {len(csv_data['headers'])} 列",
        },
        {
            "格式": "Excel",
            "文件": XLSX_NAME,
            "大小": format_bytes(len(excel_bytes)),
            "解析结果": (
                f"{len(excel_data['sheets'])} 个 Sheet"
                if first_sheet.get("error") is None
                else first_sheet.get("error")
            ),
        },
        {
            "格式": "PDF",
            "文件": PDF_NAME,
            "大小": format_bytes(len(pdf_bytes)),
            "解析结果": f"{pdf_data['pages']} 页，文本 {len(pdf_data['text'])} 字符",
        },
        {
            "格式": "HTML",
            "文件": HTML_NAME,
            "大小": format_bytes(len(html_bytes)),
            "解析结果": f"{html_data['encoding']}，内联 {html_data['embedded_images']} 张图片",
        },
    ]
    st.dataframe(pd.DataFrame(status_rows), width="stretch", hide_index=True)

    st.subheader("CSV 与 Excel 表格一致性")
    if csv_data["error"] or first_sheet.get("error"):
        st.warning("CSV 或 Excel 解析失败，无法做一致性检查。")
    else:
        csv_headers = csv_data["headers"]
        excel_headers = first_sheet.get("headers", [])
        csv_rows = csv_data["rows"]
        excel_rows = first_sheet.get("rows", [])
        header_match = csv_headers == excel_headers
        row_match = len(csv_rows) == len(excel_rows)

        comparison = pd.DataFrame(
            [
                {"项目": "列名", "CSV": " / ".join(csv_headers), "Excel": " / ".join(excel_headers), "一致": "是" if header_match else "否"},
                {"项目": "数据行数", "CSV": str(len(csv_rows)), "Excel": str(len(excel_rows)), "一致": "是" if row_match else "否"},
            ]
        )
        st.dataframe(comparison, width="stretch", hide_index=True)

        if header_match and row_match:
            st.success(f"CSV 与 Excel 的表格部分一致：{len(csv_rows)} 行 × {len(csv_headers)} 列。")
        else:
            st.warning("CSV 与 Excel 的表格部分存在差异，请查看上面的对比结果。")

    st.subheader("这批测试数据的特点")
    st.markdown(
        """
        - 数据来源是 Snowflake `DATABASES` 视图的 `DESCRIBE TABLE` 结果，共 10 个字段；
        - **CSV** 只包含表格部分，`写真` / `グラフ` 只是分节标记；
        - **Excel** 包含表格和 1 个柱状图；
        - **PDF** 是完整的视觉导出版，适合确认最终版式；
        - **HTML** 是 Excel 的 frameset 子页，图片和日文字形以 PNG 形式存在。
        """
    )

# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------
with tab_csv:
    st.subheader("CSV 解析结果")
    if csv_data["error"]:
        st.error(csv_data["error"])
    else:
        st.caption(
            f"编码：{csv_data['encoding']} · "
            f"{len(csv_data['rows'])} 行 × {len(csv_data['headers'])} 列"
        )
        st.dataframe(
            pd.DataFrame(csv_data["rows"], columns=csv_data["headers"]),
            width="stretch",
            hide_index=True,
        )

        if csv_data["sections"]:
            names = "、".join(section["name"] for section in csv_data["sections"])
            st.info(f"检测到分节标记：{names}。CSV 中没有对应的图片或图表数据。")

        with st.expander("查看原始 CSV 文本"):
            st.code(csv_data["text"][:MAX_TEXT_CHARS], language="csv")

        st.download_button(
            "下载原始 CSV",
            data=csv_bytes,
            file_name=CSV_NAME,
            mime="text/csv",
        )

# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
with tab_excel:
    st.subheader("Excel 解析结果")
    sheet_names = list(excel_data["sheets"])
    selected_sheet = st.selectbox("工作表", sheet_names, index=0)
    sheet = excel_data["sheets"][selected_sheet]

    meta_cols = st.columns(3)
    meta_cols[0].metric("数据行", len(sheet["rows"]))
    meta_cols[1].metric("嵌入图片", sheet["images"])
    meta_cols[2].metric("图表", len(sheet["charts"]))

    if sheet["error"]:
        st.error(sheet["error"])
    else:
        st.caption(
            f"尺寸：{sheet['max_row']} 行 × {sheet['max_column']} 列 · "
            f"{len(sheet['rows'])} 行 × {len(sheet['headers'])} 列"
        )
        st.dataframe(
            pd.DataFrame(sheet["rows"], columns=sheet["headers"]),
            width="stretch",
            hide_index=True,
        )

        if sheet["sections"]:
            names = "、".join(section["name"] for section in sheet["sections"])
            st.info(f"检测到分节标记：{names}。图表位于「グラフ」区域。")

        if sheet["charts"]:
            st.info(
                f"图表类型：{', '.join(sheet['charts'])}。"
                "openpyxl 不能直接渲染图表，请切换到 PDF 或 HTML Tab 查看视觉效果。"
            )

    st.download_button(
        "下载原始 Excel",
        data=excel_bytes,
        file_name=XLSX_NAME,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
with tab_pdf:
    st.subheader("PDF 预览")
    st.caption(f"{pdf_data['pages']} 页 · {format_bytes(len(pdf_bytes))}")

    if pdf_data["page_images"]:
        for index, image in enumerate(pdf_data["page_images"], 1):
            st.image(
                image,
                caption=f"第 {index} 页 / 共 {pdf_data['pages']} 页",
                width="stretch",
            )
        if pdf_data["pages"] > len(pdf_data["page_images"]):
            st.info(
                f"为保证性能，仅渲染前 {len(pdf_data['page_images'])} 页；"
                "其余页面可下载原文件查看。"
            )
        st.caption(
            "为避免 Chrome 拦截 iframe 内的 PDF 查看器，这里使用服务端渲染的页面图片；"
            "原始 PDF 仍可下载。"
        )
    else:
        st.warning(f"PDF 页面渲染失败：{pdf_data['render_error']}")
        if len(pdf_bytes) <= MAX_PDF_EMBED_BYTES:
            render_pdf(pdf_bytes)

    with st.expander("查看 PDF 提取文本"):
        st.code(pdf_data["text"][:MAX_TEXT_CHARS] or "(未提取到文本)", language="text")

    st.download_button(
        "下载原始 PDF",
        data=pdf_bytes,
        file_name=PDF_NAME,
        mime="application/pdf",
    )

# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
with tab_html:
    st.subheader("HTML 预览（Excel 导出子页）")
    st.caption(
        f"编码：{html_data['encoding']} · 已内联 {html_data['embedded_images']} 张图片 · "
        "已移除跳转脚本与外部样式链接"
    )

    if hasattr(st, "iframe"):
        st.iframe(html_data["document"], height=1100, width="stretch")
    else:
        components.html(html_data["document"], height=1100, scrolling=True)

    with st.expander("查看原始 HTML（解码后前 20,000 字符）"):
        st.code(html_data["document"][:MAX_TEXT_CHARS], language="html")

    st.download_button(
        "下载原始 HTML 子页",
        data=html_bytes,
        file_name="sheet001.htm",
        mime="text/html",
    )

    st.caption(
        "这里渲染的是 `test_data.files/sheet001.htm`，而不是外层 frameset `test_data.htm`；"
        "外层 frameset 只负责标签栏，单 Sheet 时没有额外信息。"
    )

st.divider()
st.caption(
    "本地模式：`data/` 目录；SiS 模式：Sidebar 中的 Stage。"
    " 文件读取、CSV/Excel 解析和 HTML 内联均做了 5 分钟缓存。"
)
