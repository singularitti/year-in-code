"""Generate the owner-only Year in Code explorer from local CSV snapshots."""

from collections import Counter, defaultdict
import csv
import json
import os
from pathlib import Path


CREDITS = ("commits", "prs", "issues", "reviews")
COUNT_FIELDS = (
    *CREDITS, "repositories", "restricted", "other", "total", "commit_repos",
    "threads", "bot", "merged", "merged_all", "humans", "bots", "covered", "missing",
    "missing_merges", "partner_prs", "bot_prs", "unknown_events", "comments",
    "public_prs", "private_prs", "internal_prs", "private_branch_commits",
    "private_branches_active", "membership_credits", "active_memberships",
)


def _rows(path: Path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _numbers(row):
    return {
        key: int(value) if key in COUNT_FIELDS and value else value
        for key, value in row.items()
    }


def _first(path):
    return next((_numbers(row) for row in _rows(path)), {})


def _credit(row):
    return sum(int(row.get(field) or 0) for field in CREDITS)


def _language_rows(repos):
    primary = Counter()
    tagged = Counter()
    for repo in repos:
        primary[repo["language"] or "未分类"] += repo["commits"]
        if repo["commits"]:
            for tag in set(repo["languages"].split("|")) - {""}:
                tagged[tag] += 1
    return [
        {"language": name, "commits": primary[name], "tagged": tagged[name]}
        for name in sorted(primary.keys() | tagged.keys())
    ]


def _file_rows(inputs):
    years = defaultdict(Counter)
    repo_sets = defaultdict(set)
    for row in _rows(inputs / "file_languages.csv"):
        group = row["language"] or {"unknown": "未知", "excluded": "已排除"}.get(row["category"], "未分类")
        key = (group, row["category"])
        for year in (row["year"],"all"):
            years[year][key, "commits"] += int(row["commits"])
            years[year][key, "file_changes"] += int(row["file_changes"])
            repo_sets[year, key].add(row["alias"])
    return {
        year: [
            {"language": key[0], "category": key[1],
             "commits": counts[key, "commits"], "changes": counts[key, "file_changes"],
             "repos": len(repo_sets[year, key])}
            for key in sorted(k for k, metric in counts if metric == "commits")
        ]
        for year, counts in years.items()
    }


def _payload(inputs):
    names = {
        kind: {row["alias"]: row[column] for row in _rows(inputs / filename)}
        for kind, filename, column in (
            ("repos", "repo_lookup.csv", "name"),
            ("orgs", "org_lookup.csv", "name"),
            ("partners", "partner_lookup.csv", "account"),
            ("private", "private_lookup.csv", "name"),
        )
    }
    files = _file_rows(inputs)
    private = defaultdict(list)
    for row in _rows(inputs / "file_commits.csv"):
        if row["alias"] in names["private"]:
            private[row["year"]].append({"alias":row["alias"], "commits":int(row["commits"])})
    outbound = {row["year"]:_numbers(row) for row in _rows(inputs / "outbound.csv")}
    file_coverage = Counter(row["status"] for row in _rows(inputs / "file_coverage.csv"))
    years = {}
    for entry in sorted(inputs.glob("calendar-*.csv")):
        year = entry.stem.split("-")[-1]
        if not (len(year) == 4 and year.isdecimal()):
            continue
        profile = _first(entry)
        if not profile:
            continue
        days = _rows(inputs / f"days-{year}.csv")
        profile["active_days"] = sum(int(day["count"]) > 0 for day in days) if days else None
        repos = [_numbers(row) for row in _rows(inputs / f"repos-{year}.csv")]
        for repo in repos:
            repo["total"] = _credit(repo)
            repo.pop("label", None)
        orgs = [_numbers(row) for row in _rows(inputs / f"orgs-{year}.csv")]
        for org in orgs:
            org["total"] = _credit(org)
        partners = [_numbers(row) for row in _rows(inputs / f"partners-{year}.csv")]
        years[year] = {
            "profile": profile,
            "repos": repos,
            "orgs": orgs,
            "partners": partners,
            "private": private[year],
            "outbound": outbound.get(year, {}),
            "partial": {
                "repos": not (inputs / f"repo_coverage-{year}.csv").is_file(),
                "partners": not (inputs / f"partner_summary-{year}.csv").is_file(),
            },
            "repo_coverage": _first(inputs / f"repo_coverage-{year}.csv"),
            "partner_coverage": _first(inputs / f"partner_summary-{year}.csv"),
            "history": _first(inputs / f"history-{year}.csv"),
            "languages": _language_rows(repos),
            "files": files.get(year, []),
        }
    def summed(view, fields):
        return {key:sum(int(snapshot[view].get(key,0)) for snapshot in years.values()) for key in fields}

    all_years = {
        "profile": summed("profile", ("total","active_days","restricted")),
        "partner_coverage": summed("partner_coverage", ("covered","missing","unknown_events","merged_all")),
        "repo_coverage": summed("repo_coverage", ("unassigned_"+key for key in CREDITS)),
        "outbound": summed("outbound", ("comments","reviews")),
        "partial": {"repos":False,"partners":False},
        "files": files.get("all",[]),
    }
    for view, fields in (("repos", (*CREDITS,"total")), ("orgs", (*CREDITS,"total")),
                         ("partners", ("threads","comments","reviews")), ("private", ("commits",))):
        grouped = {}
        for snapshot in years.values():
            for item in snapshot[view]:
                merged=grouped.setdefault(item["alias"], {**item, **dict.fromkeys(fields,0)})
                for field in fields:
                    merged[field]+=item[field]
        all_years[view]=list(grouped.values())
    all_years["languages"]=_language_rows(all_years["repos"])
    all_years["partner_coverage"]["humans"]=sum(not row["bot"] for row in all_years["partners"])
    return {"years": years, "all": all_years, "names": names, "file_coverage": dict(file_coverage)}


_PAGE = r"""<!DOCTYPE html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>十年代码轨迹 · GitHub</title>
<style>
:root {
  color-scheme: dark;
  --background: #0a1016;
  --panel: #111a22;
  --raised: #18232d;
  --line: #344550;
  --text: #f4f4ec;
  --muted: #a5b6c0;
  --mint: #77efc4;
  --lilac: #c1acff;
  --gold: #f1c97c;
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans CJK SC", sans-serif;
  font-synthesis: none;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  color: var(--text);
  background:
    radial-gradient(ellipse at 82% 6%, #31304968 0%, transparent 38%),
    radial-gradient(ellipse at 10% 1%, #1a3b396a 0%, transparent 29%),
    var(--background);
}
button, input { color: inherit; font: inherit; }
button { cursor: pointer; }
button:focus-visible, input:focus-visible { outline: 2px solid var(--mint); outline-offset: 3px; }
header, main { max-width: 1240px; margin: auto; padding-inline: clamp(18px, 4vw, 60px); }
header { padding-top: 29px; }
.masthead, .chart-head, .table-tools, .foot {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px;
}
.brand, .kicker, .range, .axis, .bar-value, td.number, .metric-value, .sample {
  font-family: "SF Mono", Menlo, monospace;
  font-variant-numeric: tabular-nums;
}
.brand, .kicker { color: var(--mint); font-size: 12px; letter-spacing: .09em; }
.privacy, .bot-option {
  display: inline-flex; align-items: center; gap: 8px;
  color: var(--muted); font-size: 13px; line-height: 1.4;
}
.privacy { border: 1px solid var(--line); border-radius: 999px; padding: 8px 12px; }
.privacy:has(input:checked) { color: var(--gold); border-color: #aa8956; }
input[type=checkbox] { margin: 0; accent-color: var(--mint); width: 16px; height: 16px; }
h1 { margin: 62px 0 12px; font-size: clamp(44px, 8vw, 96px); line-height: 1.08; letter-spacing: -.065em; }
h1 span { color: var(--mint); }
.intro { margin: 0 0 35px; color: var(--muted); font-size: 15px; line-height: 1.7; }
.hidden { display: none !important; }
main { padding-bottom: 45px; }
.panel {
  background: linear-gradient(132deg, #131e26, #101820);
  border: 1px solid #2b3a45;
  border-radius: 22px;
}
.chart-panel { padding: 20px clamp(10px, 2.6vw, 26px) 16px; }
h2 { margin: 0; font-size: 21px; letter-spacing: -.025em; }
h3 { margin: 0; font-size: 16px; font-weight: 600; }
.chart-key, .tabs, .chips { display: flex; flex-wrap: wrap; gap: 4px; }
.control {
  border: 1px solid transparent;
  padding: 7px 11px;
  border-radius: 9px;
  color: var(--muted);
  background: transparent;
  font-size: 13px;
}
.control:hover { color: var(--text); background: var(--raised); }
.control[aria-pressed=true] { background: #233841; border-color: #4a6570; color: var(--mint); }
.trend {
  margin-top: 16px;
  display: grid;
  grid-template-columns: repeat(10, minmax(0, 1fr));
  gap: clamp(3px, 1vw, 10px);
}
.year {
  display: grid;
  grid-template-rows: 26px 115px 26px;
  text-align: center;
  align-items: end;
  padding: 0 clamp(0px, 1vw, 12px);
  min-width: 0;
  border: none;
  border-bottom: 2px solid transparent;
  border-radius: 6px;
  color: var(--muted);
  background: transparent;
}
.year:hover, .year.current { background: #283740; color: var(--text); }
.year.current { border-color: var(--mint); }
.year.current .bar { background: linear-gradient(180deg, var(--mint), #2e9378); }
.year.incomplete .bar { background: repeating-linear-gradient(135deg, #ad95ed 0, #ad95ed 5px, #7d6abd 5px, #7d6abd 8px); }
.bar {
  width: 100%; max-width: 61px; margin: auto auto 0;
  border-radius: 5px 5px 0 0; background: linear-gradient(180deg, #a693e1, #564781);
  height: var(--height); transition: height 240ms ease;
}
.axis, .bar-value { display: block; padding-bottom: 4px; font-size: clamp(8px, 1.2vw, 12px); }
.bar-value { color: var(--text); }
.range { color: var(--muted); font-size: 12px; line-height: 1.65; }
.year-heading {
  margin: 31px 0 13px;
  display: flex; flex-wrap: wrap; align-items: baseline; gap: 13px;
}
.year-heading h2 { font-size: 42px; line-height: 1; letter-spacing: -.05em; }
.metrics {
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px;
}
.metric { min-width: 0; padding: 15px 16px; border-radius: 15px; }
.metric:nth-child(2) .metric-value { color: var(--lilac); }
.metric:nth-child(3) .metric-value { color: var(--gold); }
.metric-name, .delta { display: block; font-size: 12px; color: var(--muted); }
.metric-value { display: block; margin: 5px 0 3px; font-size: clamp(18px, 3.3vw, 34px); color: var(--mint); }
.language-panel { margin-top: 16px; padding: 17px 19px; }
.language-panel h2 { font-size: 16px; margin-bottom: 12px; }
.timeline {
  display: grid; grid-template-columns: repeat(10, minmax(0, 1fr));
  gap: 8px;
}
.stack-item { min-width: 0; }
.stack {
  display: flex; width: 100%; overflow: hidden; margin-bottom: 4px; height: 11px;
  border-radius: 3px; background: #26353e;
}
.stack .segment { height: 100%; flex-grow: 0; flex-shrink: 0; }
.chips { margin-top: 9px; gap: 7px 14px; color: var(--muted); font-size: 11px; }
.chip::before {
  content: ""; display: inline-block; width: 7px; height: 7px; border-radius: 50%;
  margin-right: 5px; background: var(--color);
}
.detail { margin-top: 30px; }
.tabs { margin-bottom: 11px; }
.tabs .control { padding: 10px 14px; font-size: 14px; }
.table-tools { margin: 12px 0 12px; }
.table-tools input[type=search] {
  width: min(310px, 100%); min-height: 39px; border: 1px solid var(--line); border-radius: 8px;
  background: #101820; padding: 8px 12px;
}
.table-tools input::placeholder { color: var(--muted); opacity: .9; }
.table-note { min-height: 2em; margin: 0 0 11px; font-size: 13px; color: var(--muted); line-height: 1.65; }
.table-wrap {
  overflow: auto; max-height: 570px; border: 1px solid #303f4a;
  border-radius: 12px; background: #101820;
}
table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 13px; }
th, td { padding: 10px 12px; border-bottom: 1px solid #22313b; text-align: left; }
tr:last-child td { border-bottom: 0; }
tbody tr:hover td { background: #17242e; }
th { position: sticky; top: 0; background: #1b2a34; z-index: 1; white-space: nowrap; }
th button { border: none; color: var(--muted); background: transparent; padding: 0; }
th[aria-sort] button { color: var(--mint); }
th button:hover { color: var(--text); }
td.number, th.number { text-align: right; }
td.primary { color: var(--text); font-weight: 600; min-width: 130px; overflow-wrap: anywhere; }
td.muted { color: var(--muted); }
td.total { color: var(--mint); }
.foot { margin-top: 10px; color: var(--muted); font-size: 12px; line-height: 1.6; }
footer { padding: 25px 0 12px; color: var(--muted); font-size: 12px; line-height: 1.7; }
@media(max-width: 620px) {
  h1 { margin-top: 44px; }
  .metrics { grid-template-columns: repeat(2, 1fr); }
  .chart-panel { border-radius: 14px; }
  .year { grid-template-rows: 18px 78px 22px; }
  .year-heading h2 { font-size: 32px; }
  .tabs .control { padding-inline: 8px; font-size: 12px; }
  .timeline { gap: 4px; }
}
@media(prefers-reduced-motion: reduce) { .bar { transition: none; } }
</style>
</head>
<body>
<header>
  <div class="masthead">
    <div class="brand">GITHUB&nbsp; / &nbsp;YEAR IN CODE</div>
    <label class="privacy"><input id="reveal" type="checkbox" autocomplete="off">显示真实名称</label>
  </div>
  <h1>十年<span>代码轨迹</span></h1>
  <p class="intro">按年份比较贡献、仓库、组织和协作，查看编程语言如何变化。</p>
</header>
<main>
  <section class="panel chart-panel" aria-labelledby="trend-title">
    <div class="chart-head">
      <h2 id="trend-title">年度趋势</h2>
      <div class="chart-key" id="chart-key" aria-label="选择趋势指标"></div>
    </div>
    <div class="trend" id="trend" aria-label="选择年份"></div>
  </section>
  <section aria-labelledby="year-title">
    <div class="year-heading"><h2 id="year-title"></h2><button class="control" type="button" id="all">十年合计</button><span class="range" id="year-range"></span></div>
    <div class="metrics" id="metrics"></div>
  </section>
  <section class="panel language-panel" id="language-panel">
    <h2>仓库主语言的历年占比</h2>
    <div class="timeline" id="timeline"></div>
    <div class="chips" id="legend"></div>
  </section>
  <section class="detail" aria-labelledby="detail-title">
    <h2 class="hidden" id="detail-title">年度明细</h2>
    <div class="tabs" id="tabs" aria-label="明细类别"></div>
    <p class="table-note" id="table-note"></p>
    <div class="table-tools">
      <input id="search" type="search" autocomplete="off" placeholder="筛选当前榜单" aria-label="筛选当前榜单">
      <label class="bot-option hidden" id="bot-option"><input id="bots" autocomplete="off" type="checkbox">包括机器人</label>
    </div>
    <div class="table-wrap" id="table-wrap" tabindex="0" aria-label="明细表">
      <table aria-describedby="table-note"><thead id="head"></thead><tbody id="body"></tbody></table>
    </div>
    <div class="foot" id="rows-status" aria-live="polite"></div>
  </section>
  <footer>本地数据浏览器。真实仓库、组织和账户名称随页面保存在此文件中，请仅在本地查看。</footer>
</main>
<script type="application/json" id="data">PAYLOAD</script>
<script>
"use strict";

const data = JSON.parse(document.getElementById("data").textContent);
const years = Object.keys(data.years).sort();
const $ = id => document.getElementById(id);
const fmt = new Intl.NumberFormat("zh-CN");
const number = n => n == null ? "—" : fmt.format(n);
const formatDate = value => value ? value.slice(0, 10).replaceAll("-", "/") : "—";
const sum = (rows, key) => rows.reduce((total, row) => total + (Number(row[key]) || 0), 0);
const labels = {
  total: "贡献", repos: "有贡献的仓库", orgs: "有贡献的组织", partners: "协作账户", code: "代码语言与工具",
};
const meta = {
  repos: {
    label: "仓库", order: "total",
    about: "按 GitHub 可归属到具体仓库的提交、创建 PR、创建议题和提交 PR 审核四项贡献积分之和排名。",
    columns: [["alias","仓库"], ["org","所属组织"], ["visibility","可见性"], ["total","贡献积分"],
      ["commits","提交"], ["prs","创建 PR"], ["issues","创建议题"], ["reviews","PR 审核"],
      ["language","主语言"], ["languages","全部语言标签"]],
  },
  orgs: {
    label: "组织", order: "total",
    about: "按仓库当前所属的组织汇总同样四项 GitHub 贡献积分。榜单涵盖你有贡献记录的组织。",
    columns: [["alias","组织"], ["total","贡献积分"], ["commits","提交"], ["prs","创建 PR"],
      ["issues","创建议题"], ["reviews","PR 审核"]],
  },
  partners: {
    label: "协作账户", order: "threads",
    about: "在你当年创建的可读取 PR 中，其他账户在当年留下顶层评论或提交审核，每个账户在每个 PR 上计一次。后两列分别统计有该类互动的 PR，可相互重叠。",
    columns: [["alias","协作账户"], ["threads","互动 PR"], ["reviews","有审核的 PR"],
      ["comments","有评论的 PR"], ["bot","账户类型"]],
  },
  private: {
    label: "私有仓库", order: "commits",
    about: "按私有仓库当前默认分支上匹配作者邮箱的非合并提交数排名。按提交者日期分年，不计入公开的仓库排行榜。",
    columns: [["alias","私有仓库"], ["commits","非合并提交"]],
  },
  languages: {
    label: "仓库语言", order: "commits",
    about: "按仓库当前的主语言归集提交数。标签覆盖数统计当年有提交贡献、且当前带有该语言标签的仓库。一个仓库可以带多个标签。",
    columns: [["language","语言"], ["commits","归集提交积分"], ["tagged","标签覆盖仓库"]],
  },
  files: {
    label: "改动文件语言", order: "changes",
    about: "按作者提交的文件路径识别语言，以提交者日期所属年份分组。汇总可读取仓库当前默认分支中的非合并提交。相同提交可能出现在多个仓库，提交数按仓库相加。分类依据路径和仓库语言标签。",
    columns: [["language","语言"], ["category","分类"], ["changes","文件改动数"], ["commits","含改动的提交数"], ["repos","仓库数"]],
  },
};
const category = {code:"编程", markup:"标记", data:"数据", prose:"文档", unknown:"未知", excluded:"已排除"};
const visibility = {PUBLIC:"公开", PRIVATE:"私有", INTERNAL:"内部"};
const state = {
  year: years.at(-1), chart: "total", tab: "repos", reveal: false, bots: false,
  search: "", sort: "total", descending: true,
};

function element(tag, text = "", cls = "") {
  const node = document.createElement(tag);
  node.className = cls;
  node.textContent = text;
  return node;
}

function button(text, pressed, handler, cls = "control") {
  const node = element("button", text, cls);
  node.type = "button";
  node.setAttribute("aria-pressed", String(pressed));
  node.addEventListener("click", handler);
  return node;
}

function chartValue(snapshot, chart) {
  if (chart === "total") return snapshot.profile.total;
  if (chart === "code") return snapshot.files.filter(row => row.category === "code").length;
  if (chart === "partners") return snapshot.partial.partners ? null : snapshot.partner_coverage.humans;
  return snapshot.partial.repos ? null : snapshot[chart].length;
}

function partialYear(snapshot) {
  return snapshot.profile.end && !snapshot.profile.end.endsWith("-12-31T23:59:59Z");
}

function renderTrend() {
  $("chart-key").replaceChildren(...Object.entries(labels).map(([key, label]) =>
    button(label, key === state.chart, () => {
      state.chart = key;
      renderTrend();
      $("chart-key").querySelector('[aria-pressed="true"]').focus();
    })));
  const maximum = Math.max(1, ...years.map(year => chartValue(data.years[year], state.chart) || 0));
  $("trend").style.setProperty("grid-template-columns", `repeat(${years.length}, minmax(0, 1fr))`);
  $("trend").replaceChildren(...years.map(year => {
    const snapshot = data.years[year];
    const n = chartValue(snapshot, state.chart);
    const current = year === state.year;
    const node = button("", current, () => {
      state.year = year;
      renderYear();
      $("trend").querySelector('[aria-pressed="true"]').focus();
    }, "year" + (current ? " current" : "") + (partialYear(snapshot) ? " incomplete" : ""));
    node.setAttribute("aria-label", `${year} 年，${labels[state.chart]} ${number(n)}${partialYear(snapshot) ? "，截至快照日" : ""}`);
    const bar = element("span", "", "bar");
    bar.style.setProperty("--height", `${n == null ? 0 : Math.max(n / maximum * 100, 1)}%`);
    node.append(element("span", number(n), "bar-value"), bar, element("span", year, "axis"));
    return node;
  }));
}

const palette = ["#77efc4", "#c0aaff", "#f0c779", "#7dbbdc", "#e89992", "#aac782"];
function renderLanguageTimeline() {
  const totals = new Map();
  for (const year of years) {
    for (const row of data.years[year].languages) {
      if (row.language !== "未分类") totals.set(row.language, (totals.get(row.language) || 0) + row.commits);
    }
  }
  const top = [...totals].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([name]) => name);
  if (!top.length) {
    $("language-panel").classList.add("hidden");
    return;
  }
  const colors = new Map(top.map((name, index) => [name, palette[index]]));
  colors.set("其他", "#647786");
  $("legend").replaceChildren(...[...colors].map(([name, color]) => {
    const chip = element("span", name, "chip");
    chip.style.setProperty("--color", color);
    return chip;
  }));
  $("timeline").style.setProperty("grid-template-columns", `repeat(${years.length}, minmax(0, 1fr))`);
  $("timeline").replaceChildren(...years.map(year => {
    const item = element("div", "", "stack-item");
    const bar = element("div", "", "stack");
    const rows = data.years[year].languages;
    const all = sum(rows, "commits");
    const parts = new Map(top.map(name => [name, 0]));
    parts.set("其他", 0);
    for (const row of rows) {
      const name = parts.has(row.language) ? row.language : "其他";
      parts.set(name, parts.get(name) + row.commits);
    }
    const title = [];
    for (const [name, count] of parts) {
      if (!count) continue;
      const segment = element("span", "", "segment");
      const fraction = count / all * 100;
      segment.style.width = `${fraction}%`;
      segment.style.background = colors.get(name);
      title.push(`${name} ${fraction.toFixed(1)}%`);
      bar.append(segment);
    }
    item.title = title.length ? title.join(" · ") : "年度仓库语言数据暂缺";
    item.append(bar, element("div", year, "axis"));
    return item;
  }));
}

function compare(previous, current) {
  if (previous == null || current == null) return "同比 · —";
  const difference = current - previous;
  return `较上年 ${difference < 0 ? "−" : difference > 0 ? "+" : ""}${number(Math.abs(difference))}`;
}

function renderYear() {
  renderTrend();
  const snapshot = state.year === "all" ? data.all : data.years[state.year];
  if (!snapshot) {
    $("year-title").textContent = "没有可用的年度快照";
    return;
  }
  const profile = snapshot.profile;
  const previous = data.years[years[years.indexOf(state.year) - 1]];
  $("year-title").textContent = state.year === "all" ? "2017 – 2026" : state.year;
  $("all").textContent = state.year === "all" ? "返回 2026" : "十年合计";
  const date = formatDate(profile.end);
  const time = partialYear(snapshot) ? " " + profile.end.slice(11, 16) : "";
  $("year-range").textContent = `截至 ${date}${time} UTC${partialYear(snapshot) ? " · 年内快照" : ""}`;
  if (state.year === "all") $("year-range").textContent = "累计至 " + formatDate(data.years[years.at(-1)].profile.end);
  const specs = [
    ["GitHub 贡献", profile.total, previous?.profile.total],
    ["活跃日期", profile.active_days, previous?.profile.active_days],
    ["有贡献的仓库", chartValue(snapshot, "repos"), previous && chartValue(previous, "repos")],
    ["协作账户", chartValue(snapshot, "partners"), previous && chartValue(previous, "partners")],
    ["代码语言与工具", chartValue(snapshot, "code"), previous && chartValue(previous, "code")],
    ["合并的 PR", snapshot.partner_coverage.merged_all, previous?.partner_coverage.merged_all],
    ["提交的审核", snapshot.outbound.reviews, previous?.outbound.reviews],
    ["议题和 PR 评论", snapshot.outbound.comments, previous?.outbound.comments],
  ];
  $("metrics").replaceChildren(...specs.map(([label, current, before]) => {
    const card = element("div", "", "panel metric");
    card.append(element("span", label, "metric-name"), element("strong", number(current), "metric-value"),
                element("span", state.year === "all" ? "全期" : partialYear(snapshot) ? "未满全年" : compare(before, current), "delta"));
    return card;
  }));
  renderTable();
}

function cellValue(row, field) {
  if (field === "alias") {
    return (state.reveal ? data.names[state.tab]?.[row.alias] : "") || row.alias;
  }
  if (field === "org") return (state.reveal && data.names.orgs[row.org]) || row.org || "—";
  if (field === "visibility") return visibility[row.visibility?.toUpperCase()] || row.visibility || "—";
  if (field === "bot") return row.bot ? "机器人" : "用户";
  if (field === "category") return category[row.category] || row.category;
  return row[field] ?? "—";
}

function coverageNote(snapshot) {
  if (state.tab === "repos" || state.tab === "orgs" || state.tab === "languages") {
    if (snapshot.partial.repos) return "该年仓库归属统计暂缺。";
    const c = snapshot.repo_coverage;
    const missing = ["commits","prs","issues","reviews"].reduce((n, field) => n + (Number(c[`unassigned_${field}`]) || 0), 0);
    return `GitHub 另报告 ${number(snapshot.profile.restricted)} 次受限贡献。四项指标中有 ${number(missing)} 次未归属到仓库。`;
  }
  if (state.tab === "partners") {
    if (snapshot.partial.partners) return "该年协作统计暂缺。";
    const c = snapshot.partner_coverage;
    return `完整读取 ${number(c.covered)} 个 PR，${number(c.missing)} 个已知缺失或未完整读取的 PR，${number(c.unknown_events)} 次互动的账户未知。`;
  }
  const c = data.file_coverage;
  const found = Object.values(c).reduce((n, value) => n + value, 0);
  return found ? `全期扫描 ${number(found)} 个仓库，其中 ${number(c.ok || 0)} 个读到匹配的改动，${number(c.trees_unavailable || 0)} 个无法读取。无法匹配邮箱的历史提交可能遗漏。` : "路径扫描资料暂缺。";
}

function renderTable() {
  const snapshot = state.year === "all" ? data.all : data.years[state.year];
  if (!snapshot) return;
  const scheme = meta[state.tab];
  const columns = scheme.columns;
  $("bot-option").classList.toggle("hidden", state.tab !== "partners");
  $("table-note").textContent = scheme.about + " " + coverageNote(snapshot);
  const head = element("tr");
  for (const [field, label] of columns) {
    const valuesAreNumbers = !["alias", "org", "visibility", "language", "languages", "bot", "category"].includes(field);
    const direction = state.descending ? "descending" : "ascending";
    const active = field === state.sort;
    const th = element("th", "", valuesAreNumbers ? "number" : "");
    th.scope = "col";
    if (active) th.setAttribute("aria-sort", direction);
    th.append(button(label + (active ? (state.descending ? " ↓" : " ↑") : ""), active, () => {
      state.descending = active ? !state.descending : valuesAreNumbers;
      state.sort = field;
      renderTable();
      $("head").querySelector("[aria-sort] button").focus();
    }, "sort"));
    head.append(th);
  }
  $("head").replaceChildren(head);
  const query = state.search.trim().toLocaleLowerCase();
  const rows = snapshot[state.tab].filter(row =>
    (state.tab !== "partners" || state.bots || !row.bot)
    && (!query || columns.some(([field]) => String(cellValue(row, field)).toLocaleLowerCase().includes(query))));
  rows.sort((a, b) => {
    const p = cellValue(a, state.sort);
    const q = cellValue(b, state.sort);
    const difference = typeof p === "number" && typeof q === "number"
      ? p - q : String(p).localeCompare(String(q), undefined, {numeric:true});
    return (state.descending ? -difference : difference)
      || String(a.alias || a.language).localeCompare(String(b.alias || b.language));
  });
  const items = rows.map(row => {
    const tr = element("tr");
    for (const [field] of columns) {
      const value = cellValue(row, field);
      const primary = field === "alias" || field === "language";
      const numeric = typeof value === "number";
      const cls = primary ? "primary" : numeric ? "number" : "muted";
      tr.append(element("td", numeric ? number(value) : value, cls + (field === state.sort ? " total" : "")));
    }
    return tr;
  });
  if (!items.length) {
    const row = element("tr");
    const cell = element("td", query ? "没有符合筛选条件的记录" : "该年没有已记录的条目", "muted");
    cell.colSpan = columns.length;
    row.append(cell);
    items.push(row);
  }
  $("body").replaceChildren(...items);
  $("rows-status").textContent = `${number(rows.length)} 条记录 · 点击列标题切换排序`;
}

function renderTabs() {
  $("tabs").replaceChildren(...Object.entries(meta).map(([key, info]) =>
    button(info.label, key === state.tab, () => {
      state.tab = key;
      state.sort = info.order;
      state.descending = true;
      state.search = "";
      $("search").value = "";
      $("table-wrap").scrollTop = 0;
      renderTabs();
      renderTable();
      $("tabs").querySelector('[aria-pressed="true"]').focus();
    })));
}

$("reveal").checked = false;
$("all").addEventListener("click", () => {
  state.year = state.year === "all" ? years.at(-1) : "all";
  renderYear();
});
$("bots").checked = false;
$("reveal").addEventListener("change", event => {
  state.reveal = event.target.checked;
  state.search = "";
  $("search").value = "";
  renderTable();
});
$("bots").addEventListener("change", event => {
  state.bots = event.target.checked;
  renderTable();
});
$("search").addEventListener("input", event => {
  state.search = event.target.value;
  renderTable();
});
renderTabs();
renderLanguageTimeline();
renderYear();
</script>
</body>
</html>
"""


def build(inputs: Path, output: Path) -> None:
    """Write the local explorer. The temporary file has owner-only permissions."""
    payload = json.dumps(_payload(inputs), ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    staged = output.with_suffix(".writing")
    descriptor = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(_PAGE.replace("PAYLOAD", payload, 1))
    staged.replace(output)
