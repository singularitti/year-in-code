"""Render the private AI commit attribution tables as a standalone local report."""

import csv
import json
import os
from pathlib import Path


COUNTS = (
    "strict_coauthor", "personal_strict_coauthor", "any_ai", "personal_any_ai",
    "commits", "signed", "coauthor", "declaration", "author", "review",
    "personal", "personal_signed", "personal_coauthor", "personal_declaration",
    "personal_author", "personal_review",
)
TABLES = {
    "evidence": (("scope", "repo", "visibility", "year", "date_utc", "sha",
                  "kind", "tool", "git_trailer", "evidence"), ("personal", "signed")),
    "annual": (("scope", "year"), COUNTS),
    "repo_year": (("scope", "repo", "visibility", "fork", "year"), COUNTS),
    "coverage": (("scope", "repo", "visibility", "fork", "status"), ()),
    "tools": (("scope", "year", "tool"),
              ("signed", "coauthor", "personal_signed", "personal_coauthor")),
}


def _load(path, text_fields, count_fields):
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream)
        missing = set(text_fields + count_fields) - set(rows.fieldnames or ())
        if missing:
            raise ValueError(f"{path.name} is missing columns {', '.join(sorted(missing))}")
        return [
            {**{key: row[key] for key in text_fields},
             **{key: int(row[key]) if row[key] else 0 for key in count_fields}}
            for row in rows
        ]


