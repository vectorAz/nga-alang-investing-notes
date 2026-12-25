# 原文备份格式与维护

`references/originals/` 是随 skill 一同提交到 GitHub 的原文备份。它覆盖当前已收录记录，并不表示已穷尽这些用户的全站回复。

- `users/<UID>/<YYYY-MM>.jsonl`：UTF-8，每行一个完整 JSON 记录，同月内按发帖时间、PID 排序；保留原记录全部字段，仅去掉会随合并顺序变化的 `filtered_ordinal`。
- `manifest.json`：格式版本、用户记录数、时间范围、分片路径、字节数和 SHA-256 校验值。
- `coverage.json`：抓取时间、覆盖范围与已知缺口；不把不同时间抓取的作者说成同一次完整刷新。
- `revisions.jsonl`：原文发生变化时保留此前的完整记录及正文校验值；没有正文变更时不生成此文件。

主键为 `record_key`，普通回复为 `post:<TID>:<PID>:<UID>`；首楼 PID 为 0，不能只用 PID 去重。Excel 等历史导入保留其已有主键。历史汇总表导入的记录使用 `excel:<UID>:<yyyymmddHHMM>:<正文哈希前 12 位>`，`pid` 为空、`source` 为 `excel-archive`、`import_batch` 标注批次与工作表名，因此与站点抓取记录不会互相覆盖。

正文使用 `raw_bbcode`，此字段为了兼容旧版保留原名。`raw_format=html` 表示保存的是 HTML 页面内提取的正文片段；其他既有记录通常为 BBCode。不得把 HTML 片段声称为站点原始 BBCode。`plain_text` 仅用于检索与便于阅读，引用核对以原文字段及原帖链接为准。引用中的他人发言不是当前作者的独立观点。`source_lou` 是作者分页位置，不是全帖楼层。

## 检索与读取原文

```sh
python scripts/search_posts.py --uid 67142257 --limit 10
python scripts/search_posts.py --tid 47288722 --pid 885930013 --raw
python scripts/search_posts.py --uid 67142257 --since 2026-10-27 --json --limit 100
```

检索默认直接读取此备份；只有旧版本尚未建立备份时才回退到 `references/full-posts.jsonl`。

## 增量维护

正常运行 `update_thread.py` 后会自动把合并结果写入本备份：已有记录不会因本次未返回而消失；同一主键更新正文时保留旧版本。也可手工导入额外 JSONL：

```sh
python scripts/archive_store.py --import-jsonl references/full-posts.jsonl
python scripts/archive_store.py
python scripts/archive_store.py --export /path/to/all-posts.jsonl
```

无参数运行校验全部分片；`--export` 输出一份按时间排序、可迁移到其他工具的完整 JSONL。导入采用输入记录覆盖同主键旧记录，原文字段逐字保留，不再次做编码修复或摘要改写。重复导入相同数据不会增加记录或修改分片。

新同步先以本备份恢复已知记录，再合并本机来源文件。`full-posts.jsonl`、Markdown 和 TSV 仍可作为本地派生视图；未更新这些派生文件的 GitHub 副本不能替代此备份。原始分页缓存不入库。发布更新时提交 `originals/`、脚本和技能说明，不提交登录 Cookie、环境文件或本机绝对路径。

## 历史 Excel 导入

早期发言只存在于人工整理的汇总表里（两列：发帖时间、回复内容），没有 PID。用 `scripts/import_excel_archive.py` 并入：

```sh
python scripts/import_excel_archive.py --workbook "路径.xlsx" --dry-run
python scripts/import_excel_archive.py --workbook "路径.xlsx" --batch 20260926
```

主题号按工作表内引用块出现最多的 tid 推断；已在归档中的行按“同用户 + 同时间 + 正文相等或包含”跳过，开帖被旧日期重复收录时按正文相似度 ≥ 0.9 跳过。导入批次、工作表归属和去重结果登记在 `excel-import-meta.json`，下载来源表本身不入库。

## 发言总表 CSV 导入

人工整理的 `狼大发言总表_2016-2026.csv` 是七列表（时间、年份、主类、楼层、字数、来源、正文）。正文只保留阿狼本人文字、引用块已剥离；`NGA` 来源的行带楼层号，但整张表没有 PID。用 `scripts/import_wolf_summary_csv.py` 并入：

```sh
python scripts/import_wolf_summary_csv.py --csv "路径/狼大发言总表_2016-2026.csv" --dry-run
python scripts/import_wolf_summary_csv.py --csv "路径/狼大发言总表_2016-2026.csv" --batch 20261214
```

去重顺序：先按「同作者 + 同分钟」比对归档，正文去掉引用块后相等或互相包含即视为同一帖；再按全表正文完全相同兜底；最后按主题首楼相似度 ≥ 0.9 拦截被旧日期重复收录的开帖。新记录沿用 `excel:` 主键，`source=excel-archive`，并额外写入 `import_sheet`（表的来源列，如 `xlsx:2025`、`NGA`）、`thread_floor`（楼层）和 `topic_class`（主类），`import_workbook` 记 CSV 文件名。

主题号按日期区间推断：2016-2017 → 8869728、2020-12～2021 → 24900465、2022 → 30081858、2025 → 43098323、2026-01-01～07-22 → 45974302、2026-07-23～07-31 15:10 → 47207407、之后 → 47288722。导入统计写入 `originals/wolf-summary-import.json`，CSV 原件不入库。

这些记录没有 PID，引用时只能给 TID、楼层和日期，不能当作站点 PID 使用。日后站点同步取回同一帖时会另生成 `post:` 记录，需要精确 PID 时以站点记录为准，用 `source=excel-archive` 可以筛出仅存在于汇总表的行。若站点同步先补回了同一批帖，直接重跑本脚本即可：它按同分钟同正文把已被站点记录覆盖的行判为重复，只补站点仍缺的部分。已经入库的 Excel 影子行在站点记录回补后要清掉（同分钟同正文、相似度 ≥ 0.9 即视为同一帖），删后重建 manifest；只有站点确实不再返回的行才继续保留。2026-12-25 的同步里，68 条 Excel 行（含 11-12 上午与 12-04 的 7 条）全部被带 PID 的站点记录取代并清除。
