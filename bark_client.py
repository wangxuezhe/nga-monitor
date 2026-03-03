"""
Bark 推送客户端
文档：https://bark.day.app/
"""

import logging
import requests

logger = logging.getLogger(__name__)


class BarkClient:
    def __init__(self, server: str, key: str, sound: str = "default", icon: str = "", group: str = "NGA监控"):
        self.server = server.rstrip("/")
        self.key = key
        self.sound = sound
        self.icon = icon
        self.group = group

    def push(
        self,
        title: str,
        body: str,
        url: str = "",
        level: str = "active",   # active / timeSensitive / passive
    ) -> bool:
        """
        发送 Bark 推送通知
        
        Args:
            title: 通知标题
            body: 通知内容
            url: 点击跳转链接
            level: 推送级别
        Returns:
            是否推送成功
        """
        endpoint = f"{self.server}/{self.key}"
        payload = {
            "title": title,
            "body": body,
            "sound": self.sound,
            "group": self.group,
            "level": level,
        }
        if url:
            payload["url"] = url
        if self.icon:
            payload["icon"] = self.icon

        try:
            resp = requests.post(endpoint, json=payload, timeout=10)
            resp.raise_for_status()
            result = resp.json()
            if result.get("code") == 200:
                logger.info(f"Bark 推送成功: {title}")
                return True
            else:
                logger.warning(f"Bark 推送失败，响应: {result}")
                return False
        except requests.RequestException as e:
            logger.error(f"Bark 推送请求失败: {e}")
            return False

    def push_reply(self, reply, topic_title: str = "") -> bool:
        """
        推送 NGA 回复通知（Reply dataclass 专用封装）
        
        Args:
            reply: nga_client.Reply 实例
            topic_title: 帖子标题
        """
        display_title = topic_title or f"帖子 {reply.tid}"
        title = f"[NGA] {reply.username} 有新回复"
        body = f"📌 {display_title}\n第 {reply.floor} 楼：{reply.short_content}"
        return self.push(title=title, body=body, url=reply.url)

    def push_error(self, message: str) -> bool:
        """推送错误告警"""
        return self.push(
            title="[NGA监控] 运行错误",
            body=message,
            level="timeSensitive",
        )
