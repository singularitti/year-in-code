"""Document a complete history snapshot and seal the source and data manifest."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
from attribution_history import read, save


SOURCES=('attribution_history.py','attribution_scan.py','ai_signatures.py',
         'attribution_totals.py','attribution_report.py','attribution_archive.py')


def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def document(d):
    out=d/'outputs'
    src=d/'inputs/source'
    root=Path(__file__).resolve().parent
    for f in SOURCES:
        if (root/f).resolve() != (src/f).resolve():
            shutil.copyfile(root/f,src/f)
    coverage=read(out/'coverage.csv')
    annual=read(out/'annual.csv')
    histories=Counter(r['status'] for r in coverage)
    scope=Counter(r['scope'] for r in coverage)
    v=Counter(r['visibility'] for r in coverage)
    dates=sorted(r['captured_utc'] for r in coverage)
    verified=read(d/'inputs/linked_identities.csv') if (d/'inputs/linked_identities.csv').exists() else []
    def sumfield(field):
        return sum(int(r[field]) for r in annual if r['scope']=='affiliated')
    def sumrepo(field):
        return sum(int(r[field] or '0') for r in coverage)
    assert sumrepo('commits')==sum(int(r['commits']) for r in read(out/'repo_year.csv'))
    assert sumfield('signed')==len({r['sha'] for r in read(out/'attributed_commits.csv') if r['signed']=='1'})
    assert sumfield('personal_signed')==len({r['sha'] for r in read(out/'personal_commits.csv') if r['personal']=='1' and r['signed']=='1'})
    info=d/'inputs/provenance.csv'
    if not info.exists():
        version=subprocess.run(['git','rev-parse','--short','HEAD'],cwd=root,capture_output=True,text=True)
        created=datetime.fromtimestamp(d.stat().st_birthtime,timezone.utc).strftime('%FT%TZ')
        save(info,['parameter','value'],[{'parameter':k,'value':v} for k,v in [
            ('created_utc',created),('base_commit',version.stdout.strip() if not version.returncode else 'see source'),
            ('Python',sys.version.split()[0]),('git',subprocess.check_output(['git','--version'],text=True).strip()),
            ('workers',5),('filter','tree:0'),('heads','refs/heads/*'),('tags','refs/tags/*'),
            ('year','committer UTC'),('merges','include')]])
    provenance={r['parameter']:r['value'] for r in read(info)}
    doc=f"""# AI 署名与提交历史

本次运行创建于 {provenance['created_utc']}。目的是核对提交里明确可见的 AI 署名，按提交年份、仓库、工具和作者范围统计。全部数据仅供本机账户使用。

本次从 GitHub 实时读取仓库元数据和 Git 历史。仓库逐个获取，缓存的记录时间为 {dates[0]} 至 {dates[-1]}。不同仓库的快照并非同一瞬间。原始项目基准为 {provenance['base_commit']}，本次脚本来自工作区，精确版本保存在 inputs/source。

## 范围

- 按仓库 ID 合并 GitHub REST 与 GraphQL 的本人、组织成员、协作者清单，同时交叉检查私有仓库。名下 {scope['owned']} 个，组织 {scope['organization']} 个，协作 {scope['collaborator']} 个。公开 {v['public']} 个，私有 {v['private']} 个，内部 {v['internal']} 个。已读取 {histories['ok']} 个，空仓库 {histories['empty']} 个，读取失败 {histories['failed']} 个。
- 使用 Git 的 tree:0 过滤器获取所有当前可见分支及标签可达的提交，含合并、归档和 fork。共 {sumrepo('branches'):,} 个分支、{sumrepo('tags'):,} 个标签。未包含已删除且无引用的历史、仅存于 PR 内部引用的提交、只在本地的提交、无权访问的仓库或仅曾向其贡献的其他项目。未检出源文件。
- 每个仓库的记录数核对 Git rev-list。仓库内有 {sumrepo('commits'):,} 条记录，跨仓库按 SHA 去重后为 {sumfield('commits'):,} 次提交。全体作者有 {sumfield('signed'):,} 次编写署名。本人主作者有 {sumfield('personal_signed'):,} / {sumfield('personal'):,} 次。
- 年份使用 Git committer 的 UTC 年份。个人视图依据 Git 主作者邮箱，最初匹配本地 Git 配置、GitHub 公开或可验证邮箱和两种账号 noreply 格式。另查验了 {len(verified)} 个候选地址各自一条历史提交的 GitHub 主作者关联，{sum(r['match']=='1' for r in verified)} 个确认与当前账号关联。姓名相同不作为确认依据。旧地址、未关联或错误填写的地址仍有遗漏风险。

