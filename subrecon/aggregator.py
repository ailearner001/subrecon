"""并发调度所有数据源，并完成统一清洗、范围过滤与去重。"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

import requests

from .sources import DEFAULT_HEADERS, SOURCES, TIMEOUT_FACTORS, clean_host, in_scope


@dataclass
class SourceResult:
    name: str
    hosts: Set[str] = field(default_factory=set)
    error: Optional[str] = None


@dataclass
class AggregatedResult:
    domain: str
    hosts: Dict[str, Set[str]]  # host -> 贡献该主机的数据源集合
    source_results: List[SourceResult]


def run_source(name: str, domain: str, timeout: float) -> SourceResult:
    """执行单个数据源；任何异常都被捕获并记录，不影响其他源。"""
    func = SOURCES[name]
    try:
        source_timeout = timeout * TIMEOUT_FACTORS.get(name, 1.0)
        with requests.Session() as session:
            session.headers.update(DEFAULT_HEADERS)
            raw = func(domain, source_timeout, session)
        hosts: Set[str] = set()
        for value in raw or ():
            host = clean_host(str(value))
            if host and in_scope(host, domain):
                hosts.add(host)
        return SourceResult(name=name, hosts=hosts)
    except Exception as exc:  # noqa: BLE001 - 单源失败必须隔离
        return SourceResult(name=name, error=f"{type(exc).__name__}: {exc}")


def aggregate(
    domain: str,
    sources: Optional[List[str]] = None,
    timeout: float = 30.0,
    max_workers: Optional[int] = None,
) -> AggregatedResult:
    """并发查询所有数据源，返回去重后的主机及其来源。"""
    domain = clean_host(domain)
    if not domain:
        raise ValueError(f"invalid domain: {domain!r}")
    names = list(sources) if sources else list(SOURCES)
    workers = max_workers or min(max(len(names), 1), 8)
    results: List[SourceResult] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_source, n, domain, timeout): n for n in names}
        for fut in as_completed(futures):
            results.append(fut.result())
    results.sort(key=lambda r: r.name)
    host_sources: Dict[str, Set[str]] = {}
    for r in results:
        for host in r.hosts:
            host_sources.setdefault(host, set()).add(r.name)
    return AggregatedResult(domain=domain, hosts=host_sources, source_results=results)
