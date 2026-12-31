"""结果格式化：txt / json / csv。txt 输出纯净主机列表，便于管道给其他工具。"""
from __future__ import annotations

import csv
import io
import json
from typing import Dict, Optional

from .aggregator import AggregatedResult
from .resolve import ResolvedHost


def as_txt(agg: AggregatedResult) -> str:
    return "".join(f"{host}\n" for host in sorted(agg.hosts))


def as_json(
    agg: AggregatedResult,
    resolved: Optional[Dict[str, ResolvedHost]] = None,
) -> str:
    items = []
    for host in sorted(agg.hosts):
        item = {"host": host, "sources": sorted(agg.hosts[host])}
        r = (resolved or {}).get(host)
        if r is not None:
            item.update(
                {
                    "ips": sorted(r.ips),
                    "alive": r.alive,
                    "wildcard": r.wildcard,
                    "http_status": r.http_status,
                    "scheme": r.scheme,
                }
            )
        items.append(item)
    return json.dumps(items, ensure_ascii=False, indent=2) + "\n"


_CSV_HEADER = ["host", "sources", "ips", "alive", "wildcard", "http_status", "scheme"]


def as_csv(
    agg: AggregatedResult,
    resolved: Optional[Dict[str, ResolvedHost]] = None,
) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(_CSV_HEADER)
    for host in sorted(agg.hosts):
        row = [host, ",".join(sorted(agg.hosts[host])), "", "", "", "", ""]
        r = (resolved or {}).get(host)
        if r is not None:
            row[2] = ",".join(sorted(r.ips))
            row[3] = "true" if r.alive else "false"
            row[4] = "true" if r.wildcard else "false"
            row[5] = "" if r.http_status is None else str(r.http_status)
            row[6] = r.scheme or ""
        writer.writerow(row)
    return buf.getvalue()
