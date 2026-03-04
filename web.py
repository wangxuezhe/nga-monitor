"""
NGA Monitor Web 仪表盘
提供状态展示与最近推送记录，供外界用户访问
"""

import os
import time
from pathlib import Path

import yaml
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from storage import Storage

app = FastAPI(title="NGA 回复监控", docs_url=None, redoc_url=None)

# 数据目录：优先环境变量，否则默认 ./data
DATA_DIR = Path(os.environ.get("NGA_DATA_DIR", "data"))
CONFIG_PATH = DATA_DIR / "config.yaml"
DB_PATH = DATA_DIR / "nga_monitor.db"


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        return {"nga": {"topics": []}, "bark": {}}
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@app.get("/api/status")
def api_status():
    """监控状态 API"""
    config = load_config()
    topics_cfg = config.get("nga", {}).get("topics", [])
    storage = Storage(db_path=DB_PATH)

    topic_states = {s["tid"]: s for s in storage.get_topic_states()}
    heartbeat = storage.get_heartbeat()

    topics = []
    for t in topics_cfg:
        tid = str(t.get("tid", ""))
        state = topic_states.get(tid, {})
        topics.append({
            "tid": tid,
            "title": t.get("title", f"帖子 {tid}"),
            "watch_uids": t.get("watch_uids", []),
            "last_pid": state.get("last_pid"),
            "updated_at": state.get("updated_at"),
        })

    return {
        "topics": topics,
        "poll_interval": config.get("nga", {}).get("poll_interval", 60),
        "heartbeat": heartbeat,
        "server_time": int(time.time()),
    }


@app.get("/api/recent")
def api_recent(limit: int = 30):
    """最近推送记录 API"""
    storage = Storage(db_path=DB_PATH)
    config = load_config()
    tid_to_title = {str(t["tid"]): t.get("title", f"帖子 {t['tid']}") for t in config.get("nga", {}).get("topics", [])}

    pushes = storage.get_recent_pushes(limit=limit)
    for p in pushes:
        p["topic_title"] = tid_to_title.get(p["tid"], f"帖子 {p['tid']}")
        p["url"] = f"https://bbs.nga.cn/read.php?tid={p['tid']}&pid={p['pid']}#post_{p['pid']}"
    return {"pushes": pushes}


@app.get("/", response_class=HTMLResponse)
def index():
    """仪表盘页面"""
    return HTMLResponse(get_dashboard_html())


