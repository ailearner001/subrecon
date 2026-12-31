"""subrecon 命令行入口。"""
from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .aggregator import aggregate
from .output import as_csv, as_json, as_txt
from .resolve import detect_wildcard, resolve_hosts
from .sources import SOURCES

RESET = "\033[0m"
COLORS = {"green": "32", "yellow": "33", "red": "31", "cyan": "36", "dim": "2"}


def _c(text: str, color: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"\033[{COLORS[color]}m{text}{RESET}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="subrecon",
        description="被动子域名聚合器：并发查询多个免费公开数据源，统一清洗、去重并做可选存活探测。",
    )
    parser.add_argument("domain", help="根域名，例如 example.com")
    parser.add_argument(
        "-s",
        "--sources",
        default="",
        help="逗号分隔的数据源（默认全部）：" + ", ".join(SOURCES),
    )
    parser.add_argument(
        "--timeout", type=float, default=30.0, help="单个数据源请求超时秒数（默认 30）"
    )
    parser.add_argument("--no-resolve", action="store_true", help="跳过 DNS 存活探测")
    parser.add_argument(
        "--http",
        action="store_true",
        help="同时做 HTTP/HTTPS 探测（会自动开启存活探测）",
    )
    parser.add_argument(
        "--http-timeout", type=float, default=5.0, help="HTTP 探测超时秒数（默认 5）"
    )
    parser.add_argument(
        "-t", "--threads", type=int, default=50, help="DNS 解析线程数（默认 50）"
    )
    parser.add_argument("-o", "--output", default="", help="结果输出文件路径")
    parser.add_argument(
        "-f",
        "--format",
        choices=["txt", "json", "csv"],
        default="txt",
        help="输出文件格式（默认 txt）",
    )
    parser.add_argument("--no-color", action="store_true", help="关闭终端彩色输出")
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="只输出主机名，不打印进度"
    )
    parser.add_argument(
        "-V", "--version", action="version", version=f"%(prog)s {__version__}"
    )
    return parser


def _write_output(args, agg, resolved) -> None:
    if args.format == "txt":
        content = as_txt(agg)
    elif args.format == "json":
        content = as_json(agg, resolved)
    else:
        content = as_csv(agg, resolved)
    out_dir = os.path.dirname(os.path.abspath(args.output))
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    with open(args.output, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    names = [n.strip() for n in args.sources.split(",") if n.strip()] or list(SOURCES)
    unknown = [n for n in names if n not in SOURCES]
    if unknown:
        parser.error(
            f"未知数据源: {', '.join(unknown)}（可选: {', '.join(SOURCES)}）"
        )

    quiet = args.quiet
    color = (not args.no_color) and (not quiet) and sys.stdout.isatty()

    agg = aggregate(args.domain, sources=names, timeout=args.timeout)

    if not quiet:
        print(f"[*] domain  : {agg.domain}")
        print(f"[*] sources : {', '.join(names)}")
        for r in agg.source_results:
            if r.error:
                print(
                    f"    - {r.name:<12} "
                    + _c(f"ERROR {r.error}", "red", color)
                )
            else:
                print(f"    - {r.name:<12} {len(r.hosts)} host(s)")
        print(f"[*] passive : {len(agg.hosts)} unique host(s)")

    if not agg.hosts:
        if args.output:
            _write_output(args, agg, None)
            if not quiet:
                print(f"\n[*] saved: {args.output} ({args.format})")
        if not quiet:
            print("[-] 没有采集到任何子域名。")
        return 0

    do_resolve = (not args.no_resolve) or args.http
    resolved = None
    if do_resolve:
        wildcard_ips = detect_wildcard(agg.domain)
        if wildcard_ips and not quiet:
            print(f"[!] wildcard DNS: {', '.join(sorted(wildcard_ips))}")
        resolved = resolve_hosts(
            sorted(agg.hosts),
            threads=args.threads,
            http=args.http,
            timeout=args.http_timeout,
            wildcard_ips=wildcard_ips,
        )
        if not quiet:
            alive = sum(
                1 for r in resolved.values() if r.alive and not r.wildcard
            )
            wild = sum(1 for r in resolved.values() if r.wildcard)
            dead = sum(1 for r in resolved.values() if not r.alive)
            print(
                f"[*] resolved: {alive} alive, {wild} wildcard, {dead} unresolved"
            )

    if not quiet:
        print()
        for host in sorted(agg.hosts):
            srcs = ",".join(sorted(agg.hosts[host]))
            line = f"{host:<42} [{srcs}]"
            r = resolved.get(host) if resolved else None
            if r is not None:
                if r.wildcard:
                    line += "  " + _c("wildcard", "yellow", color)
                elif r.alive:
                    line += "  " + ",".join(sorted(r.ips))
                    if args.http and r.http_status is not None:
                        line += "  " + _c(
                            f"{r.scheme}:{r.http_status}", "green", color
                        )
                else:
                    line += "  " + _c("unresolved", "red", color)
            print(line)
    else:
        for host in sorted(agg.hosts):
            print(host)

    if args.output:
        _write_output(args, agg, resolved)
        if not quiet:
            print(f"\n[*] saved: {args.output} ({args.format})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
