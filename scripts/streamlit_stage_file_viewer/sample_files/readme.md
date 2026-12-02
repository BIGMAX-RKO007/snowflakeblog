# Stage 文件查看器 · 示例说明

本目录用于**本地测试**，模拟 Snowflake Stage 中的非结构化文件。

## 覆盖的格式

| 文件 | 用途 |
| --- | --- |
| `sales_2026.csv` | 日文业务数据，验证 CSV 编码与分隔符嗅探 |
| `monthly_report.html` | 自包含 HTML 报表，验证 iframe 渲染 |
| `config.json` | JSON 结构化预览 |
| `readme.md` | Markdown 渲染 |
| `logo.svg` | 图片预览 |
| `summary.xlsx` | 双工作表 Excel，验证多 Sheet 切换 |
| `sample.pdf` | 单页 PDF，验证内嵌预览与文本提取 |
| `finance/summary.csv` | 子目录文件，验证递归扫描 |

## 本地运行

```powershell
cd scripts/streamlit_stage_file_viewer
uv venv .venv --python (mise which python)
uv pip install --python .venv\Scripts\python.exe -r requirements-local.txt
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

浏览器打开 `http://localhost:8501`，数据源选择「本地示例文件」即可逐项验证。