## 输入和缓存

- inputs/repositories.csv 是仓库清单，inputs/progress.csv 是逐仓库检查点，inputs/provenance.csv 保存采集参数及环境。inputs/history 内每个仓库的 .refs 记录分支和标签，.csv.gz 保存 Git SHA、提交和作者时间、合并标记、原始主作者匹配、作者和提交者身份及完整消息。原始数据可能含敏感内容，请勿分享。
- inputs/detections.csv 保留逐行命中。candidates.csv 保存未确认的线索，其中包含普通人名、厂商域名和仅有工具标签的提交，不能直接计入。coauthors.csv 为命中提交的共同作者地址摘要。identity.csv、identities_to_verify.csv 和 linked_identities.csv 保存匹配凭据的摘要和查询结论。未保存访问令牌。
- build 仅用于 Git 临时目录、清单中间结果和本次运行日志。每个仓库的 Git 临时目录在提取后自动清理。若含 pre-extension.csv，则初次获取之后补充了提交者身份，覆盖前已逐仓库核对引用与原有字段一致。

## 输出

- outputs/report.html 是可离线搜索的中文报告。切换仓库与作者范围后，年度图显示所有有记录年份。年份筛选作用于汇总、工具、仓库和证据。搜索与可见性筛选作用于仓库和证据。
- annual.csv 区分 owned（个人名下）与 affiliated（全部），两组各自按 SHA 去重，不能相加。repo_year.csv 仅列有提交的仓库年份，coverage.csv 包含所有仓库及读取状态。personal_repo_year.csv 筛出涉及本人且有署名或标记的年份和仓库。
- tools.csv 对同一工具和 SHA 计一次，工具间可能重叠。attributed_commits.csv 按仓库和 SHA 列出全部 AI 相关署名及独立标记，personal_commits.csv 保留本人主作者或明确共同署名的子集。evidence.csv 逐条列出依据，邮箱和 URL 已遮盖。
- commits 为提交数。coauthor 含明确的共著行，strict_coauthor 由 Git interpret-trailers 确认位于标准尾注。declaration 为显式生成或协助声明，可能仅涉及文档或部分文件。author 为可识别的 AI 主作者。signed 是这三类编写署名的并集，每次提交最多计一次。review、signoff、session、committer 分别表示审核、签核、会话链接及 Git 提交者，独立列出。any_ai 为含这些附加标记在内的并集。
- personal 及 personal_ 开头的字段只算本人为主作者的提交。personal_coauthor 表示本人提交中 AI 作为共同作者的次数。signed_with_viewer_as_coauthor 单列本人仅为共同作者的编写署名提交。署名率不能衡量实际的 AI 使用比例或生成行数。
- outputs/checksums.csv 保存数据、代码和主要产物的 SHA-256。仅有构建日志、系统隐藏文件及校验清单自身不在清单内。

## 重用

在运行目录内执行以下命令。前两条仅使用本地缓存，第一条可在识别规则更新后执行。第二条重建汇总、报告及校验清单。第三条仅在需要重新核对 GitHub 作者身份时使用，执行后再次运行第二条。

```sh
python3 -B inputs/source/attribution_scan.py .
python3 -B inputs/source/attribution_totals.py .
python3 -B inputs/source/attribution_scan.py . --reuse --resolve
```

原始采集入口为 python3 -B inputs/source/attribution_history.py --workers 5，默认新建运行，参数 --resume 指向未完成的运行时只补齐缺失或失败仓库。身份核验和报告生成分别使用 attribution_scan.py 加 --resolve 和 attribution_totals.py。请保留原始快照以便比较。
"""
    (d/'README.md').write_text(doc,encoding='utf8')
    paths=[d/'README.md',*sorted((d/'inputs').rglob('*')),*sorted(out.glob('*'))]
    manifest=out/'checksums.csv'
    save(manifest,['file','bytes','sha256'],
         ({'file':str(p.relative_to(d)),'bytes':p.stat().st_size,'sha256':checksum(p)}
          for p in paths if p.is_file() and not p.name.startswith('.') and p!=manifest))
