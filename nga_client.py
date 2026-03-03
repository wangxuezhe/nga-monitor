"""
NGA 论坛数据获取与解析模块
使用 NGA 的 lite JSON API: /read.php?tid={tid}&page={page}&lite=js
"""

import re
import time
import json
import logging
import requests
import json_repair
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

NGA_BASE_URL = "https://bbs.nga.cn"
API_URL = f"{NGA_BASE_URL}/read.php"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": NGA_BASE_URL,
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "X-Requested-With": "XMLHttpRequest",
}


@dataclass
class Reply:
    pid: str
    tid: str
    uid: str
    username: str
    content: str
    timestamp: int
    page: int
    floor: int

    @property
    def url(self) -> str:
        return f"{NGA_BASE_URL}/read.php?tid={self.tid}&pid={self.pid}#post_{self.pid}"

    @property
    def short_content(self) -> str:
        return self.content[:200] + ("..." if len(self.content) > 200 else "")


def clean_ubb(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r'\[img\].*?\[/img\]', '[图片]', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'\[quote\].*?\[/quote\]', '[引用]', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'\[/?\w+[^\]]*\]', '', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


class NGAClient:
    def __init__(self, cookie: str, timeout: int = 15):
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self.session.headers["Cookie"] = cookie
        self.timeout = timeout

    def _request(self, tid: str, page: int) -> Optional[dict]:
        params = {"tid": tid, "page": page, "lite": "js"}
        try:
            resp = self.session.get(API_URL, params=params, timeout=self.timeout)
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or "gbk"
            text = resp.text
            match = re.search(r'window\.script_muti_get_var_store\s*=\s*(\{.*\})', text, re.DOTALL)
            json_str = match.group(1) if match else text
            try:
                return json.loads(json_str, strict=False)
            except json.JSONDecodeError:
                # NGA 回复内容中可能含未转义字符导致 JSON 畸形，尝试修复后解析
                return json_repair.loads(json_str)
        except requests.RequestException as e:
            logger.error(f"请求帖子 {tid} 第 {page} 页失败: {e}")
            return None
        except Exception as e:
            logger.error(f"解析帖子 {tid} 第 {page} 页失败: {e}")
            return None

    def _parse_replies(self, data: dict, tid: str, page: int) -> list[Reply]:
        replies = []
        try:
            posts = data.get("data", {}).get("__R", {})
            users = data.get("data", {}).get("__U", {})
            if not posts:
                return replies
            for key, post in posts.items():
                if not isinstance(post, dict):
                    continue
                pid = str(post.get("pid", ""))
                uid = str(post.get("authorid", ""))
                username = uid
                if uid in users:
                    username = users[uid].get("username", uid)
                raw = post.get("content", "")
                content = clean_ubb(str(raw) if raw is not None else "")
                timestamp = int(post.get("postdatetimestamp", 0))
                floor = int(post.get("lou", 0))
                if pid and pid != "0":
                    replies.append(Reply(
                        pid=pid, tid=tid, uid=uid, username=username,
                        content=content, timestamp=timestamp, page=page, floor=floor,
                    ))
        except Exception as e:
            logger.error(f"解析回复数据时出错: {e}", exc_info=True)
        return replies

    def _calc_total_pages(self, topic_data: dict) -> int:
        t_info = topic_data.get("__T", {})
        total_reply = int(t_info.get("replies", 0))
        page_size = int(topic_data.get("__R__ROWS_PAGE", 20))
        return max(1, -(-total_reply // page_size))

    def fetch_replies_from_page(self, tid: str, page: int) -> tuple[list[Reply], int]:
        data = self._request(tid, page)
        if not data:
            return [], 1
        topic_data = data.get("data", {})
        total_pages = self._calc_total_pages(topic_data)
        replies = self._parse_replies(data, tid, page)
        return replies, total_pages

    def get_topic_info(self, tid: str) -> dict:
        data = self._request(tid, 1)
        if not data:
            return {}
        topic_data = data.get("data", {})
        t_info = topic_data.get("__T", {})
        subject = t_info.get("subject", f"帖子 {tid}")
        total_reply = int(t_info.get("replies", 0))
        total_pages = self._calc_total_pages(topic_data)
        return {"title": subject, "total_reply": total_reply, "total_pages": total_pages}

    def _find_start_page(self, tid: str, last_pid: str, total_pages: int) -> int:
        """
        二分查找 last_pid 所在页，从该页开始往后扫即可。
        策略：找到最小的 page，使得该页最大 pid >= last_pid。
        """
        lo, hi = 1, total_pages
        while lo < hi:
            mid = (lo + hi) // 2
            replies, _ = self.fetch_replies_from_page(tid, mid)
            if not replies:
                # 请求失败，保守地往前找
                hi = mid
                continue
            page_max_pid = max(int(r.pid) for r in replies)
            if page_max_pid < int(last_pid):
                # last_pid 在更后面的页
                lo = mid + 1
            else:
                hi = mid
            time.sleep(0.5)
        return lo

    def get_new_replies(
        self,
        tid: str,
        watch_uids: list[str],
        last_pid: Optional[str] = None,
    ) -> list[Reply]:
        """
        获取帖子中目标用户的新回复。
        使用二分法定位 last_pid 所在页，然后从该页顺序往后扫，
        只收集 pid > last_pid 的目标用户回复。
        """
        watch_uids_set = set(str(uid) for uid in watch_uids)
        _, total_pages = self.fetch_replies_from_page(tid, 1)

        new_replies: list[Reply] = []

        if not last_pid:
            # 没有 last_pid，直接扫最后一页
            start_page = total_pages
        else:
            # 二分找到起始页
            start_page = self._find_start_page(tid, last_pid, total_pages)

        logger.debug(f"从第 {start_page}/{total_pages} 页开始扫描新回复")

        # 从 start_page 顺序扫到最后一页
        for page in range(start_page, total_pages + 1):
            replies, _ = self.fetch_replies_from_page(tid, page)
            for reply in replies:
                if last_pid and int(reply.pid) <= int(last_pid):
                    continue  # 跳过已处理的
                if reply.uid in watch_uids_set:
                    new_replies.append(reply)
            if page < total_pages:
                time.sleep(0.5)

        new_replies.sort(key=lambda r: (r.timestamp, int(r.pid)))
        return new_replies

    def get_latest_pid(self, tid: str) -> Optional[str]:
        """获取帖子当前最新的 pid，用于首次初始化"""
        _, total_pages = self.fetch_replies_from_page(tid, 1)
        replies, _ = self.fetch_replies_from_page(tid, total_pages)
        if not replies:
            return None
        return str(max(int(r.pid) for r in replies))
