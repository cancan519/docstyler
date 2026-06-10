from __future__ import annotations

import html
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Optional
from urllib.parse import urlencode


SourceType = Literal["body", "table"]
SCHEMA_VERSION = "dry-run-report/v1"


@dataclass(frozen=True)
class DryRunRow:
    source: SourceType
    location: str
    table_path: Optional[tuple[int, int, int]]
    index: int
    text_preview: str
    current_style: str
    suggested_style: str
    rule: str
    marker: Literal["KEEP", "STYLE_CHANGE", "UNKNOWN"]
    locate_href: str


def _marker(current_style: str, suggested_style: str) -> Literal["KEEP", "STYLE_CHANGE", "UNKNOWN"]:
    cur = (current_style or "").strip()
    sug = (suggested_style or "").strip()
    if not sug:
        return "UNKNOWN"
    if cur and cur != sug:
        return "STYLE_CHANGE"
    return "KEEP"


def _preview(text: str, max_len: int = 120) -> str:
    t = (text or "").strip().replace("\n", " ")
    if len(t) <= max_len:
        return t
    return t[: max_len - 1] + "…"


def _locate_url(
    *,
    doc_path: str,
    source: SourceType,
    para_index: int,
    table_path: Optional[tuple[int, int, int]],
    preview: str,
) -> str:
    params: dict[str, Any] = {
        "doc": doc_path,
        "source": source,
        "index": int(para_index),
        "preview": preview,
    }
    if table_path is not None:
        params["t"], params["r"], params["c"] = map(int, table_path)
    return "docstyler://locate?" + urlencode(params)


def build_rows_from_decisions(
    *,
    doc_path: str,
    decisions: list[dict[str, Any]],
    config_type: Literal["legacy", "dsl"],
) -> list[DryRunRow]:
    """
    `decisions` is a normalized list with keys:
      - source: body|table
      - table_path: (t,r,c) or None
      - index: int (position in decision list)
      - text: str
      - current_style: str
      - suggested_style: str
      - rule: str (dsl rule_name or legacy inferred_level)
    """
    out: list[DryRunRow] = []
    for i, d in enumerate(decisions):
        source: SourceType = d.get("source") or "body"
        tp = d.get("table_path")
        table_path = tuple(tp) if isinstance(tp, (list, tuple)) and len(tp) == 3 else None
        text = d.get("text") or ""
        preview = _preview(text)
        current_style = d.get("current_style") or ""
        suggested_style = d.get("suggested_style") or ""
        rule = d.get("rule") or ""

        loc = "" if table_path is None else f"T{table_path[0]} R{table_path[1]} C{table_path[2]}"
        marker = _marker(current_style, suggested_style)
        href = _locate_url(
            doc_path=str(doc_path),
            source=source,
            para_index=int(d.get("para_index") if d.get("para_index") is not None else i),
            table_path=table_path,
            preview=preview,
        )
        out.append(
            DryRunRow(
                source=source,
                location=loc,
                table_path=table_path,
                index=i,
                text_preview=preview,
                current_style=current_style,
                suggested_style=suggested_style,
                rule=rule,
                marker=marker,
                locate_href=href,
            )
        )
    return out


def _tbody_html_static(rows: list[DryRunRow]) -> str:
    """QTextBrowser does not run JavaScript; embed rows as real <tr> cells."""
    lines: list[str] = []
    for r in rows:
        src = "表格" if r.source == "table" else "正文"
        loc = html.escape(r.location or str(r.index))
        tp = html.escape(r.text_preview or "")
        cs = html.escape(r.current_style or "")
        ss = html.escape(r.suggested_style or "")
        mk = html.escape(r.marker)
        rl = html.escape(r.rule or "")
        href_attr = html.escape(r.locate_href, quote=True)
        lines.append(
            f'<tr class="marker-{r.marker}">'
            f'<td class="nowrap">{src}</td>'
            f'<td class="nowrap">{loc}</td>'
            f'<td class="preview">{tp}</td>'
            f'<td class="nowrap">{cs}</td>'
            f'<td class="nowrap">{ss}</td>'
            f'<td class="nowrap">{mk}</td>'
            f'<td class="nowrap">{rl}</td>'
            f'<td class="nowrap"><a href="{href_attr}">定位</a></td>'
            f"</tr>"
        )
    return "\n".join(lines)


