#!/usr/bin/env python3
"""Сжатие рабочих файлов памяти агентов (memory-<slug>.md).

Механически, без суждений о содержании:
- файл режется на разделы по заголовкам «## »;
- остаются: преамбула, разделы без даты (правила, мандат), раздел «Улучшения»,
  датированные разделы не старше --keep-days дней;
- датированные разделы старше уезжают КАК ЕСТЬ в архив рядом:
  memory-<slug>-archive-YYYY-MM.md (дописывается, ничего не удаляется);
- в рабочем файле остаётся раздел «Архив журнала» с указателями на уехавшие
  разделы, чтобы агент знал, что они есть и где лежат.

По умолчанию — сухой прогон (только отчёт). Применение: --apply.
Безопасность: содержимое не удаляется и не переписывается, только переезжает;
полный оригинал дополнительно живёт в ночном зеркале (Drive + GitHub).
"""
import argparse
import re
import sys
from datetime import date, datetime
from pathlib import Path

DATE_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
KEEP_HEADERS = ("улучшения", "мандат", "архив журнала",
                "правило", "слово рината", "порядок", "механика")


def section_date(header: str):
    m = DATE_RE.search(header)
    if not m:
        return None
    d, mo, y = (int(x) for x in m.groups())
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def split_sections(text: str):
    lines = text.splitlines(keepends=True)
    preamble, sections, cur = [], [], None
    for ln in lines:
        if ln.startswith("## "):
            if cur is not None:
                sections.append(cur)
            cur = {"header": ln.rstrip("\n"), "body": [ln]}
        elif cur is None:
            preamble.append(ln)
        else:
            cur["body"].append(ln)
    if cur is not None:
        sections.append(cur)
    return "".join(preamble), sections


def sec_text(sec) -> str:
    return "".join(sec["body"])


def sec_size(sec) -> int:
    return len(sec_text(sec).encode("utf-8"))


def trim(path: Path, keep_days: int, cap_kb: int, apply: bool, today: date):
    text = path.read_text(encoding="utf-8")
    total = len(text.encode("utf-8"))
    preamble, sections = split_sections(text)

    keep, move = [], []
    for sec in sections:
        h = sec["header"].lower()
        d = section_date(sec["header"])
        if any(k in h for k in KEEP_HEADERS) or d is None:
            keep.append(sec)
        elif (today - d).days > keep_days:
            move.append(sec)
        else:
            keep.append(sec)

    moved_kb = sum(sec_size(s) for s in move) / 1024
    kept_kb = (total - sum(sec_size(s) for s in move)) / 1024

    report = {
        "file": path.name,
        "total_kb": round(total / 1024, 1),
        "kept_kb": round(kept_kb, 1),
        "moved_kb": round(moved_kb, 1),
        "moved_sections": [s["header"].lstrip("# ").strip() for s in move],
        "over_cap_after": kept_kb > cap_kb,
    }

    if not move or not apply:
        return report

    # Архив по месяцам самой свежей уехавшей секции — проще: по месяцу
    # самой старой уехавшей; секции одного прогона обычно одного месяца.
    months = {}
    for sec in move:
        d = section_date(sec["header"])
        key = f"{d.year:04d}-{d.month:02d}"
        months.setdefault(key, []).append(sec)

    pointers = []
    for ym, secs in sorted(months.items()):
        archive = path.with_name(path.stem + f"-archive-{ym}.md")
        chunk = ""
        if not archive.exists():
            chunk += f"# Архив журнала — {path.stem}, {ym}\n\nСюда механически уезжают датированные разделы рабочего файла памяти старше {keep_days} дней (инструмент memory_trim.py). Содержимое — как было, без правок.\n\n"
        for sec in secs:
            chunk += sec_text(sec)
            if not chunk.endswith("\n\n"):
                chunk += "\n"
        with archive.open("a", encoding="utf-8") as f:
            f.write(chunk)
        for sec in secs:
            pointers.append(f"- {sec['header'].lstrip('# ').strip()} → {archive.name}")

    # Раздел указателей: обновить существующий или добавить в конец kept-части.
    pointer_block = "## Архив журнала\n\n" + "\n".join(pointers) + "\n"
    kept_secs = [s for s in keep if "архив журнала" not in s["header"].lower()]
    old_pointer = next((s for s in keep if "архив журнала" in s["header"].lower()), None)
    if old_pointer is not None:
        old_lines = [ln for ln in old_pointer["body"][1:] if ln.startswith("- ")]
        merged = old_lines + [p + "\n" for p in pointers]
        pointer_block = "## Архив журнала\n\n" + "".join(merged)

    out = preamble + "".join(sec_text(s) for s in kept_secs) + "\n" + pointer_block
    path.write_text(out, encoding="utf-8")
    report["applied"] = True
    report["final_kb"] = round(len(out.encode("utf-8")) / 1024, 1)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+", help="memory-*.md файлы")
    ap.add_argument("--keep-days", type=int, default=1,
                    help="датированные разделы не старше N дней остаются (по умолчанию 1: сегодня + вчера)")
    ap.add_argument("--cap-kb", type=int, default=30, help="потолок рабочего файла, КБ")
    ap.add_argument("--apply", action="store_true", help="применить (без флага — сухой прогон)")
    args = ap.parse_args()
    today = datetime.now().date()
    for name in args.files:
        p = Path(name)
        if not p.exists():
            print(f"{name}: НЕТ ФАЙЛА")
            continue
        r = trim(p, args.keep_days, args.cap_kb, args.apply, today)
        mode = "ПРИМЕНЕНО" if r.get("applied") else "сухой прогон"
        print(f"{r['file']}: {r['total_kb']} КБ → останется {r['kept_kb']} КБ, "
              f"в архив {r['moved_kb']} КБ ({mode})"
              + (f", итог {r['final_kb']} КБ" if r.get("applied") else "")
              + ("  [!] всё ещё выше потолка" if r["over_cap_after"] else ""))
        for h in r["moved_sections"]:
            print(f"    → {h}")


if __name__ == "__main__":
    main()