def write(out: Path) -> None:
    """Write a self-contained report and retain owner-only file permissions."""
    data = {
        table: _load(out / f"{table}.csv", *columns)
        for table, columns in TABLES.items()
    }
    payload = (json.dumps(data, ensure_ascii=False, separators=(",", ":"))
               .replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e"))
    document = PAGE.replace("%%REPORT_DATA%%", payload, 1)
    target = out / "report.html"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.truncate(0)
        stream.write(document)


PAGE = r"""<!doctype html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy"
      content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>GitHub 提交中的 AI 署名</title>
<style>
:root {
    color-scheme: light;
    --ink: #162421; --dim: #52645e; --edge: #d7e0dc; --paper: #f4f6f0;
    --accent: #176b53; --soft: #e3efe7; --card: #fff;
    --mono: ui-monospace, "SF Mono", "Cascadia Mono", Consolas, monospace;
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
}
* {box-sizing: border-box}
body {margin: 0; background: var(--paper); color: var(--ink); line-height: 1.55}
main {width: min(1192px, 100% - 64px); margin: 0 auto 4rem}
header {padding: 3.25rem 0 1.8rem; border-bottom: 1px solid var(--edge)}
header p {margin: 0; color: var(--dim)}
h1 {margin: .2rem 0 .7rem; font-size: clamp(2.1rem, 4.8vw, 4rem); line-height: 1.13; letter-spacing: -.055em}
h2 {margin: 0 0 .8rem; font-size: 1.35rem; letter-spacing: -.025em}
p {margin: 0 0 .8rem}
a {color: var(--accent); text-underline-offset: .2em}
.lede {max-width: 790px}
.proof {font-family:var(--mono); min-width:15rem; max-width:28rem; overflow-wrap:anywhere}
.stamp {white-space:nowrap; font-family:var(--mono)}
.scroll.tall {max-height:32rem}
.tall thead {position:sticky;top:0}
.explanation {margin:.8rem 0 0}
.label {font-size: .83rem; font-weight: 650; color: var(--dim)}
.eyebrow {font: 650 .78rem/1.5 var(--mono); color: var(--accent)}
.controls {display: flex; gap: .95rem 1.5rem; align-items: end; flex-wrap: wrap; padding: 1.3rem 0}
.controls label:not(.check) {display: flex; gap: .3rem; flex-direction: column}
select, input[type="search"], button {
    min-height: 2.45rem; border: 1px solid var(--edge); border-radius: .4rem; padding: .35rem .8rem;
    background: var(--card); color: var(--ink); font: inherit;
}
button {cursor: pointer}
button:disabled {opacity: .55; cursor: default}
label input[type="checkbox"] {margin: 0 .38rem 0 0; accent-color: var(--accent)}
input[type="search"] {width: min(20rem, 100%); min-width: 12rem}
:focus-visible {outline: 3px solid var(--accent); outline-offset: 3px}
.check {display: inline-flex; align-items: center; min-height: 2.45rem}
.cards {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
    border: 1px solid var(--edge); background: var(--card); border-radius: .7rem; overflow: hidden;
}
.metric {padding: 1.1rem 1.25rem; min-height: 6.7rem}
.metric + .metric {border-left: 1px solid var(--edge)}
.metric strong {display: block; margin-top: .22rem; font: 650 clamp(1.35rem, 3vw, 2.15rem)/1.2 var(--mono)}
.metric:first-child {color: #fff; background: #145844}
.metric:first-child .label {color: #e3f0e9}
.note {color: var(--dim); font-size: .88rem}
.overview {display: grid; grid-template-columns: minmax(0, 7fr) minmax(15rem, 4fr); gap: 1.1rem; margin-top: 1.5rem}
.section {margin-top: 1.5rem}
.panel {min-width: 0; background: var(--card); border: 1px solid var(--edge); border-radius: .7rem; padding: 1.25rem}
.scroll {max-width: 100%; overflow-x: auto; border-radius: .35rem}
table {border-collapse: collapse; font-size: .89rem; width: 100%; text-align: left}
th, td {padding: .58rem .64rem; border-bottom: 1px solid var(--edge); vertical-align: middle}
thead {background: #eef3ee; white-space: nowrap}
th {font-weight: 650}
tbody tr:last-child td, tbody tr:last-child th {border-bottom: 0}
tbody tr:hover {background: #f5f8f5}
.selected {background: var(--soft)}
.count {font-family: var(--mono); text-align: right; white-space: nowrap}
.barcell {width: 28%; min-width: 4.5rem}
.track {height: .4rem; width: 100%; background: var(--soft); border-radius: 2rem}
.bar {height: 100%; background: var(--accent); border-radius: 2rem}
.tools {margin: 0; padding: 0; list-style: none}
.tools li {padding: .7rem 0; border-bottom: 1px solid var(--edge)}
.tools li:last-child {border-bottom: 0}
.tool {display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; margin-bottom: .42rem}
.tool strong {font-family: var(--mono); white-space: nowrap; color: var(--accent)}
.repo {min-width: 13rem; overflow-wrap: anywhere}
.repo .name {font-family: var(--mono); font-weight: 600}
.repo .meta {display: block; color: var(--dim); font-size: .76rem}
.pager {display: flex; flex-wrap: wrap; align-items: center; gap: .75rem; margin-top: 1rem}
.pager button {min-width: 4.25rem}
.pager p {margin: 0 auto 0 0}
.downloads {display: flex; gap: .45rem 1.2rem; flex-wrap: wrap; padding: 0; list-style: none; margin: 0}
details {margin-top: 1.4rem}
summary {font-weight: 650; font-size: 1.05rem; cursor: pointer; margin-bottom: .4rem}
details ul {margin-bottom: 0; padding: 0 0 0 1.4rem}
details li + li {margin-top: .35rem}
noscript p {background: #faf0d6; border: 1px solid #dfc58c; padding: 1rem; border-radius: .4rem}
@media (max-width: 850px) {
    main {width: calc(100% - 32px)}
    .overview {grid-template-columns: 1fr}
}
@media (max-width: 630px) {
    header {padding: 2.2rem 0 1.3rem}
    .cards {grid-template-columns: 1fr 1fr}
    .metric:nth-child(3) {border-left: 0}
    .metric:nth-child(n+3) {border-top: 1px solid var(--edge)}
    .panel {padding: .9rem}
    .controls {gap: .65rem .9rem}
}
</style>
</head>
<body>
<main>
<header>
    <p class="eyebrow">本地私密报告 · GitHub 提交历史</p>
    <h1>提交中的 AI 署名</h1>
    <p class="lede" id="period">按年份和仓库查看明确的 AI 共著、生成声明与作者身份。无署名的辅助行为无法识别。</p>
</header>
<noscript><p>使用筛选和统计图需启用 JavaScript，也可直接打开下方 CSV。</p></noscript>
<div class="controls" aria-label="报告范围">
    <label><span class="label">仓库范围</span>
        <select id="scope">
            <option value="affiliated">全部可访问仓库</option>
            <option value="owned">个人名下仓库</option>
        </select>
    </label>
    <label><span class="label">提交归属</span>
        <select id="attribution">
            <option value="personal">本人为主要作者</option>
            <option value="all">所有作者</option>
        </select>
    </label>
    <label><span class="label">年份</span>
        <select id="year"><option value="">全部年份</option></select>
    </label>
</div>
<div class="cards" aria-label="当前范围汇总" aria-live="polite">
    <div class="metric"><span class="label">有 AI 编写署名的提交</span><strong id="total-signed">—</strong></div>
    <div class="metric"><span class="label">有 AI Co-authored-by</span><strong id="total-coauthor">—</strong></div>
    <div class="metric"><span class="label">提交总数</span><strong id="total-commits">—</strong></div>
    <div class="metric"><span class="label">AI 编写署名率</span><strong id="total-rate">—</strong></div>
</div>
<p class="note explanation" id="context"></p>
<div class="overview">
    <section class="panel" aria-labelledby="annual-heading">
        <h2 id="annual-heading">历年提交</h2>
        <div class="scroll tall" tabindex="0">
            <table aria-labelledby="annual-heading">
                <thead><tr><th scope="col">年份</th><th scope="col" class="count">AI 署名</th>
                    <th scope="col" class="count">共著</th><th scope="col" class="count">声明</th>
                    <th scope="col" class="count">提交</th><th scope="col" class="count">署名率</th>
                    <th scope="col" class="barcell">署名数</th></tr></thead>
                <tbody id="annual"></tbody>
            </table>
        </div>
    </section>
    <section class="panel" aria-labelledby="tools-heading">
        <h2 id="tools-heading">AI 工具署名</h2>
        <p class="note" id="tool-note" aria-live="polite"></p>
        <ol class="tools" id="tools"></ol>
        <p class="note" id="tools-empty" hidden>该范围内没有检测到可归属工具的编写署名。</p>
    </section>
</div>
<section class="panel section" aria-labelledby="repos-heading">
    <h2 id="repos-heading">仓库明细</h2>
    <p class="note" id="coverage" aria-live="polite"></p>
    <div class="controls" aria-label="仓库列表筛选">
        <label><span class="label">仓库名称</span>
            <input type="search" id="search" placeholder="搜索 owner/repo" autocomplete="off">
        </label>
        <label><span class="label">可见性</span>
            <select id="visibility"><option value="">全部</option><option value="public">公开</option>
                <option value="private">私有</option><option value="internal">内部</option></select>
        </label>
        <label class="check"><input type="checkbox" id="positives" checked>只看有 AI 编写署名</label>
    </div>
    <div class="scroll" tabindex="0">
        <table aria-labelledby="repos-heading">
            <thead><tr><th scope="col">仓库</th><th scope="col" class="count" aria-sort="descending">AI 署名</th>
                <th scope="col" class="count">Co-authored-by</th><th scope="col" class="count">AI 声明</th>
                <th scope="col" class="count">AI 作者</th><th scope="col" class="count">AI 审核署名</th>
                <th scope="col" class="count">提交</th><th scope="col" class="count">署名率</th>
            </tr></thead>
            <tbody id="repos"></tbody>
        </table>
    </div>
    <div class="pager">
        <p class="note" id="repo-status" role="status"></p>
        <button type="button" id="prev" aria-controls="repos">上一页</button>
        <button type="button" id="next" aria-controls="repos">下一页</button>
    </div>
</section>
<section class="panel section" aria-labelledby="proof-heading">
    <h2 id="proof-heading">逐条核对</h2>
    <p class="note" id="proof-count"></p>
    <div class="scroll tall" tabindex="0">
        <table aria-labelledby="proof-heading">
          <thead><tr><th>UTC 日期与提交</th><th>仓库</th><th>依据</th><th>工具</th><th>署名行或作者</th></tr></thead>
          <tbody id="proof"></tbody>
        </table>
    </div>
</section>
<section class="panel section" aria-labelledby="method-heading">
    <h2 id="method-heading">数据与口径</h2>
    <ul class="downloads">
        <li><a href="personal_repo_year.csv">本人有署名的仓库与年份 CSV</a></li>
        <li><a href="personal_commits.csv">本人提交明细 CSV</a></li>
        <li><a href="annual.csv">年度汇总 CSV</a></li>
        <li><a href="repo_year.csv">仓库 × 年份 CSV</a></li>
        <li><a href="tools.csv">工具统计 CSV</a></li>
        <li><a href="coverage.csv">仓库覆盖 CSV</a></li>
        <li><a href="evidence.csv">逐条署名证据 CSV</a></li>
    </ul>
    <details open>
        <summary>范围与计数</summary>
        <ul class="note">
            <li>采集范围包括账号下可访问的公开、私有、归档和 fork 仓库。扫描 GitHub 分支和标签可达的历史。覆盖表列出空仓库及读取失败的仓库。</li>
            <li>年份按 Git committer 时间的 UTC 年份归类，包含合并提交。本人视图通过 Git 主要作者的邮箱识别，未能关联的邮箱可能遗漏。</li>
            <li>「AI 署名」按提交统计，包含 AI 共著、明确说明提交内容由 AI 生成或协助编写、以及 AI 主作者。声明可只针对一个文档或一组文件。各类署名可重叠。</li>
            <li>共著包含格式明确的正文署名行。Git 在末尾解析到的标准尾注另列。审核、签核、会话链接或仅负责提交的 AI 身份均单独记录。仅有工具名、分支名或标题标签不计入。</li>
            <li>年度汇总按提交 SHA 跨仓库去重。仓库明细保留提交在每个仓库的出现，fork 的历史可能包含上游提交。</li>
            <li>署名率衡量明确署名在提交中的可见比例。没有署名的 AI 辅助使用无法从这些记录识别。</li>
        </ul>
    </details>
</section>
</main>
<script type="application/json" id="report-data">%%REPORT_DATA%%</script>
<script>
"use strict";
const el = id => document.getElementById(id);
const data = JSON.parse(el("report-data").textContent);
const showNumber = new Intl.NumberFormat("zh-CN").format;
const showRate = new Intl.NumberFormat("zh-CN", {
    style: "percent", maximumFractionDigits: 2, minimumFractionDigits: 2
}).format;
const rate = (signed, total) => total ? showRate(signed / total) : "—";
const countFields = ["commits", "signed", "coauthor", "declaration", "author", "review"];
const visibilityNames = {public: "公开", private: "私有", internal: "内部"};
const scopeNames = {owned: "个人名下", organization: "组织", collaborator: "协作"};
const pageSize = 30;
let page = 0;
let visibleRows = [];

function describe(row, text, className, heading = false) {
    const cell = document.createElement(heading ? "th" : "td");
    if (heading) cell.scope = "row";
    if (className) cell.className = className;
    cell.textContent = text;
    row.append(cell);
    return cell;
}

function showEmpty(body, columns, text) {
    const row = body.insertRow();
    const cell = describe(row, text, "note");
    cell.colSpan = columns;
}

function bar(parent, value, maximum) {
    const track = document.createElement("div");
    track.className = "track";
    track.setAttribute("aria-hidden", "true");
    const stroke = document.createElement("div");
    stroke.className = "bar";
    stroke.style.width = (maximum ? 100 * value / maximum : 0) + "%";
    track.append(stroke);
    parent.append(track);
}

function selectedScope() {
    return el("scope").value;
}

function includesRepo(row) {
    return selectedScope() === "affiliated" || row.scope === "owned";
}

function number(row, key) {
    if (el("attribution").value === "personal") {
        return row[key === "commits" ? "personal" : "personal_" + key];
    }
    return row[key];
}

function currentYear(row) {
    return !el("year").value || row.year === el("year").value;
}

function years() {
    const select = el("year");
    const before = select.value;
    select.length = 1;
    const available = [...new Set(data.annual
        .filter(row => row.scope === selectedScope() && number(row, "commits")).map(row => row.year))]
        .sort((a, b) => Number(b) - Number(a));
    for (const year of available) {
        select.add(new Option(year, year));
    }
    select.value = available.includes(before) ? before : "";
}

function summary() {
    const all = data.annual.filter(row => row.scope === selectedScope() && number(row, "commits"))
        .sort((a, b) => Number(b.year) - Number(a.year));
    const totals = {signed: 0, coauthor: 0, commits: 0, strict_coauthor:0, any_ai:0};
    for (const row of all.filter(currentYear)) {
        for (const key of Object.keys(totals)) totals[key] += number(row, key);
    }
    for (const [key, value] of Object.entries(totals)) {
        if (el("total-" + key)) el("total-" + key).textContent = showNumber(value);
    }
    el("total-rate").textContent = rate(totals.signed, totals.commits);
    const repos = new Set(data.repo_year.filter(r => includesRepo(r) && currentYear(r) && number(r,"signed")).map(r => r.repo));
    el("context").textContent = "有编写署名的仓库共 " + showNumber(repos.size) + " 个。Git 在提交尾部确认了 "
        + showNumber(totals.strict_coauthor) + " 条标准 AI 共著记录。另有 " + showNumber(totals.any_ai - totals.signed)
        + " 次提交只留下了非编写类标记。仓库和年度汇总采用不同的去重范围。";
    const body = el("annual");
    body.replaceChildren();
    const maximum = Math.max(0, ...all.map(row => number(row, "signed")));
    for (const item of all) {
        const signed = number(item, "signed");
        const commits = number(item, "commits");
        const row = body.insertRow();
        if (item.year === el("year").value) row.classList.add("selected");
        describe(row, item.year, "count", true);
        describe(row, showNumber(signed), "count");
        describe(row, showNumber(number(item, "coauthor")), "count");
        describe(row, showNumber(number(item, "declaration")), "count");
        describe(row, showNumber(commits), "count");
        describe(row, rate(signed, commits), "count");
        bar(describe(row, "", "barcell"), signed, maximum);
    }
    if (!all.length) showEmpty(body, 7, "该范围内没有年度数据。");
}

function tools() {
    const totals = new Map();
    for (const row of data.tools) {
        if (row.scope !== selectedScope() || !currentYear(row)) continue;
        const total = totals.get(row.tool) || {signed: 0, coauthor: 0};
        total.signed += number(row, "signed");
        total.coauthor += number(row, "coauthor");
        totals.set(row.tool, total);
    }
    const ranked = [...totals].filter(([, total]) => total.signed > 0)
        .sort((a, b) => b[1].signed - a[1].signed || a[0].localeCompare(b[0]));
    el("tool-note").textContent = (el("year").value || "全部年份")
        + " · 按带署名的提交排序，同一提交可归属多个工具。";
    const list = el("tools");
    list.replaceChildren();
    el("tools-empty").hidden = ranked.length > 0;
    const maximum = ranked.length ? ranked[0][1].signed : 0;
    for (const [tool, total] of ranked) {
        const item = document.createElement("li");
        const headline = document.createElement("div");
        headline.className = "tool";
        const name = document.createElement("span");
        name.textContent = tool;
        const count = document.createElement("strong");
        count.textContent = showNumber(total.signed) + " 笔";
        headline.append(name, count);
        item.append(headline);
        bar(item, total.signed, maximum);
        const detail = document.createElement("span");
        detail.className = "note";
        detail.textContent = "其中 Co-authored-by " + showNumber(total.coauthor) + " 笔";
        item.append(detail);
        list.append(item);
    }
}

function filterRepos() {
    const covered = data.coverage.filter(includesRepo);
    const present = covered.filter(row => row.status === "ok").length;
    const empty = covered.filter(row => row.status === "empty").length;
    const unknown = covered.length - present - empty;
    el("coverage").textContent = "扫描清单 " + showNumber(covered.length) + " 个仓库"
        + " · 已读取 " + showNumber(present) + " 个 · 空仓库 " + showNumber(empty)
        + " 个 · 未完整读取 " + showNumber(unknown) + " 个";
    const grouped = new Map();
    for (const row of data.repo_year) {
        if (!includesRepo(row) || !currentYear(row) || !number(row, "commits")) continue;
        if (!grouped.has(row.repo)) {
            grouped.set(row.repo, {
                repo: row.repo, scope: row.scope, visibility: row.visibility, fork: row.fork,
                ...Object.fromEntries(countFields.map(field => [field, 0]))
            });
        }
        const group = grouped.get(row.repo);
        for (const field of countFields) group[field] += number(row, field);
    }
    const needle = el("search").value.trim().toLowerCase();
    const visibility = el("visibility").value;
    visibleRows = [...grouped.values()].filter(row =>
        row.repo.toLowerCase().includes(needle)
        && (!visibility || row.visibility === visibility)
        && (!el("positives").checked || row.signed > 0)
    ).sort((a, b) => b.signed - a.signed || b.commits - a.commits || a.repo.localeCompare(b.repo));
    page = 0;
    paginate();
    const matches = data.evidence.filter(r => includesRepo(r) && currentYear(r)
        && (el("attribution").value === "all" || r.personal)
        && r.repo.toLowerCase().includes(needle) && (!visibility || r.visibility === visibility)
        && (!el("positives").checked || r.signed)).reverse();
    const body = el("proof");
    body.replaceChildren();
    const kinds = {author:"主作者", declaration:"生成声明", review:"审核", signoff:"签核",
        committer:"提交者", session:"会话链接", coauthor:"共著尾注"};
    el("proof-count").textContent = "按上方筛选条件找到 " + showNumber(new Set(matches.map(r => r.sha)).size)
        + " 次独立提交，" + showNumber(matches.length) + " 条依据。同一提交可以有多个署名或存在于多个仓库。";
    for (const entry of matches) {
        const row = body.insertRow();
        const date = describe(row, entry.date_utc.slice(0,10), "stamp", true);
        date.append(document.createElement("br"),entry.sha.slice(0,12));
        date.title = entry.sha;
        describe(row, entry.repo, "repo");
        describe(row, entry.kind === "coauthor" && entry.git_trailer === "0" ? "正文共著" : kinds[entry.kind], "");
        describe(row, entry.tool, "");
        describe(row, entry.evidence, "proof");
    }
    if (!matches.length) showEmpty(body, 5, "该范围内没有署名记录。");
}

function paginate() {
    const body = el("repos");
    body.replaceChildren();
    const start = page * pageSize;
    const stop = Math.min(start + pageSize, visibleRows.length);
    for (const item of visibleRows.slice(start, stop)) {
        const row = body.insertRow();
        const cell = describe(row, "", "repo", true);
        const name = document.createElement("span");
        name.className = "name";
        name.textContent = item.repo;
        const meta = document.createElement("span");
        meta.className = "meta";
        meta.textContent = [visibilityNames[item.visibility] || item.visibility,
            scopeNames[item.scope] || item.scope, item.fork === "1" ? "fork" : ""]
            .filter(Boolean).join(" · ");
        cell.append(name, meta);
        for (const field of ["signed", "coauthor", "declaration", "author", "review", "commits"]) {
            describe(row, showNumber(item[field]), "count");
        }
        describe(row, rate(item.signed, item.commits), "count");
    }
    if (!visibleRows.length) showEmpty(body, 8, "没有符合当前筛选条件的仓库。");
    el("repo-status").textContent = visibleRows.length
        ? showNumber(start + 1) + "–" + showNumber(stop) + " / " + showNumber(visibleRows.length) + " 个仓库"
        : "0 个仓库";
    el("prev").disabled = page === 0;
    el("next").disabled = stop === visibleRows.length;
}

function refresh() {
    summary();
    tools();
    filterRepos();
}

for (const id of ["scope", "attribution"]) el(id).addEventListener("change", () => {years(); refresh();});
el("year").addEventListener("change", refresh);
for (const id of ["visibility", "positives"]) el(id).addEventListener("change", filterRepos);
el("search").addEventListener("input", filterRepos);
el("prev").addEventListener("click", () => {page--; paginate();});
el("next").addEventListener("click", () => {page++; paginate();});
years();
refresh();
</script>
</body>
</html>
"""
