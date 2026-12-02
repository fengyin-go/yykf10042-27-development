"""船员待办领域服务：空岗补班实际占用时段的同步落点。

待办记录由空岗补班受理单的办理动作写入（岸检签收 / 水上接班），
也保留排期侧已经实领时段的占用凭证；占用核对以本模块与排期分段为准。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TodoService(BaseModuleService):
    MODULE = "todo"
    ENTITY = "船员待办"
    OPERATION_TERM = "办理船员待办"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "待办编号", "船员姓名", "关联排期", "任务类型", "占用时段",
        "计划时间", "来源受理单", "备注",
    ]
    REQUIRED_FIELDS = ["船员姓名", "关联排期", "任务类型", "占用时段"]
    STATUS_ORDER = ["待执行", "已实领", "已签收", "已完成", "已取消"]
    ACTION_RULES = {
        "完成待办": "已完成",
        "签收待办": "已签收",
        "取消待办": "已取消",
        "提交确认": "待执行",
    }
    NEGATIVE_ACTIONS = ["取消待办"]
