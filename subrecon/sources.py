"""数据源实现：每个函数只负责从一个免费公开源拉取候选主机名。

所有函数签名一致：``(domain: str, timeout: float, session: requests.Session) -> set[str]``。
返回结果不要求清洗或去重，由 aggregator 统一处理。
"""
from __future__ import annotations

import re
from typing import Set

import requests

DEFAULT_HEADERS = {
    "User-Agent": "subrecon/1.0 (passive subdomain aggregator)",
    "Accept": "application/json, text/plain, */*",
}

_HOST_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z]{2,63}$"
)


def clean_host(value: str) -> str:
    """归一化主机名：去通配符、协议、端口、路径、首尾空白并转小写。非法值返回空串。"""
    value = value.strip().lower()
    if not value:
        return ""
    value = value.split("://")[-1]
    value = value.split("/")[0].split("?")[0]
    if value.count(":") == 1:
        value = value.rsplit(":", 1)[0]
    value = value.lstrip("*.").rstrip(".")
    if not _HOST_RE.match(value):
        return ""
    return value


def in_scope(host: str, domain: str) -> bool:
    """判断主机是否属于该根域名（含根域名本身）。"""
    return host == domain or host.endswith("." + domain)


def fetch_crtsh(domain: str, timeout: float, session: requests.Session) -> Set[str]:
    """证书透明度日志（crt.sh），免费、无需密钥。"""
    resp = session.get(
        "https://crt.sh/",
        params={"q": f"%.{domain}", "output": "json"},
        timeout=timeout,
    )
    resp.raise_for_status()
    out: Set[str] = set()
    for entry in resp.json():
        for name in str(entry.get("name_value", "")).splitlines():
            if name.strip():
                out.add(name)
    return out


def fetch_certspotter(domain: str, timeout: float, session: requests.Session) -> Set[str]:
    """CertSpotter 证书透明度 API，免费、无需密钥（有速率限制）。"""
    resp = session.get(
        "https://api.certspotter.com/v1/issuances",
        params={"domain": domain, "include_subdomains": "true", "expand": "dns_names"},
        timeout=timeout,
    )
    resp.raise_for_status()
    out: Set[str] = set()
    for item in resp.json():
        for name in item.get("dns_names") or []:
            out.add(name)
    return out


def fetch_hackertarget(domain: str, timeout: float, session: requests.Session) -> Set[str]:
    """HackerTarget hostsearch，免费、无需密钥（每日额度有限）。"""
    resp = session.get(
        "https://api.hackertarget.com/hostsearch/",
        params={"q": domain},
        timeout=timeout,
    )
    resp.raise_for_status()
    out: Set[str] = set()
    for line in resp.text.splitlines():
        line = line.strip()
        if not line or line.lower().startswith(("error", "api count exceeded")):
            continue
        out.add(line.split(",")[0])
    return out


def fetch_urlscan(domain: str, timeout: float, session: requests.Session) -> Set[str]:
    """urlscan.io 搜索 API，免费、无需密钥（匿名有速率限制）。"""
    resp = session.get(
        "https://urlscan.io/api/v1/search/",
        params={"q": f"domain:{domain}", "size": "1000"},
        timeout=timeout,
    )
    resp.raise_for_status()
    out: Set[str] = set()
    for item in resp.json().get("results") or []:
        page = item.get("page") or {}
        host = page.get("domain") or (item.get("task") or {}).get("domain")
        if host:
            out.add(host)
    return out


def fetch_rapiddns(domain: str, timeout: float, session: requests.Session) -> Set[str]:
    """RapidDNS 子域名页面（HTML 解析），免费、无需密钥。"""
    resp = session.get(
        f"https://rapiddns.io/subdomain/{domain}",
        params={"full": "1"},
        timeout=timeout,
    )
    resp.raise_for_status()
    return set(re.findall(r'<th scope="row[^>]*>\d+</th>\s*<td>([^<]+)</td>', resp.text))


# 数据源注册表：CLI 里的 --sources 取值即来自这里。
SOURCES: dict = {
    "crtsh": fetch_crtsh,
    "certspotter": fetch_certspotter,
    "hackertarget": fetch_hackertarget,
    "rapiddns": fetch_rapiddns,
    "urlscan": fetch_urlscan,
}

# crt.sh 通常较慢，给它 2 倍超时余量；其余源使用全局 timeout。
TIMEOUT_FACTORS = {"crtsh": 2.0}
