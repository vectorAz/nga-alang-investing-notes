#!/usr/bin/env python3
"""Import the 2016-2026 狼大发言总表 CSV into references/originals/.

The summary table carries ``时间, 年份, 主类, 楼层, 字数, 来源, 正文``.  Its ``来源``
column tells where a row came from (``xlsx:2016-2017`` … or ``NGA`` for rows
lifted from the live thread), ``楼层`` is the thread floor for ``NGA`` rows and
``主类`` is an optional topic tag.  Nothing in the table carries a PID, so rows
land in the archive with the same ``excel:<uid>:<yyyymmddHHMM>:<hash12>`` key
scheme used by ``import_excel_archive.py`` and can never overwrite a scraped
``post:<tid>:<pid>:<uid>`` record.

Most of the table duplicates what the archive already holds, therefore rows are
matched against existing records before import:

* same author + same post minute, and the CSV body equals, contains, or is
  contained in the existing body after quote blocks are stripped (the archive
  keeps the quoted context, the summary table only keeps 阿狼's own words);
* same author + identical body anywhere in the archive;
* same thread opener as an existing OP record (similarity >= 0.9), because the
  table repeats openers under an older date.

Usage:
    python scripts/import_wolf_summary_csv.py --csv "path/狼大发言总表_2016-2026.csv" --dry-run
    python scripts/import_wolf_summary_csv.py --csv "path/狼大发言总表_2016-2026.csv" --batch 20261214
"""
from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import io
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from archive_store import load_archive, verify_archive, write_archive  # noqa: E402
from import_excel_archive import AUTHOR_NAMES, THREAD_TITLES, norm, to_plain, tracking_role  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ORIGINALS = ROOT / "references" / "originals"
SHANGHAI = timezone(timedelta(hours=8))
DEFAULT_UID = 150058
META_PATH = ORIGINALS / "wolf-summary-import.json"

TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
INNER_QUOTE_RE = re.compile(r"\[quote[^\]]*\](?:(?!\[quote).)*?\[/quote\]", re.S | re.I)
# "Reply to [tid=...]Topic[/tid] Post by [uid=...]name[/uid] (2016-01-02 20:45)" -> header only
HEADER_RE = re.compile(r"^(?:reply to .*?post by \S+ )?\(\d{4}-\d{2}-\d{2} \d{2}:\d{2}\)", re.I)

# 时间 → 主题。区间左闭右开；主帖在 2026-07-31 15:10 换版。
TID_RANGES = [
    (datetime(2015, 1, 1, tzinfo=SHANGHAI), datetime(2018, 1, 1, tzinfo=SHANGHAI), 8869728),
    (datetime(2020, 12, 31, tzinfo=SHANGHAI), datetime(2022, 1, 1, tzinfo=SHANGHAI), 24900465),
    (datetime(2022, 1, 1, tzinfo=SHANGHAI), datetime(2023, 1, 1, tzinfo=SHANGHAI), 30081858),
    (datetime(2025, 1, 1, tzinfo=SHANGHAI), datetime(2026, 1, 1, tzinfo=SHANGHAI), 43098323),
    (datetime(2026, 1, 1, tzinfo=SHANGHAI), datetime(2026, 7, 23, tzinfo=SHANGHAI), 45974302),
    (datetime(2026, 7, 23, tzinfo=SHANGHAI), datetime(2026, 7, 31, 15, 10, tzinfo=SHANGHAI), 47207407),
    (datetime(2026, 7, 31, 15, 10, tzinfo=SHANGHAI), datetime(2030, 1, 1, tzinfo=SHANGHAI), 47288722),
]


def comparable(text: str) -> str:
    """Body without quote blocks, comparable with the summary table's own words."""
    value = text or ""
    previous = None
    while previous != value:
        previous = value
        value = INNER_QUOTE_RE.sub("", value)
    return norm(value)


def tid_for(moment: datetime) -> int:
    for start, end, tid in TID_RANGES:
        if start <= moment < end:
            return tid
    return 0


