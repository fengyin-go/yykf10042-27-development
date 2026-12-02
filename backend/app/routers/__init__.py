"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

空岗控制台的固定路径路由必须排在通用资源路由之前注册，
否则 /api/vacancy-console/snapshot 这类两段路径会被 /api/{module}/{entry_id} 先匹配。
"""
from __future__ import annotations

from app.routers import resource, vacancy

ROUTERS = [vacancy, resource]
