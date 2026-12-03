#!/usr/bin/env python3
"""扫描本机 git 仓库，按作者过滤提交，产出工作日志素材。

配置：复制 config.example.json 为 config.json 并改成你自己的（config.json 已被 .gitignore 忽略）

用法：
  python3 scan_git.py --collect                  # 重新发现仓库，写入 repos.json
  python3 scan_git.py --since 2026-11-30         # 输出当天（我提交的）提交汇总
  python3 scan_git.py --since 2026-11-30 --push  # 写入 Work Log 站点（密码从环境变量 WORKLOG_PASSWORD 读）
  python3 scan_git.py --backfill --months 12     # 回溯历史提交，按日写入站点
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPOS_FILE = os.path.join(BASE_DIR, 'repos.json')
CONFIG_FILE = os.path.join(BASE_DIR, 'config.json')

# Cloudflare 会拦 Python 默认 UA，所以固定带浏览器 UA
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0 Safari/537.36')


def load_config():
    """读取 config.json；缺失时用环境变量兜底。"""
    cfg = {
        'authors': [],
        'roots': [],
        'sites': [],
    }
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding='utf-8') as f:
            cfg.update(json.load(f))
    if not cfg['authors']:
        env = os.environ.get('WORKLOG_AUTHORS', '')
        cfg['authors'] = [a.strip() for a in env.split(',') if a.strip()]
    if not cfg['roots']:
        env = os.environ.get('WORKLOG_ROOTS', '')
        cfg['roots'] = [r.strip() for r in env.split(':') if r.strip()]
    if not cfg['sites']:
        env = os.environ.get('WORKLOG_SITE', '')
        cfg['sites'] = [env] if env else []
    return cfg


CFG = load_config()
# 认定为「我」的作者标识（email 或 name，忽略大小写，包含即算）
AUTHORS = CFG['authors']
# 扫描根目录
ROOTS = CFG['roots']
# 站点地址（可填多个，按顺序尝试，前一个失败自动回落）
WORKLOG_BASES = CFG['sites']
SKIP_DIRS = {'node_modules', '.venv', 'venv', 'dist', '__pycache__', 'vendor', '.wrangler'}


def run(cmd, cwd, timeout=20):
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return out.stdout.strip() if out.returncode == 0 else ''
    except Exception:
        return ''


def is_mine(email, name):
    e = (email or '').lower()
    n = (name or '').lower()
    return any(a in e or a in n for a in AUTHORS)


def find_repos():
    repos = []
    for root in ROOTS:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            if '.git' in dirnames or '.git' in filenames:
                repos.append(dirpath)
                dirnames[:] = []  # 不进入仓库内部再找子仓库
    return repos


def clean_remote(url):
    """去掉 remote URL 里的用户名/口令（GitLab token 等）。"""
    if not url:
        return ''
    return re.sub(r'(https?://)[^@/]+@', r'\1', url)


def repo_info(path):
    info = {
        'path': path,
        'name': os.path.basename(path),
        'remote': clean_remote(run(['git', 'remote', 'get-url', 'origin'], path)),
        'branch': run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], path),
        'head_author': '',
        'last_commit': '',
    }
    last = run(['git', 'log', '-1', '--pretty=%an <%ae>|%ad', '--date=iso'], path)
    if '|' in last:
        info['head_author'], info['last_commit'] = last.split('|', 1)
    return info


def collect():
    paths = sorted(set(find_repos()))
    repos = [repo_info(p) for p in paths]
    data = {
        'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M'),
        'authors': AUTHORS,
        'roots': ROOTS,
        'repos': repos,
    }
    with open(REPOS_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f'扫描到 {len(repos)} 个仓库 -> {REPOS_FILE}')
    for r in repos[:80]:
        print(f"  {r['name']:<28} {r['branch']:<12} {r['remote'][:60]}")
    return data


def my_commits(path, since, until):
    """我提交的记录，带短/长 hash（代码版本号）与分支。"""
    fmt = '%h|%H|%an|%ae|%ad|%s'
    out = run(['git', 'log', f'--since={since}', f'--until={until}', f'--pretty={fmt}',
               '--date=format:%H:%M'], path)
    rows = []
    for line in out.splitlines():
        parts = line.split('|', 5)
        if len(parts) < 6:
            continue
        h, hf, an, ae, ad, subject = parts
        if is_mine(ae, an):
            rows.append({'hash': h, 'full': hf, 'author': an, 'email': ae,
                         'time': ad, 'subject': subject})
    return rows


def my_commits_by_date(path, since):
    """回溯历史：按日期分组我提交的记录（hash 为代码版本号）。"""
    fmt = '%h|%H|%an|%ae|%ad|%s'
    out = run(['git', 'log', f'--since={since}', f'--pretty={fmt}',
               '--date=format:%Y-%m-%d|%H:%M'], path, timeout=120)
    rows = []
    for line in out.splitlines():
        parts = line.split('|', 6)
        if len(parts) < 7:
            continue
        h, hf, an, ae, day, hm, subject = parts
        if is_mine(ae, an):
            rows.append({'hash': h, 'full': hf, 'date': day, 'time': hm,
                         'author': an, 'email': ae, 'subject': subject})
    return rows


def newest_mtime(path):
    if os.path.isfile(path):
        return os.path.getmtime(path)
    newest = 0
    for root, dirs, files in os.walk(path):
        for f in files:
            try:
                newest = max(newest, os.path.getmtime(os.path.join(root, f)))
            except OSError:
                pass
    return newest


def dirty(path, since_ts):
    """仓库里未提交、且今天动过的文件。"""
    out = run(['git', 'status', '--porcelain'], path)
    rows = []
    for line in out.splitlines():
        if not line.strip():
            continue
        rel = line[3:].strip()
        if ' -> ' in rel:
            rel = rel.split(' -> ')[-1]
        rel = rel.strip('"')
        if not rel:
            continue
        try:
            if newest_mtime(os.path.join(path, rel)) >= since_ts:
                rows.append(rel)
        except OSError:
            continue
    return rows


def scan(since):
    with open(REPOS_FILE, encoding='utf-8') as f:
        data = json.load(f)
    day = datetime.strptime(since, '%Y-%m-%d')
    since_ts = day.timestamp()
    until = (day + timedelta(days=1)).strftime('%Y-%m-%d')
    result, dirty_list = [], []
    for r in data['repos']:
        commits = my_commits(r['path'], since, until)
        if commits:
            result.append({'repo': r['name'], 'path': r['path'], 'remote': r['remote'],
                           'branch': r['branch'], 'commits': commits})
        changed = dirty(r['path'], since_ts)
        if changed:
            dirty_list.append({'repo': r['name'], 'branch': r['branch'], 'files': changed[:12],
                               'count': len(changed)})
    return result, dirty_list


def to_markdown(since, result, dirty_list=None):
    lines = [f'# Git 提交汇总 · {since}', '']
    if result:
        total = sum(len(x['commits']) for x in result)
        lines.append(f'共 {len(result)} 个仓库、{total} 次提交。')
        lines.append('')
        for item in result:
            repo = item['repo']
            last = item['commits'][0]['hash'] if item['commits'] else ''
            lines.append(f"## {repo}（{item['branch']}）")
            if last:
                lines.append(f'版本：`{last}`')
            if item['remote']:
                lines.append(f"远端：{item['remote']}")
            lines.append('')
            for c in item['commits']:
                lines.append(f"- {c['time']} · `{c['hash']}` · {c['subject']}")
            lines.append('')
    else:
        lines.append('当天没有我的提交。')
        lines.append('')

    if dirty_list:
        lines.append('## 未提交的改动')
        lines.append('')
        for d in dirty_list:
            lines.append(f"### {d['repo']}（{d['branch']}）· {d['count']} 个文件")
            for f in d['files']:
                lines.append(f'- {f}')
            if d['count'] > len(d['files']):
                lines.append(f'- …另有 {d["count"] - len(d["files"])} 个文件')
            lines.append('')
    return '\n'.join(lines)


def backfill_markdown(day, repos_map):
    """某一天的历史提交（含仓库与版本号）拼成 markdown。"""
    lines = [f'# Git 提交汇总（历史回溯）· {day}', '']
    total = sum(len(v) for v in repos_map.values())
    lines.append(f'共 {len(repos_map)} 个仓库、{total} 次提交。')
    lines.append('')
    for repo in sorted(repos_map):
        commits = sorted(repos_map[repo], key=lambda c: c['time'])
        lines.append(f'## {repo} · {len(commits)} 次')
        lines.append(f"最新版本：`{commits[-1]['hash']}`")
        lines.append('')
        for c in commits:
            lines.append(f"- {c['time']} · `{c['hash']}` · {c['subject']}")
        lines.append('')
    return '\n'.join(lines)


def api_session(password):
    """登录站点，返回 (base, call)；call 复用同一 cookie。"""
    cookies = {}

    def call(base, path, body=None, method=None):
        req = urllib.request.Request(base + path,
                                     data=(json.dumps(body, ensure_ascii=False).encode() if body else None),
                                     headers={'Content-Type': 'application/json; charset=utf-8',
                                              'User-Agent': UA,
                                              **({'Cookie': '; '.join(f'{k}={v}' for k, v in cookies.items())} if cookies else {})},
                                     method=method or ('POST' if body else 'GET'))
        with urllib.request.urlopen(req, timeout=30) as resp:
            for c in resp.headers.get_all('Set-Cookie') or []:
                pair = c.split(';')[0]
                if '=' in pair:
                    k, v = pair.split('=', 1)
                    cookies[k] = v
            return resp.status, resp.read().decode()

    for candidate in WORKLOG_BASES:
        try:
            if call(candidate, '/api/login', {'password': password})[0] == 200:
                print('login 200', candidate)
                return candidate, call
        except Exception as e:
            print(f'  {candidate} 不可用：{e}')
    print('写入失败：所有站点地址都不可用')
    return None, None


def existing_entries(call, base, month):
    """拉取某月已有条目，返回 {date: [title, ...]}。"""
    try:
        status, raw = call(base, f'/api/entries?month={month}')
        data = json.loads(raw)
        out = {}
        for x in data.get('items', []):
            out.setdefault(x['work_date'], []).append(x.get('title', ''))
        return out
    except Exception as e:
        print(f'  读取已有条目失败（{month}）：{e}')
        return {}


def push(since, markdown, password):
    base, call = api_session(password)
    if not base:
        return False
    n = sum(1 for l in markdown.splitlines() if l.startswith('- '))
    repos = markdown.count('\n## ') if markdown.startswith('# ') else 0
    body = {
        'date': since,
        'title': f'Git 提交汇总（{repos} 个仓库 / {n} 条改动）',
        'content': markdown,
        'project': 'Git 提交',
        'tags': '自动扫描,Git',
    }
    print(call(base, '/api/entries', body))
    return True


def backfill(password, months=12, dry_run=False):
    """回溯历史提交：按日期分组，仓库 + 版本号，逐日写入站点（已存在的跳过）。"""
    with open(REPOS_FILE, encoding='utf-8') as f:
        data = json.load(f)
    since = (datetime.now() - timedelta(days=30 * months)).strftime('%Y-%m-%d')
    by_date = {}
    for r in data['repos']:
        for c in my_commits_by_date(r['path'], since):
            by_date.setdefault(c['date'], {}).setdefault(r['name'], []).append(c)

    if not by_date:
        print(f'{since} 之后没有我的历史提交')
        return
    total = sum(len(v) for d in by_date.values() for v in d.values())
    print(f'{since} 起共 {len(by_date)} 天、{total} 次提交，涉及 '
          f'{len({r for d in by_date.values() for r in d})} 个仓库')

    os.makedirs(os.path.join(BASE_DIR, 'out', 'history'), exist_ok=True)
    docs = {}
    for day in sorted(by_date):
        md = backfill_markdown(day, by_date[day])
        docs[day] = md
        p = os.path.join(BASE_DIR, 'out', 'history', f'{day}.md')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(md)

    if dry_run:
        print('dry-run：只生成 md，不写站点')
        return

    base, call = api_session(password)
    if not base:
        return
    cache = {}
    created = skipped = 0
    for day in sorted(docs):
        month = day[:7]
        if month not in cache:
            cache[month] = existing_entries(call, base, month)
        titles = cache[month].get(day, [])
        if any('Git 提交汇总' in t for t in titles):
            skipped += 1
            continue
        repos_map = by_date[day]
        n = sum(len(v) for v in repos_map.values())
        body = {
            'date': day,
            'title': f'Git 提交汇总（{len(repos_map)} 个仓库 / {n} 次提交）',
            'content': docs[day],
            'project': 'Git 提交',
            'tags': '历史回溯,Git',
        }
        status, raw = call(base, '/api/entries', body)
        print(day, status, raw)
        if status == 201:
            created += 1
            cache[month].setdefault(day, []).append('Git 提交汇总')
    print(f'写入 {created} 天，跳过 {skipped} 天（已存在）')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--collect', action='store_true', help='重新发现仓库并写 repos.json')
    ap.add_argument('--since', help='统计日期 YYYY-MM-DD')
    ap.add_argument('--until', help='结束日期（可选）')
    ap.add_argument('--push', action='store_true', help='写入 worklog 站点')
    ap.add_argument('--md-out', help='把 markdown 写到文件')
    ap.add_argument('--backfill', action='store_true', help='回溯历史提交，按日写入站点')
    ap.add_argument('--months', type=int, default=12, help='回溯月数，默认 12')
    ap.add_argument('--dry-run', action='store_true', help='只产出 md，不写站点')
    args = ap.parse_args()

    if args.collect:
        collect()
        return
    if args.backfill:
        password = os.environ.get('WORKLOG_PASSWORD')
        if args.dry_run:
            backfill(None, args.months, dry_run=True)
        else:
            if not password:
                sys.exit('需要设置环境变量 WORKLOG_PASSWORD')
            backfill(password, args.months)
        return
    if not args.since:
        ap.print_help()
        return

    result, dirty_list = scan(args.since)
    md = to_markdown(args.since, result, dirty_list)
    print(md)
    if args.md_out:
        with open(args.md_out, 'w', encoding='utf-8') as f:
            f.write(md)
    if args.push:
        password = os.environ.get('WORKLOG_PASSWORD')
        if not password:
            sys.exit('需要设置环境变量 WORKLOG_PASSWORD')
        push(args.since, md, password)


if __name__ == '__main__':
    main()
