"""
RBAC 权限管理系统
基于角色的访问控制，支持多租户、细粒度权限
"""
from enum import Enum
from typing import Optional
from functools import wraps
from fastapi import Request, HTTPException
from loguru import logger


class Permission(str, Enum):
    """系统权限枚举"""
    # 搜索权限
    SEARCH_BASIC = "search:basic"
    SEARCH_ADVANCED = "search:advanced"
    SEARCH_BATCH = "search:batch"

    # 线索管理
    LEADS_VIEW = "leads:view"
    LEADS_EDIT = "leads:edit"
    LEADS_DELETE = "leads:delete"
    LEADS_EXPORT = "leads:export"

    # 验证
    VERIFY_CONTACT = "verify:contact"
    VERIFY_BATCH = "verify:batch"

    # 系统管理
    ADMIN_USERS = "admin:users"
    ADMIN_ROLES = "admin:roles"
    ADMIN_SETTINGS = "admin:settings"
    ADMIN_AUDIT = "admin:audit"

    # API 访问
    API_READ = "api:read"
    API_WRITE = "api:write"
    API_ADMIN = "api:admin"


class Role(str, Enum):
    """系统角色枚举"""
    VIEWER = "viewer"
    SALES = "sales"
    MANAGER = "manager"
    ADMIN = "admin"


# 角色-权限映射
ROLE_PERMISSIONS: dict[Role, list[Permission]] = {
    Role.VIEWER: [
        Permission.SEARCH_BASIC,
        Permission.LEADS_VIEW,
        Permission.API_READ,
    ],
    Role.SALES: [
        Permission.SEARCH_BASIC,
        Permission.SEARCH_ADVANCED,
        Permission.LEADS_VIEW,
        Permission.LEADS_EDIT,
        Permission.LEADS_EXPORT,
        Permission.VERIFY_CONTACT,
        Permission.API_READ,
        Permission.API_WRITE,
    ],
    Role.MANAGER: [
        Permission.SEARCH_BASIC,
        Permission.SEARCH_ADVANCED,
        Permission.SEARCH_BATCH,
        Permission.LEADS_VIEW,
        Permission.LEADS_EDIT,
        Permission.LEADS_DELETE,
        Permission.LEADS_EXPORT,
        Permission.VERIFY_CONTACT,
        Permission.VERIFY_BATCH,
        Permission.API_READ,
        Permission.API_WRITE,
    ],
    Role.ADMIN: [p for p in Permission],
}


class RBACService:
    """RBAC 权限服务"""

    def __init__(self):
        self._user_roles: dict[str, Role] = {}

    def assign_role(self, user_id: str, role: Role):
        self._user_roles[user_id] = role
        logger.info(f"用户 {user_id} 分配角色: {role.value}")

    def get_role(self, user_id: str) -> Role:
        return self._user_roles.get(user_id, Role.VIEWER)

    def has_permission(self, user_id: str, permission: Permission) -> bool:
        role = self.get_role(user_id)
        return permission in ROLE_PERMISSIONS.get(role, [])

    def get_user_permissions(self, user_id: str) -> list[Permission]:
        role = self.get_role(user_id)
        return ROLE_PERMISSIONS.get(role, [])


# 全局 RBAC 服务
rbac_service = RBACService()


def require_permission(permission: Permission):
    """权限检查装饰器"""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request = kwargs.get("request") or (args[0] if args and isinstance(args[0], Request) else None)
            if request:
                user_id = getattr(request.state, "user_id", "anonymous")
                if not rbac_service.has_permission(user_id, permission):
                    raise HTTPException(status_code=403, detail=f"权限不足: 需要 {permission.value}")
            return await func(*args, **kwargs)
        return wrapper
    return decorator
