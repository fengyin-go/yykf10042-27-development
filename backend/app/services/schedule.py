"""巡检排期领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

S24 空岗补班后，巡检排期侧的岸检/水上接班请求统一「凭空岗巡检补班受理单」
办理：这里只做入口分派，受理规则与跨模块同步在 VacancyService 内完成，
避免排期事务与受理单事务嵌套写库。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.vacancy import vacancy_service
from app.store import store


class ScheduleService(BaseModuleService):
    MODULE = "schedule"
    ENTITY = "巡检排期"
    OPERATION_TERM = "确认排期"
    ACTION_HOLD = None
    LIST_FIELDS = ["计划日期", "巡检路线", "船员班组", "预计耗时", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["计划日期", "巡检路线", "船员班组"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认排期": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    # 排期行上的空岗补班入口动作 -> 受理单标准命令。
    VACANCY_DELEGATES = {
        "办理岸检（空岗单）": "shore_sign",
        "办理岸检请求": "shore_sign",
        "凭空岗单办理岸检": "shore_sign",
        "办理岸检": "shore_sign",
        "办理水上接班（空岗单）": "water_retry",
        "办理水上接班请求": "water_retry",
        "凭空岗单办理水上接班": "water_retry",
        "办理水上接班": "water_retry",
        "核对空岗补班": "check_candidates",
        "核对候补": "check_candidates",
    }

    def run_action(
        self,
        entry_id: int,
        action: str,
        values: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        canonical = self.VACANCY_DELEGATES.get((action or "").strip())
        if canonical is not None:
            return self._delegate_to_vacancy(entry_id, canonical, values or {})
        return super().run_action(entry_id, action, values)

    def _delegate_to_vacancy(
        self, schedule_id: int, canonical: str, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        schedule = store.find(self.MODULE, schedule_id)
        if schedule is None:
            return None, f"{self.ENTITY} {schedule_id} 不存在或已归档"
        code = str(schedule.get("登记编号") or schedule.get("排期编号") or "")
        form = next(
            (row for row in store.rows("vacancy") if row.get("关联排期") == code),
            None,
        )
        if form is None:
            return None, f"排期 {code} 没有关联的空岗巡检补班受理单，不能凭空岗单办理岸检/水上接班请求"
        # 把排期入口动作还原成受理单可识别的中文动作名（别名表同样能解析标准命令）。
        action_label = {
            "shore_sign": "试办岸检",
            "water_retry": "重试水上接班",
            "check_candidates": "核对候补",
        }[canonical]
        return vacancy_service.run_action(int(form["id"]), action_label, values)