def read_rows(path: Path) -> list[dict]:
    with io.open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = {"时间", "正文"} - set(reader.fieldnames or [])
        if missing:
            raise SystemExit(f"CSV 缺少列: {', '.join(sorted(missing))}")
        rows = []
        for raw in reader:
            stamp = (raw.get("时间") or "").strip()
            body = raw.get("正文") or ""
            if not TIME_RE.match(stamp) or not body.strip():
                continue
            rows.append(
                {
                    "time": stamp,
                    "body": body,
                    "source": (raw.get("来源") or "").strip(),
                    "floor": (raw.get("楼层") or "").strip(),
                    "topic_class": (raw.get("主类") or "").strip(),
                    "year": (raw.get("年份") or "").strip(),
                }
            )
    return rows


def build_record(row: dict, uid: int, tid: int, batch: str, csv_name: str) -> dict:
    stamp = row["time"]
    moment = datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=SHANGHAI)
    compact = stamp.replace("-", "").replace(" ", "").replace(":", "")
    digest = hashlib.sha1(norm(row["body"]).encode("utf-8")).hexdigest()[:12]
    floor = int(row["floor"]) if row["floor"].isdigit() else None
    record = {
        "record_key": f"excel:{uid}:{compact}:{digest}",
        "record_kind": "post",
        "author": AUTHOR_NAMES.get(uid, str(uid)),
        "authorid": uid,
        "pid": None,
        "tid": tid,
        "postdate": stamp,
        "postdatetimestamp": int(moment.timestamp()),
        "subject": "",
        "thread_subject": THREAD_TITLES.get(tid, f"历史主题 tid={tid}" if tid else "历史主题（未识别）"),
        "raw_bbcode": row["body"],
        "raw_format": "bbcode",
        "plain_text": to_plain(row["body"]),
        "content_length": len(row["body"]),
        "source": "excel-archive",
        "source_url": f"https://bbs.nga.cn/read.php?tid={tid}" if tid else "",
        "source_lou": None,
        "tracking_role": tracking_role(uid, tid),
        "score": 0,
        "alterinfo": "",
        "comments": [],
        "hotreply": [],
        "images": [],
        "attachments": [],
        "links": [],
        "import_batch": batch,
        "import_sheet": row["source"] or "未知来源",
        "import_workbook": csv_name,
        "text_note": "发言总表 CSV 导出版本，只保留本人正文，引用块已剥离",
    }
    if floor is not None:
        record["thread_floor"] = floor
    if row["topic_class"]:
        record["topic_class"] = row["topic_class"]
    return record


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="把 2016-2026 发言总表 CSV 并入 originals")
    parser.add_argument("--csv", required=True, help="发言总表 CSV 路径")
    parser.add_argument("--uid", type=int, default=DEFAULT_UID, help="默认作者 UID（表内全部为阿狼）")
    parser.add_argument("--batch", default="", help="批次标签，默认 wolf-summary-<CSV 修改日>")
    parser.add_argument("--out", type=Path, help="待导入记录另存为 JSONL")
    parser.add_argument("--dry-run", action="store_true", help="只统计，不写入归档")
    args = parser.parse_args()

    csv_path = Path(args.csv).expanduser()
    if not csv_path.exists():
        print(f"找不到 CSV: {csv_path}", file=sys.stderr)
        return 1
    batch = args.batch or f"wolf-summary-{datetime.fromtimestamp(csv_path.stat().st_mtime, SHANGHAI):%Y%m%d}"

    rows = read_rows(csv_path)
    print(f"读取 {len(rows)} 行（已跳过时间/正文缺失行）", file=sys.stderr)

    # 1) 表内去重：同分钟同正文只留一条
    seen: set[tuple[str, str]] = set()
    unique: list[dict] = []
    internal = 0
    for row in rows:
        key = (row["time"], norm(row["body"]))
        if key in seen:
            internal += 1
            continue
        seen.add(key)
        unique.append(row)

    # 2) 与现有归档比对
    archive = load_archive(ORIGINALS) if (ORIGINALS / "manifest.json").exists() else []
    by_minute: dict[tuple[int, str], list[tuple[dict, str]]] = defaultdict(list)
    body_index: dict[tuple[int, str], dict] = {}
    op_index: dict[int, list[dict]] = defaultdict(list)
    for record in archive:
        comparable_body = comparable(record.get("raw_bbcode") or "")
        by_minute[(record["authorid"], record.get("postdate"))].append((record, comparable_body))
        if comparable_body:
            body_index.setdefault((record["authorid"], comparable_body), record)
        if record.get("pid") == 0 and record.get("record_kind") == "post":
            op_index[record.get("tid")].append(record)

    matched = 0
    matched_by_source: Counter = Counter()
    matched_op = 0
    new_records: list[dict] = []
    new_by_source: Counter = Counter()
    for row in unique:
        body = comparable(row["body"])
        moment = datetime.strptime(row["time"], "%Y-%m-%d %H:%M").replace(tzinfo=SHANGHAI)
        tid = tid_for(moment)
        duplicate = None
        for record, other in by_minute.get((args.uid, row["time"]), []):
            if not other:
                continue
            if other == body:
                duplicate = record
                break
            short, long = sorted((other, body), key=len)
            if len(short) >= 2 and short in long:
                duplicate = record
                break
        if duplicate is None:
            duplicate = body_index.get((args.uid, body))
        if duplicate is None:
            # 表内会以更早的日期重复收录主题首楼，按相似度跳过
            for candidate in op_index.get(tid, []):
                other = comparable(candidate.get("raw_bbcode") or "") or norm(candidate.get("plain_text") or "")
                if other and difflib.SequenceMatcher(None, body, other).ratio() >= 0.9:
                    duplicate = candidate
                    matched_op += 1
                    break
        if duplicate is not None:
            matched += 1
            matched_by_source[row["source"]] += 1
            continue
        new_records.append(build_record(row, args.uid, tid, batch, csv_path.name))
        new_by_source[row["source"]] += 1

    # 3) 主键兜底去重
    keys: set[str] = set()
    for record in new_records:
        base = record["record_key"]
        suffix = 1
        while record["record_key"] in keys:
            suffix += 1
            record["record_key"] = f"{base}-{suffix}"
        keys.add(record["record_key"])
    new_records.sort(key=lambda r: (r["postdate"], r["record_key"]))
    for record in new_records:
        if not record["tid"]:
            record["tid"] = tid_for(datetime.strptime(record["postdate"], "%Y-%m-%d %H:%M").replace(tzinfo=SHANGHAI))

    out_path = args.out or (ROOT / "references" / f"_wolf_summary_import_{batch}.jsonl")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        for record in new_records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")

    report = {
        "csv": csv_path.name,
        "batch": batch,
        "rows_read": len(rows),
        "internal_duplicates": internal,
        "already_in_archive": matched,
        "matched_by_source": dict(sorted(matched_by_source.items())),
        "matched_thread_opener": matched_op,
        "new_records": len(new_records),
        "new_by_source": dict(sorted(new_by_source.items())),
        "new_by_year": dict(sorted(Counter(r["postdate"][:4] for r in new_records).items())),
        "new_range": [new_records[0]["postdate"], new_records[-1]["postdate"]] if new_records else [],
        "import_jsonl": str(out_path),
        "archive_before": len(archive),
        "archive_after": len(archive) + len(new_records),
    }
    if not args.dry_run:
        write_archive(new_records, ORIGINALS)
        report["verify"] = verify_archive(ORIGINALS)
        meta = {
            "archive_before": report["archive_before"],
            "archive_after": report["archive_after"],
            "rows_read": report["rows_read"],
            "already_in_archive": report["already_in_archive"],
            "new_records": report["new_records"],
            "new_by_source": report["new_by_source"],
            "new_by_year": report["new_by_year"],
            "new_range": report["new_range"],
            "batches": {},
        }
        if META_PATH.exists():
            meta["batches"] = json.loads(META_PATH.read_text(encoding="utf-8")).get("batches", {})
        meta["batches"][batch] = {
            "csv": csv_path.name,
            "imported_at": datetime.now(SHANGHAI).isoformat(timespec="seconds"),
            "rows_read": len(rows),
            "new_records": len(new_records),
            "new_by_source": report["new_by_source"],
            "new_range": report["new_range"],
        }
        META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
