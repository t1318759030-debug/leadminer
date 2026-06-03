"""
通知推送服务
站内通知和外部渠道推送
"""

from typing import Optional
from ipaddress import ip_address, IPv4Address, IPv6Address
from urllib.parse import urlparse

from loguru import logger

from app.database import SessionLocal
from app.models.notification import Notification, NotificationChannel

BLOCKED_NETWORKS = [
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
    "169.254.0.0/16", "0.0.0.0/8", "::1/128", "fc00::/7",
]

def _is_safe_url(url: str) -> bool:
    """检查 URL 是否安全（防 SSRF）"""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("https", "http"):
            return False
        hostname = parsed.hostname
        if not hostname:
            return False
        import socket
        resolved = socket.getaddrinfo(hostname, None)
        for family, _, _, _, sockaddr in resolved:
            ip = ip_address(sockaddr[0])
            if isinstance(ip, (IPv4Address, IPv6Address)):
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                    return False
        return True
    except Exception:
        return False

SENSITIVE_KEYS = {"secret", "password", "token", "api_key", "apikey", "key"}

def _mask_config(config: dict) -> dict:
    """遮蔽配置中的敏感字段"""
    masked = {}
    for k, v in config.items():
        if k.lower() in SENSITIVE_KEYS:
            masked[k] = "****"
        else:
            masked[k] = v
    return masked


class NotificationService:
    """通知推送服务"""

    async def notify(
        self,
        event_type: str,
        title: str,
        content: str,
        data: Optional[dict] = None,
    ) -> dict:
        """
        发送通知

        Args:
            event_type: 事件类型
            title: 通知标题
            content: 通知内容
            data: 附加数据

        Returns:
            通知记录
        """
        db = SessionLocal()
        try:
            notification = Notification(
                type=event_type,
                title=title,
                content=content,
                data=data or {},
            )
            db.add(notification)
            db.commit()
            db.refresh(notification)

            await self._push_to_channels(event_type, title, content, data)

            return {
                "success": True,
                "id": notification.id,
                "type": notification.type,
                "title": notification.title,
            }
        except Exception as e:
            db.rollback()
            logger.error(f"发送通知失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_notifications(
        self, limit: int = 20, unread_only: bool = False
    ) -> list[dict]:
        """
        获取通知列表

        Args:
            limit: 返回条数上限
            unread_only: 是否只返回未读

        Returns:
            通知列表
        """
        db = SessionLocal()
        try:
            query = db.query(Notification)
            if unread_only:
                query = query.filter(Notification.is_read == False)

            notifications = query.order_by(Notification.created_at.desc()).limit(limit).all()
            return [
                {
                    "id": n.id,
                    "type": n.type,
                    "title": n.title,
                    "content": n.content,
                    "data": n.data,
                    "is_read": n.is_read,
                    "created_at": str(n.created_at) if n.created_at else None,
                }
                for n in notifications
            ]
        finally:
            db.close()

    async def mark_read(self, notification_id: int) -> dict:
        """
        标记已读

        Args:
            notification_id: 通知ID

        Returns:
            操作结果
        """
        db = SessionLocal()
        try:
            n = db.query(Notification).filter(Notification.id == notification_id).first()
            if not n:
                return {"success": False, "message": "通知不存在"}

            n.is_read = True
            db.commit()
            return {"success": True, "id": notification_id}
        except Exception as e:
            db.rollback()
            logger.error(f"标记已读失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def mark_all_read(self) -> dict:
        """全部标记已读"""
        db = SessionLocal()
        try:
            db.query(Notification).filter(Notification.is_read == False).update(
                {"is_read": True}
            )
            db.commit()
            return {"success": True}
        except Exception as e:
            db.rollback()
            logger.error(f"全部标记已读失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def configure_channel(self, channel_type: str, config: dict) -> dict:
        """
        配置通知渠道

        Args:
            channel_type: 渠道类型
            config: 渠道配置

        Returns:
            操作结果
        """
        db = SessionLocal()
        try:
            existing = db.query(NotificationChannel).filter(
                NotificationChannel.channel_type == channel_type,
                NotificationChannel.is_active == True,
            ).first()

            if channel_type == "webhook":
                url = config.get("url", "")
                if not _is_safe_url(url):
                    return {"success": False, "message": "Webhook URL 不安全：不允许内网或保留地址"}

            if existing:
                existing.config = config
            else:
                channel = NotificationChannel(
                    channel_type=channel_type,
                    config=config,
                )
                db.add(channel)

            db.commit()
            return {"success": True, "channel_type": channel_type}
        except Exception as e:
            db.rollback()
            logger.error(f"配置通知渠道失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_channels(self) -> list[dict]:
        """获取渠道配置列表"""
        db = SessionLocal()
        try:
            channels = db.query(NotificationChannel).all()
            return [
                {
                    "id": ch.id,
                    "channel_type": ch.channel_type,
                    "config": _mask_config(ch.config) if isinstance(ch.config, dict) else ch.config,
                    "is_active": ch.is_active,
                }
                for ch in channels
            ]
        finally:
            db.close()

    def get_unread_count(self) -> int:
        """获取未读数量"""
        db = SessionLocal()
        try:
            return db.query(Notification).filter(Notification.is_read == False).count()
        finally:
            db.close()

    async def _push_to_channels(
        self, event_type: str, title: str, content: str, data: Optional[dict]
    ) -> None:
        """推送到所有活跃渠道"""
        db = SessionLocal()
        try:
            channels = db.query(NotificationChannel).filter(
                NotificationChannel.is_active == True
            ).all()

            payload = {
                "event_type": event_type,
                "title": title,
                "content": content,
                "data": data or {},
            }

            for channel in channels:
                try:
                    if channel.channel_type == "webhook":
                        url = channel.config.get("url")
                        if url:
                            await self._send_webhook(url, payload)
                    elif channel.channel_type == "email":
                        to = channel.config.get("email")
                        if to:
                            await self._send_email(to, title, content)
                except Exception as e:
                    logger.warning(f"推送渠道 {channel.channel_type} 失败: {e}")
        finally:
            db.close()

    async def _send_webhook(self, url: str, payload: dict) -> bool:
        """
        发送 Webhook 通知

        Args:
            url: Webhook URL
            payload: 发送内容

        Returns:
            是否成功
        """
        try:
            import httpx
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload)
                return resp.status_code in (200, 201, 204)
        except Exception as e:
            logger.error(f"Webhook 发送失败: {e}")
            return False

    async def _send_email(self, to: str, subject: str, body: str) -> bool:
        """
        发送邮件通知（预留接口）

        Args:
            to: 收件人
            subject: 主题
            body: 正文

        Returns:
            是否成功
        """
        logger.info(f"邮件通知（预留）: to={to}, subject={subject}")
        return True


notification_service = NotificationService()
