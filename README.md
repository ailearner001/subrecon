# subrecon

> 被动子域名聚合器：并发查询多个免费公开数据源，统一清洗、去重，并可选做存活探测。

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.10+-blue.svg)

## 它解决什么问题

做资产收集时，单个被动数据源经常覆盖不全，手工逐个查询又很费时间。`subrecon` 把多个**免费、无需 API Key** 的数据源聚合到一次运行里：

- 并发查询多个源，单源失败不影响整体
- 统一归一化（去通配符、去端口/路径、转小写）并严格按根域名过滤
- 可选 DNS 存活探测，自动识别泛解析（wildcard DNS）
- 可选 HTTP/HTTPS 探测
- 输出 `txt` / `json` / `csv`，`txt` 干净可直接管道给 httpx 等工具

## 数据源

| 名称 | 说明 | 密钥 |
|---|---|---|
| `crtsh` | crt.sh 证书透明度日志 | 不需要 |
| `certspotter` | CertSpotter 证书透明度 API | 不需要 |
| `hackertarget` | HackerTarget hostsearch | 不需要（有每日额度） |
| `rapiddns` | RapidDNS 子域名页面（HTML 解析） | 不需要 |
| `urlscan` | urlscan.io 搜索 API | 不需要（匿名有限速） |

> 数据源本身存在速率限制，偶尔返回 5xx 或被限流属正常现象，工具会自动跳过并在进度里标出 ERROR。

## 安装

```bash
git clone https://github.com/<你的用户名>/subrecon.git
cd subrecon
pip install -r requirements.txt
# 以可编辑方式安装，获得 subrecon 命令
pip install -e .
```

不想安装也可以直接以模块方式运行：

```bash
python -m subrecon example.com
```

## 用法

```text
subrecon DOMAIN [选项]
```

| 参数 | 说明 |
|---|---|
| `DOMAIN` | 根域名，例如 `example.com` |
| `-s, --sources` | 逗号分隔的数据源（默认全部） |
| `--timeout` | 单个数据源请求超时秒数（默认 30；crt.sh 自动 ×2） |
| `--no-resolve` | 跳过 DNS 存活探测 |
| `--http` | 同时做 HTTP/HTTPS 探测（自动开启存活探测） |
| `--http-timeout` | HTTP 探测超时秒数（默认 5） |
| `-t, --threads` | DNS 解析线程数（默认 50） |
| `-o, --output` | 输出文件路径 |
| `-f, --format` | 输出格式：`txt` / `json` / `csv`（默认 `txt`） |
| `--no-color` | 关闭终端彩色输出 |
| `-q, --quiet` | 只输出主机名，不打印进度 |

### 常用示例

```bash
# 全量采集 + DNS 存活探测
python -m subrecon example.com

# 只关心被动结果，不做解析（最快）
python -m subrecon example.com --no-resolve

# 指定数据源 + HTTP 探测
python -m subrecon example.com -s crtsh,rapiddns,urlscan --http

# 导出 JSON / CSV（带 IP、存活、泛解析、HTTP 状态等字段）
python -m subrecon example.com -f json -o out.json
python -m subrecon example.com -f csv -o out.csv --http

# 干净输出，方便接下一步工具
python -m subrecon example.com -q | httpx -silent
```

## 输出示例

```text
[*] domain  : example.com
[*] sources : crtsh, certspotter, hackertarget, rapiddns, urlscan
    - certspotter  ERROR HTTPError: 503 Server Error: Service Unavailable ...
    - crtsh        ERROR HTTPError: 502 Server Error: Bad Gateway ...
    - hackertarget 1 host(s)
    - rapiddns     3 host(s)
    - urlscan      2 host(s)
[*] passive : 3 unique host(s)
[*] resolved: 2 alive, 0 wildcard, 1 unresolved

20mail2.example.com   [rapiddns]  unresolved
example.com           [rapiddns,urlscan]  104.20.23.154,172.66.147.243
www.example.com       [hackertarget,rapiddns,urlscan]  104.20.23.154,172.66.147.243
```

JSON 条目结构（做存活探测后）：

```json
{
  "host": "www.example.com",
  "sources": ["hackertarget", "rapiddns", "urlscan"],
  "ips": ["104.20.23.154"],
  "alive": true,
  "wildcard": false,
  "http_status": 200,
  "scheme": "https"
}
```

## 工作原理

```
sources (并发) ──▶ 归一化 clean_host ──▶ 范围过滤 in_scope ──▶ 去重合并
                                                      │
                                                      ▼
        detect_wildcard ──▶ resolve_hosts ──▶ (可选) probe_http ──▶ 输出 txt/json/csv
```

## 开发与测试

```bash
# 无需 pytest 的单元测试
python -m unittest discover -s tests -t . -v
```

## Roadmap

- [ ] 增加更多免费数据源（如 DNSDumpster、PassiveTotal 等）
- [ ] 支持多域名批量输入
- [ ] 输出 Markdown / 表格报告
- [ ] GitHub Actions CI（lint + 测试）

## 免责声明

本工具仅调用公开的被动数据接口，面向**已授权的资产**或自己的域名使用。请遵守目标站点与各数据源的服务条款，不对未授权资产进行扫描。

## License

MIT © 2026 subrecon contributors
