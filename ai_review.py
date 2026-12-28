"""Produce an offline report on identifiable AI PR reviews from the annual cache."""

from collections import defaultdict
import csv
import html
import io
import os
from pathlib import Path


BOT_KEYS = {
    "copilot-pull-request-reviewer": "copilot",
    "coderabbitai": "coderabbit",
}
FIELDS = (
    "year", "prs", "copilot", "coderabbit", "lower", "upper", "lower_pct",
    "upper_pct", "bot_prs", "public_prs", "private_prs", "internal_prs", "covered",
    "missing", "unknown_events", "end_utc", "status",
)


def _read(path: Path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _known_aliases(inputs: Path):
    aliases = {}
    for row in _read(inputs / "partner_lookup.csv"):
        key = BOT_KEYS.get(row["account"].strip().casefold().removesuffix("[bot]"))
        if key and row["account_type"].strip().casefold() == "bot":
            aliases[row["alias"]] = key
    return aliases


def _range(first, second, bot_prs, prs):
    # A∪B is smallest when the smaller set lies inside the larger set.
    # The maximum is bounded by the number of PRs with any known bot interaction.
    combined = first + second
    cap = min(bot_prs, prs)
    max_overlap = min(first, second)
    lower = max(combined - max_overlap, first, second)
    upper = min(combined, cap)
    if lower < 0 or lower > upper:
        raise ValueError("AI review counts contradict the PR coverage totals.")
    return lower, upper


def _number(row, key):
    value = int(row[key])
    if value < 0:
        raise ValueError("AI review counts must be nonnegative.")
    return value


def _rates(lower, upper, prs):
    if not prs:
        return None, None
    return round(lower * 100 / prs, 2), round(upper * 100 / prs, 2)


def _year_rows(inputs: Path):
    aliases = _known_aliases(inputs)
    for year in range(2017, 2027):
        summary = inputs / f"partner_summary-{year}.csv"
        partners = inputs / f"partners-{year}.csv"
        if not (summary.is_file() and partners.is_file()):
            yield {"year": year, "status": "missing_cache"}
            continue
        metadata, = _read(summary)
        counts = defaultdict(list)
        for row in _read(partners):
            tool = aliases.get(row["alias"])
            if tool and row["bot"] == "1":
                counts[tool].append(_number(row, "reviews"))
        if any(len(values) > 1 for values in counts.values()):
            raise ValueError("Found more than one ranked bot alias for one tool and year.")
        first = sum(counts["copilot"])
        second = sum(counts["coderabbit"])
        keys = ("prs", "bot_prs", "public_prs", "private_prs", "internal_prs",
                "covered", "missing", "unknown_events")
        values = {key: _number(metadata, key) for key in keys}
        lower, upper = _range(first, second, values["bot_prs"], values["prs"])
        low_rate, high_rate = _rates(lower, upper, values["prs"])
        if values["missing"] or values["unknown_events"] or values["covered"] < values["prs"]:
            status = "known_gaps"
        else:
            status = "observed"
        yield dict(
            year=year, copilot=first, coderabbit=second, lower=lower, upper=upper,
            lower_pct=low_rate, upper_pct=high_rate, end_utc=metadata["end_utc"],
            status=status, **values,
        )


def _write(path: Path, content: str):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as out:
        os.fchmod(out.fileno(), 0o600)
        out.truncate(0)
        out.write(content)


def _interval(low, high, suffix=""):
    if low is None:
        return "—"
    a = f"{low:,}" if isinstance(low, int) else f"{low:.2f}"
    b = f"{high:,}" if isinstance(high, int) else f"{high:.2f}"
    return f"{a}{suffix}" if low == high else f"{a}–{b}{suffix}"


def _table(rows):
    chart = []
    for row in rows:
        year = row["year"]
        if row["status"] == "missing_cache":
            chart.append(f'<tr><th scope="row">{year}</th><td colspan="7">快照暂缺</td></tr>')
            continue
        reachable = _interval(row["lower"], row["upper"])
        percent = _interval(row["lower_pct"], row["upper_pct"], "%")
        gap = row["upper_pct"] or 0
        certain = row["lower_pct"] or 0
        coverage = f'{row["covered"]:,} / {row["prs"]:,}'
        issues = row["missing"]
        unknown = row["unknown_events"]
        chart.append(
            f'<tr><th scope="row">{year}</th><td>{row["prs"]:,}</td><td>{row["copilot"]:,}</td>'
            f'<td>{row["coderabbit"]:,}</td><td class="reach">{reachable}</td>'
            f'<td class="chart-cell"><span>{percent}</span>'
            f'<i class="bar" style="--low:{certain}%;--span:{gap - certain:.2f}%;" aria-hidden="true"></i></td>'
            f'<td>{coverage}</td><td>{issues:,} / {unknown:,}</td></tr>'
        )
    return "\n".join(chart)


def _methodology(latest):
    timestamp = html.escape(latest["end_utc"])
    outside = latest["prs"] - latest["public_prs"]
    if not outside and latest["prs"]:
        year_note = f'缓存中的 {latest["prs"]:,} 个 {latest["year"]} 年 PR 均为公开。'
    else:
        year_note = f'缓存中 {latest["year"]} 年的 {latest["prs"]:,} 个 PR 里，{latest["public_prs"]:,} 个为公开。'
    return (
        f'<p>截至 <code>{timestamp}</code>。{year_note}'
        '这份协作缓存未保留 PR 的仓库归属。</p>'
    )


def _html(rows):
    latest = next((row for row in reversed(rows) if row["status"] != "missing_cache"), None)
    if latest:
        reach = _interval(latest["lower"], latest["upper"])
        share = _interval(latest["lower_pct"], latest["upper_pct"], "%")
        stats = f"""
        <div class="summary" aria-label="{latest['year']} 年概览">
          <div><span>受审核的 PR</span><strong>{reach}</strong></div>
          <div><span>占当年样本</span><strong>{share}</strong></div>
          <div><span>当年创建的 PR</span><strong>{latest['prs']:,}</strong></div>
        </div>
        """
        context = _methodology(latest)
    else:
        stats, context = "", "<p>当前没有完整的年度缓存。</p>"
    return f"""<!DOCTYPE html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>GitHub · AI 审核覆盖</title>
<style>
:root {{
  color-scheme: dark;
  --ink: #0d1219;
  --text: #f3f6ef;
  --muted: #acbac6;
  --mint: #7aefc1;
  --purple: #c0a7ff;
  --gold: #ffd28a;
  --line: #33414f;
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans CJK SC", sans-serif;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; color: var(--text); line-height: 1.6;
  background: radial-gradient(ellipse at 20% 0%, #1b46393f, transparent 45%),
              radial-gradient(ellipse at 88% 4%, #624a9138, transparent 38%), var(--ink);
}}
main {{ max-width: 1090px; margin: auto; padding: clamp(26px, 6vw, 78px); }}
h1 {{ font-size: clamp(40px, 8vw, 83px); line-height: 1.05; letter-spacing: -.065em; margin: 10px 0 16px; }}
h1 span, .kicker {{ color: var(--mint); }}
.kicker, code, strong, table {{ font-variant-numeric: tabular-nums; }}
.kicker {{ font: 12px "SF Mono", Menlo, monospace; letter-spacing: .1em; }}
p {{ color: var(--muted); margin: 0 0 16px; }}
.summary {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 27px 0 32px; }}
.summary div {{ padding: 12px 14px; border: 1px solid var(--line); border-radius: 13px; background: #131e27; }}
.summary span, .summary strong {{ display: block; }}
.summary span {{ color: var(--muted); font-size: 13px; }}
.summary strong {{ font-size: clamp(20px, 4vw, 38px); color: var(--mint); letter-spacing: -.045em; }}
.summary div:nth-child(2) strong {{ color: var(--purple); }}
.summary div:nth-child(3) strong {{ color: var(--gold); }}
section {{ margin: 22px 0; }}
h2 {{ font-size: 21px; margin: 0 0 9px; }}
.table-wrap {{ overflow: auto; border: 1px solid var(--line); border-radius: 12px; }}
table {{ border-collapse: collapse; width: 100%; font-size: 13px; text-align: right; background: #111a22; }}
th, td {{ padding: 9px 10px; border-bottom: 1px solid #24313d; white-space: nowrap; }}
tbody tr:last-child > * {{ border-bottom: none; }}
tbody tr:last-child {{ background: #1b2935; }}
th:first-child {{ text-align: left; }}
thead {{ background: #1b2732; color: var(--muted); }}
.reach {{ color: var(--mint); font-weight: 660; }}
.chart-cell {{ min-width: 130px; }}
.bar {{
  display: block; height: 4px; margin-top: 3px; border-radius: 5px; background:
  linear-gradient(90deg, var(--mint) 0 var(--low),
      var(--purple) var(--low) calc(var(--low) + var(--span)), #344553 0);
}}
.method {{ max-width: 68ch; }}
code {{ color: var(--gold); font-size: .92em; }}
footer {{ margin-top: 27px; color: var(--muted); font-size: 13px; }}
@media(max-width: 650px) {{
  .summary {{ gap: 6px; }}
  .summary div {{ padding: 8px; }}
  .summary span {{ font-size: 11px; }}
}}
</style>
</head>
<body>
<main>
<header>
  <div class="kicker">GITHUB / 2017–2026</div>
  <h1><span>AI</span> 审核覆盖</h1>
  <p>有多少你创建的 PR 收到了 GitHub Copilot 或 CodeRabbit 的审核？</p>
  {stats}
</header>
<section aria-labelledby="history-title">
<h2 id="history-title">历年覆盖</h2>
<div class="table-wrap" tabindex="0">
  <table>
    <thead><tr>
      <th scope="col">年份</th><th scope="col">创建 PR</th><th scope="col">Copilot</th>
      <th scope="col">CodeRabbit</th><th scope="col">审核覆盖</th><th scope="col">覆盖率</th>
      <th scope="col">完整读取 / 样本</th><th scope="col">缺失 PR / 未知账户互动</th>
    </tr></thead>
    <tbody>{_table(rows)}</tbody>
  </table>
</div>
</section>
<section class="method" aria-labelledby="method-title">
<h2 id="method-title">统计口径</h2>
<p>分母是 GitHub 返回的、由你在当年创建的 PR，包括你向其他人仓库提交的 PR。分子只计 Copilot 或 CodeRabbit 在同一年提交过审核的 PR。每个工具在同一 PR 上最多计一次，单独发表评论不算审核。</p>
<p>汇总数据保留每个工具的覆盖数，缺少两者在单个 PR 上是否重叠的信息。下限为较大的单工具覆盖数，上限取两工具之和、有机器人互动的 PR 数和已发现的创建 PR 数中的最小值。区间描述已观测样本能确定的范围，缺失 PR 或未知账户可能导致漏计。</p>
{context}
</section>
<section class="method" aria-labelledby="attribution-title">
<h2 id="attribution-title">如何按仓库衡量 AI 使用</h2>
<p><strong>写代码。</strong>按仓库记录每个 PR 是否使用 AI 辅助编写，分为「确认使用」「确认未用」「未知」。用确认使用数除以有明确记录的 PR 数，同时给出有记录的 PR 占全部 PR 的比例。历史提交中的明确工具署名、作者声明和能关联到改动的工具日志可作为证据。缺少署名的 PR 归为未知。直接推送的提交另算。</p>
<p><strong>审核代码。</strong>保存仓库、PR 编号、审核工具和审核日期，按仓库与 PR 编号去重。自动审核也会计入。若要判断审核是否影响代码，还需核对建议和后续修改。零表示在此口径下未观测到这两个工具审核 PR。</p>
<p><strong>项目调用 AI。</strong>如果关心应用运行时的 AI 用量，可按项目归集 API 请求、输入和输出 token 以及费用。依赖包、配置文件和代码风格都不足以判断实际调用量。</p>
</section>
<footer>本地生成 · 数据列见 ai_review.csv</footer>
</main>
</body>
</html>
"""


def write_report(inputs: Path, outputs: Path) -> None:
    """Write the Chinese summary and the exact data behind it."""
    rows = list(_year_rows(inputs))
    table = io.StringIO(newline="")
    writer = csv.DictWriter(table, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    page = _html(rows)
    _write(outputs / "ai_review.csv", table.getvalue())
    _write(outputs / "ai_review.html", page)
