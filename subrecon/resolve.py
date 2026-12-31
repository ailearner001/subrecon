"""存活探测：DNS 解析、泛解析识别与可选的 HTTP 探测。"""
from __future__ import annotations

import random
import socket
import string
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Dict, Iterable, Optional, Set, Tuple

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_ALPHABET = string.ascii_lowercase + string.digits


def resolve_ips(host: str) -> Set[str]:
    """解析主机的全部 A/AAAA 记录，失败返回空集合。"""
    ips: Set[str] = set()
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return ips
    for info in infos:
        sockaddr = info[4]
        if sockaddr and sockaddr[0]:
            ips.add(sockaddr[0])
    return ips


def _random_label(length: int = 12) -> str:
    return "".join(random.choice(_ALPHABET) for _ in range(length))


def detect_wildcard(domain: str, samples: int = 2) -> Set[str]:
    """解析随机子域，返回泛解析 IP 集合（不存在泛解析时返回空集）。"""
    wildcard_ips: Set[str] = set()
    for _ in range(samples):
        wildcard_ips |= resolve_ips(f"{_random_label()}.{domain}")
    return wildcard_ips


@dataclass
class ResolvedHost:
    host: str
    ips: Set[str] = field(default_factory=set)
    alive: bool = False
    wildcard: bool = False
    http_status: Optional[int] = None
    scheme: Optional[str] = None


def probe_http(host: str, timeout: float) -> Tuple[Optional[int], Optional[str]]:
    """依次尝试 https 与 http，返回 (状态码, 协议)，都失败返回 (None, None)。"""
    for scheme in ("https", "http"):
        try:
            resp = requests.get(
                f"{scheme}://{host}",
                timeout=(timeout, timeout),
                verify=False,
                allow_redirects=False,
                stream=True,
            )
            status = resp.status_code
            resp.close()
            return status, scheme
        except requests.RequestException:
            continue
    return None, None


def resolve_hosts(
    hosts: Iterable[str],
    threads: int = 50,
    http: bool = False,
    timeout: float = 5.0,
    wildcard_ips: Optional[Set[str]] = None,
) -> Dict[str, ResolvedHost]:
    """并发解析一批主机；wildcard_ips 来自 detect_wildcard()。"""
    wildcard_ips = wildcard_ips or set()

    def worker(host: str) -> ResolvedHost:
        ips = resolve_ips(host)
        alive = bool(ips)
        wildcard = alive and ips.issubset(wildcard_ips)
        status, scheme = None, None
        if http and alive and not wildcard:
            status, scheme = probe_http(host, timeout)
        return ResolvedHost(
            host=host,
            ips=ips,
            alive=alive,
            wildcard=wildcard,
            http_status=status,
            scheme=scheme,
        )

    results: Dict[str, ResolvedHost] = {}
    with ThreadPoolExecutor(max_workers=max(1, threads)) as pool:
        futures = {pool.submit(worker, h): h for h in hosts}
        for fut in as_completed(futures):
            r = fut.result()
            results[r.host] = r
    return results
