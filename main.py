"""
NGA 回复监控主程序
用法：python main.py [--config config.yaml]
"""

import argparse
import logging
import sys
import time
from pathlib import Path

import yaml

from nga_client import NGAClient
from bark_client import BarkClient
from storage import Storage


def setup_logging(level: str, log_file: str):
    """配置日志"""
    fmt = "%(asctime)s [%(levelname)s] %(name)s - %(message)s"
    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO), format=fmt, handlers=handlers)


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def check_topic(
    nga: NGAClient,
    bark: BarkClient,
    storage: Storage,
    topic: dict,
):
    """
    检查单个帖子的新回复并推送
    """
    tid = str(topic["tid"])
    watch_uids = [str(u) for u in topic.get("watch_uids", [])]
    topic_title = topic.get("title", f"帖子 {tid}")

    if not watch_uids:
        logging.warning(f"帖子 {tid} 未配置 watch_uids，跳过")
        return

    # 首次运行：初始化 last_pid，不推送历史内容
    if storage.is_first_run(tid):
        logging.info(f"帖子 {tid}《{topic_title}》首次运行，初始化最新 pid...")
        latest_pid = nga.get_latest_pid(tid)
        if latest_pid:
            storage.set_last_pid(tid, latest_pid)
            logging.info(f"初始化完成，last_pid = {latest_pid}，下次轮询开始监控")
        else:
            logging.warning(f"帖子 {tid} 获取最新 pid 失败，将在下次重试")
        return

    last_pid = storage.get_last_pid(tid)
    logging.info(f"检查帖子 {tid}《{topic_title}》，last_pid={last_pid}")

    try:
        new_replies = nga.get_new_replies(tid, watch_uids, last_pid)
    except Exception as e:
        logging.error(f"获取帖子 {tid} 回复时出错: {e}", exc_info=True)
        return

    if not new_replies:
        logging.info(f"帖子 {tid} 无新回复")
        return

    logging.info(f"帖子 {tid} 发现 {len(new_replies)} 条新回复")
    pushed_count = 0
    latest_pid = last_pid

    for reply in new_replies:
        if storage.is_pushed(reply.pid):
            logging.debug(f"pid {reply.pid} 已推送，跳过")
            continue

        success = bark.push_reply(reply, topic_title)
        if success:
            # 记录推送内容，便于 Web 仪表盘查看
            storage.mark_pushed(reply.pid, tid, reply.short_content)
            pushed_count += 1
            # 更新 last_pid 为已处理的最大 pid
            if latest_pid is None or int(reply.pid) > int(latest_pid):
                latest_pid = reply.pid
        else:
            logging.warning(f"pid {reply.pid} 推送失败，将在下次重试")

        # 多条推送间短暂间隔，避免 Bark 限流
        time.sleep(0.5)

    if latest_pid and latest_pid != last_pid:
        storage.set_last_pid(tid, latest_pid)

    logging.info(f"帖子 {tid} 本次推送 {pushed_count} 条")


def run(config: dict):
    """主循环"""
    nga_cfg = config["nga"]
    bark_cfg = config["bark"]
    log_cfg = config.get("log", {})

    setup_logging(
        level=log_cfg.get("level", "INFO"),
        log_file=log_cfg.get("file", ""),
    )

    nga = NGAClient(
        cookie=nga_cfg["cookie"],
        timeout=nga_cfg.get("request_timeout", 15),
    )
    bark = BarkClient(
        server=bark_cfg["server"],
        key=bark_cfg["key"],
        sound=bark_cfg.get("sound", "default"),
        icon=bark_cfg.get("icon", ""),
        group=bark_cfg.get("group", "NGA监控"),
    )
    # 数据库与配置文件同目录，便于 Docker 挂载 data 持久化
    config_path = Path(config.get("_config_path", "config.yaml"))
    db_path = config_path.parent / "nga_monitor.db"
    storage = Storage(db_path=db_path)
    poll_interval = nga_cfg.get("poll_interval", 60)
    topics = nga_cfg.get("topics", [])

    if not topics:
        logging.error("配置文件中未找到任何 topics，请检查 config.yaml")
        sys.exit(1)

    logging.info(f"NGA 回复监控启动，共监控 {len(topics)} 个帖子，轮询间隔 {poll_interval}s")

    consecutive_errors = 0
    MAX_ERRORS = 5

    while True:
        for topic in topics:
            try:
                check_topic(nga, bark, storage, topic)
                consecutive_errors = 0
            except Exception as e:
                consecutive_errors += 1
                logging.error(f"处理帖子 {topic.get('tid')} 时发生未知错误: {e}", exc_info=True)
                if consecutive_errors >= MAX_ERRORS:
                    msg = f"连续 {consecutive_errors} 次出错，请检查程序状态"
                    logging.critical(msg)
                    bark.push_error(msg)
                    consecutive_errors = 0  # 重置，避免推送风暴

        # 更新监控进程心跳，供 Web 仪表盘检测服务状态
        try:
            storage.touch_heartbeat()
        except Exception as e:
            logging.error(f"更新监控心跳失败: {e}", exc_info=True)

        logging.info(f"本轮检查完毕，等待 {poll_interval}s 后继续...")
        time.sleep(poll_interval)


def main():
    parser = argparse.ArgumentParser(description="NGA 回复监控 + Bark 推送")
    parser.add_argument(
        "--config", "-c",
        default="config.yaml",
        help="配置文件路径（默认：config.yaml）",
    )
    args = parser.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        print(f"配置文件不存在: {config_path}")
        sys.exit(1)

    config = load_config(str(config_path))
    config["_config_path"] = str(config_path)
    run(config)


if __name__ == "__main__":
    main()