def render_report_html(
    *,
    input_filename: str,
    doc_path: str,
    config_type: Literal["legacy", "dsl"],
    rows: list[DryRunRow],
    include_tables: bool,
    generated_at: Optional[str] = None,
    for_qtext_browser: bool = False,
    preview_row_limit: int = 200,
    full_report_disk_path: Optional[str] = None,
) -> str:
    gen = generated_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    counts = {"total": len(rows), "style_change": 0, "unknown": 0, "keep": 0, "table": 0}
    for r in rows:
        counts[r.marker.lower()] = counts.get(r.marker.lower(), 0) + 1  # type: ignore[index]
        if r.source == "table":
            counts["table"] += 1
    # normalize keys
    counts["style_change"] = sum(1 for r in rows if r.marker == "STYLE_CHANGE")
    counts["unknown"] = sum(1 for r in rows if r.marker == "UNKNOWN")
    counts["keep"] = sum(1 for r in rows if r.marker == "KEEP")
    est_full = 0.0 if counts["total"] == 0 else (counts["total"] - counts["unknown"]) / counts["total"]

    if for_qtext_browser:
        total_n = len(rows)
        cap = max(0, int(preview_row_limit))
        shown = rows if cap == 0 else rows[:cap]
        tbody = _tbody_html_static(shown)
        truncated = total_n > len(shown)
        hint = html.escape(full_report_disk_path or "")
        warn = ""
        if truncated:
            warn = f"""
  <div class="card" style="background:#fff8e6;border-color:#e8c96a;">
    <p><strong>应用内预览已截断</strong>：表格仅含前 <strong>{len(shown)}</strong> / <strong>{total_n}</strong> 条。
    QTextBrowser 加载全表会导致界面长时间「未响应」；完整内容与筛选请用浏览器打开完整报告：
    <code style="word-break:break-all;">{hint or "（同目录 *_dry_run_report.html）"}</code></p>
    <p class="muted">下方「定位」链接仅在应用内可用；在浏览器打开完整报告时定位行为可能受限。</p>
  </div>"""
        return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>DocStyler Dry Run Report</title>
  <style>
    body {{ font-family: -apple-system, Segoe UI, Arial, sans-serif; margin: 16px; color: #111; }}
    .muted {{ color: #666; }}
    .card {{ border: 1px solid #ddd; border-radius: 10px; padding: 12px 14px; margin-bottom: 12px; }}
    .row {{ display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }}
    .pill {{ display: inline-block; padding: 2px 10px; border-radius: 999px; border: 1px solid #ddd; background: #fafafa; }}
    .pill strong {{ margin-right: 6px; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ border-bottom: 1px solid #eee; padding: 8px 6px; text-align: left; vertical-align: top; }}
    th {{ position: sticky; top: 0; background: #fff; z-index: 1; border-bottom: 1px solid #ddd; }}
    .marker-STYLE_CHANGE {{ background: #fff7e6; }}
    .marker-UNKNOWN {{ background: #fff1f2; }}
    .nowrap {{ white-space: nowrap; }}
    .preview {{ max-width: 520px; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="row">
      <div class="pill"><strong>文件</strong>{html.escape(input_filename)}</div>
      <div class="pill"><strong>生成时间</strong>{html.escape(gen)}</div>
      <div class="pill"><strong>规则类型</strong>{html.escape(config_type)}</div>
      <div class="pill"><strong>含表格段落</strong>{'是' if include_tables else '否'}</div>
    </div>
    <div class="row muted" style="margin-top:8px;">
      <div class="pill"><strong>总段落</strong>{counts['total']}</div>
      <div class="pill"><strong>STYLE_CHANGE</strong>{counts['style_change']}</div>
      <div class="pill"><strong>UNKNOWN</strong>{counts['unknown']}</div>
      <div class="pill"><strong>KEEP</strong>{counts['keep']}</div>
      <div class="pill"><strong>表格段落</strong>{counts['table']}</div>
      <div class="pill"><strong>可计算指标</strong>估算成功率={est_full:.1%}</div>
    </div>
    <p class="muted" style="margin-top:10px;">
      下方表格为<strong>应用内静态预览</strong>（无脚本）。筛选/搜索请用浏览器打开完整报告 HTML。
    </p>
  </div>{warn}
  <div class="card">
    <table>
      <thead>
        <tr>
          <th class="nowrap">来源</th>
          <th class="nowrap">位置</th>
          <th>文本预览</th>
          <th class="nowrap">当前样式</th>
          <th class="nowrap">建议样式</th>
          <th class="nowrap">标记</th>
          <th class="nowrap">规则/依据</th>
          <th class="nowrap">定位</th>
        </tr>
      </thead>
      <tbody>
{tbody}
      </tbody>
    </table>
  </div>
</body>
</html>"""

    rows_json = json.dumps([asdict(r) for r in rows], ensure_ascii=False)

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>DocStyler Dry Run Report</title>
  <style>
    body {{ font-family: -apple-system, Segoe UI, Arial, sans-serif; margin: 16px; color: #111; }}
    .muted {{ color: #666; }}
    .card {{ border: 1px solid #ddd; border-radius: 10px; padding: 12px 14px; margin-bottom: 12px; }}
    .row {{ display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }}
    .pill {{ display: inline-block; padding: 2px 10px; border-radius: 999px; border: 1px solid #ddd; background: #fafafa; }}
    .pill strong {{ margin-right: 6px; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ border-bottom: 1px solid #eee; padding: 8px 6px; text-align: left; vertical-align: top; }}
    th {{ position: sticky; top: 0; background: #fff; z-index: 1; border-bottom: 1px solid #ddd; }}
    .marker-STYLE_CHANGE {{ background: #fff7e6; }}
    .marker-UNKNOWN {{ background: #fff1f2; }}
    .nowrap {{ white-space: nowrap; }}
    .preview {{ max-width: 520px; }}
    .controls label {{ margin-right: 10px; }}
    input[type="search"] {{ padding: 6px 8px; min-width: 240px; border: 1px solid #ddd; border-radius: 8px; }}
  </style>
</head>
<body>
  <script type="application/json" id="docstyler_schema">
    {html.escape(json.dumps({"schema_version": SCHEMA_VERSION}, ensure_ascii=False))}
  </script>
  <div class="card">
    <div class="row">
      <div class="pill"><strong>文件</strong>{html.escape(input_filename)}</div>
      <div class="pill"><strong>生成时间</strong>{html.escape(gen)}</div>
      <div class="pill"><strong>规则类型</strong>{html.escape(config_type)}</div>
      <div class="pill"><strong>含表格段落</strong>{'是' if include_tables else '否'}</div>
    </div>
    <div class="row muted" style="margin-top:8px;">
      <div class="pill"><strong>总段落</strong>{counts['total']}</div>
      <div class="pill"><strong>STYLE_CHANGE</strong>{counts['style_change']}</div>
      <div class="pill"><strong>UNKNOWN</strong>{counts['unknown']}</div>
      <div class="pill"><strong>KEEP</strong>{counts['keep']}</div>
      <div class="pill"><strong>表格段落</strong>{counts['table']}</div>
      <div class="pill"><strong>可计算指标</strong>估算成功率={est_full:.1%}</div>
    </div>
    <div class="muted" style="margin-top:10px;">
      指标说明：这里的“估算成功率”按 (1-UNKNOWN/总段落) 计算，仅反映“规则能否给出建议样式”，不等价于最终视觉完全符合模板的人工验收结果。
      <br/>
      提示：若要“点击定位到 Word”，请在 DocStyler 桌面端内打开本报告；外部浏览器可能无法触发定位。
    </div>
  </div>

  <div class="card controls">
    <div class="row">
      <label><input type="checkbox" id="onlyStyleChange" checked> 只看 STYLE_CHANGE</label>
      <label><input type="checkbox" id="onlyHeadings"> 只看标题类（suggested_style=Heading*）</label>
      <label><input type="checkbox" id="onlyTables"> 只看表格段落</label>
      <label><input type="checkbox" id="onlyUnknown"> 只看 UNKNOWN</label>
      <input id="q" type="search" placeholder="搜索 文本预览/样式名/规则…" />
      <span class="muted" id="shown"></span>
    </div>
  </div>

  <div class="card">
    <table>
      <thead>
        <tr>
          <th class="nowrap">来源</th>
          <th class="nowrap">位置</th>
          <th>文本预览</th>
          <th class="nowrap">当前样式</th>
          <th class="nowrap">建议样式</th>
          <th class="nowrap">标记</th>
          <th class="nowrap">规则/依据</th>
          <th class="nowrap">定位</th>
        </tr>
      </thead>
      <tbody id="tbody"></tbody>
    </table>
  </div>

  <script>
    const rows = {rows_json};
    const tbody = document.getElementById('tbody');
    const onlyStyleChange = document.getElementById('onlyStyleChange');
    const onlyHeadings = document.getElementById('onlyHeadings');
    const onlyTables = document.getElementById('onlyTables');
    const onlyUnknown = document.getElementById('onlyUnknown');
    const q = document.getElementById('q');
    const shown = document.getElementById('shown');

    function isHeadingStyle(s) {{
      return (s || '').toLowerCase().startsWith('heading');
    }}

    function matchQuery(r, text) {{
      const t = (text || '').trim().toLowerCase();
      if (!t) return true;
      return (
        (r.text_preview || '').toLowerCase().includes(t) ||
        (r.current_style || '').toLowerCase().includes(t) ||
        (r.suggested_style || '').toLowerCase().includes(t) ||
        (r.rule || '').toLowerCase().includes(t)
      );
    }}

    function render() {{
      tbody.innerHTML = '';
      const text = q.value;
      let cnt = 0;
      for (const r of rows) {{
        if (onlyStyleChange.checked && r.marker !== 'STYLE_CHANGE') continue;
        if (onlyUnknown.checked && r.marker !== 'UNKNOWN') continue;
        if (onlyHeadings.checked && !isHeadingStyle(r.suggested_style)) continue;
        if (onlyTables.checked && r.source !== 'table') continue;
        if (!matchQuery(r, text)) continue;

        const tr = document.createElement('tr');
        tr.className = 'marker-' + r.marker;
        tr.innerHTML = `
          <td class="nowrap">${{r.source === 'table' ? '表格' : '正文'}}</td>
          <td class="nowrap">${{r.location || r.index}}</td>
          <td class="preview">${{r.text_preview ? r.text_preview.replace(/</g,'&lt;') : ''}}</td>
          <td class="nowrap">${{(r.current_style || '').replace(/</g,'&lt;')}}</td>
          <td class="nowrap">${{(r.suggested_style || '').replace(/</g,'&lt;')}}</td>
          <td class="nowrap">${{r.marker}}</td>
          <td class="nowrap">${{(r.rule || '').replace(/</g,'&lt;')}}</td>
          <td class="nowrap"><a href="${{r.locate_href}}">定位</a></td>
        `;
        tbody.appendChild(tr);
        cnt += 1;
      }}
      shown.textContent = `显示：${{cnt}} / ${{rows.length}}`;
    }}

    for (const el of [onlyStyleChange, onlyHeadings, onlyTables, onlyUnknown]) {{
      el.addEventListener('change', render);
    }}
    q.addEventListener('input', render);
    render();
  </script>
</body>
</html>"""


def write_report(path: str | Path, html_text: str) -> Path:
    p = Path(path)
    if not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html_text, encoding="utf-8")
    return p