def get_dashboard_html() -> str:
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>NGA 回复监控</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif; margin: 0; padding: 1.5rem; background: #f5f5f5; color: #333; }
    .container { max-width: 800px; margin: 0 auto; }
    h1 { font-size: 1.5rem; margin-bottom: 0.5rem; color: #1a1a2e; }
    .subtitle { color: #666; font-size: 0.9rem; margin-bottom: 0.25rem; }
    .status-line { font-size: 0.85rem; margin-bottom: 1.25rem; }
    .status-ok { color: #1b8a3c; }
    .status-warn { color: #c27a00; }
    .card { background: #fff; border-radius: 8px; padding: 1.25rem; margin-bottom: 1rem; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
    .card h2 { font-size: 1rem; margin: 0 0 1rem 0; color: #444; border-bottom: 1px solid #eee; padding-bottom: 0.5rem; }
    .topic { padding: 0.75rem 0; border-bottom: 1px solid #f0f0f0; }
    .topic:last-child { border-bottom: none; }
    .topic-title { font-weight: 500; margin-bottom: 0.25rem; }
    .topic-meta { font-size: 0.85rem; color: #888; }
    .topic-meta a { color: #4a90d9; text-decoration: none; }
    .topic-meta a:hover { text-decoration: underline; }
    .push-item { padding: 0.6rem 0; border-bottom: 1px solid #f5f5f5; font-size: 0.9rem; }
    .push-item:last-child { border-bottom: none; }
    .push-time { color: #999; font-size: 0.8rem; margin-right: 0.5rem; }
    .push-link { color: #4a90d9; text-decoration: none; }
    .push-link:hover { text-decoration: underline; }
    .empty { color: #999; font-style: italic; }
    .badge { display: inline-block; font-size: 0.7rem; padding: 0.15rem 0.4rem; background: #e8f4fc; color: #2a7ab8; border-radius: 4px; margin-left: 0.5rem; }
    .refresh { font-size: 0.85rem; color: #666; margin-top: 1rem; }
    .btn-show { margin-left: 0.5rem; font-size: 0.8rem; padding: 0.1rem 0.4rem; border-radius: 4px; border: 1px solid #ddd; background: #fafafa; cursor: pointer; }
    .btn-show:hover { background: #f0f0f0; }
    .push-content { margin-top: 0.25rem; font-size: 0.85rem; color: #444; background: #fafafa; border-radius: 4px; padding: 0.5rem 0.75rem; white-space: pre-wrap; }
  </style>
</head>
<body>
  <div class="container">
    <h1>NGA 回复监控</h1>
    <p class="subtitle">监控指定帖子中目标用户的新回复，通过 Bark 推送到 iPhone</p>
    <p id="status-line" class="status-line">状态加载中...</p>

    <div class="card">
      <h2>监控中的帖子</h2>
      <div id="topics">加载中...</div>
    </div>

    <div class="card">
      <h2>最近推送</h2>
      <div id="recent">加载中...</div>
      <p class="refresh">每 30 秒自动刷新</p>
    </div>
  </div>

  <script>
    const NGA_BASE = 'https://bbs.nga.cn/read.php';
    function fmtTimeTs(ts) {
      if (!ts) return '-';
      const d = new Date(ts * 1000);
      return isNaN(d) ? '-' : d.toLocaleString('zh-CN');
    }
    async function load() {
      try {
        const base = (location.pathname.endsWith('/') ? location.pathname : location.pathname + '/');
        const [status, recent] = await Promise.all([
          fetch(base + 'api/status').then(r => r.json()),
          fetch(base + 'api/recent?limit=20').then(r => r.json())
        ]);

        // 监控进程状态
        const statusEl = document.getElementById('status-line');
        if (statusEl) {
          let text = '监控服务状态未知';
          let cls = 'status-line status-warn';
          const hb = status.heartbeat;
          if (hb && hb.beat_ts) {
            const now = status.server_time || Math.floor(Date.now() / 1000);
            const diff = now - hb.beat_ts;
            const threshold = (status.poll_interval || 60) * 3 + 60;
            const lastStr = fmtTimeTs(hb.beat_ts);
            if (diff <= threshold) {
              text = `监控服务：正常（最近心跳 ${lastStr}）`;
              cls = 'status-line status-ok';
            } else {
              text = `监控服务：可能已停止（最近心跳 ${lastStr}）`;
            }
          } else {
            text = '监控服务：尚未上报心跳，请确认监控进程已启动';
          }
          statusEl.textContent = text;
          statusEl.className = cls;
        }

        document.getElementById('topics').innerHTML = status.topics.length
          ? status.topics.map(t => `
            <div class="topic">
              <div class="topic-title">${escapeHtml(t.title)}</div>
              <div class="topic-meta">
                TID: <a href="${NGA_BASE}?tid=${t.tid}" target="_blank">${t.tid}</a>
                <span class="badge">监控 ${t.watch_uids.length} 人</span>
                ${t.last_pid ? ` · 最新 pid: ${t.last_pid}` : ' · 初始化中'}
              </div>
            </div>`).join('')
          : '<p class="empty">暂无监控配置</p>';
        document.getElementById('recent').innerHTML = recent.pushes.length
          ? recent.pushes.map(p => `
            <div class="push-item">
              <span class="push-time">${fmtTimeTs(p.pushed_at_ts)}</span>
              <a class="push-link" href="${p.url}" target="_blank">${escapeHtml(p.topic_title)} #${p.pid}</a>
              ${p.content ? `<button class="btn-show" data-pid="${p.pid}">查看内容</button>` : ''}
              ${p.content ? `<div class="push-content" id="content-${p.pid}" style="display:none;">${escapeHtml(p.content)}</div>` : ''}
            </div>`).join('')
          : '<p class="empty">暂无推送记录</p>';

        // 绑定“查看内容”按钮
        document.querySelectorAll('.btn-show').forEach(btn => {
          btn.addEventListener('click', () => {
            const pid = btn.getAttribute('data-pid');
            const el = document.getElementById('content-' + pid);
            if (!el) return;
            const visible = el.style.display === 'block';
            el.style.display = visible ? 'none' : 'block';
            btn.textContent = visible ? '查看内容' : '收起内容';
          });
        });
      } catch (e) {
        document.getElementById('topics').innerHTML = '<p class="empty">加载失败</p>';
        document.getElementById('recent').innerHTML = '<p class="empty">加载失败</p>';
      }
    }
    function escapeHtml(s) { return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
    load();
    setInterval(load, 30000);
  </script>
</body>
</html>"""
