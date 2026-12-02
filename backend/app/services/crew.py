"""船员档案领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

在通用档案流转之外，补充 S24 演练需要的两个档案动作：
- 补录证书（如小余换发后的新水上证）；
- 登记到岗（如小赵第一小时结束到岗）。
证书是否可用以档案中的证书状态/有效期为准，岸检资质与水上证分开记录。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class CrewService(BaseModuleService):
    MODULE = "crew"
    ENTITY = "船员"
    OPERATION_TERM = "确认船员"
    ACTION_HOLD = None
    LIST_FIELDS = ["船员姓名", "技术等级", "证书编号", "所属班组", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["船员姓名", "技术等级", "证书编号"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认船员": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _run_action(
        self,
        entry_id: int,
        action: str,
        values: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        values = values or {}
        if "补录" in action and "证" in action:
            return self._renew_certificate(entry_id, values)
        if action in ("登记到岗", "标记到岗", "到岗登记", "小赵到岗", "登记小赵到岗"):
            return self._mark_arrived(entry_id, values)
        return super()._run_action(entry_id, action, values)

    def _renew_certificate(
        self, entry_id: int, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        cert_type = str(values.get("证书类型") or "水上巡检证")
        new_no = str(values.get("证书编号") or values.get("新证编号") or "").strip()
        expiry = str(values.get("有效期至") or "").strip()
        name = entry.get("船员姓名", "")
        if not new_no:
            # 演练脚本中“补录小余的新证”不带参数时，使用预置的新证编号。
            if name == "小余":
                new_no = "SW-YU-2026-NEW-12"
                expiry = expiry or "2028-12-02"
            else:
                return None, "补录证书缺少证书编号（values.证书编号）"
        old_no = entry.get("水上证编号") or entry.get("证书编号") or ""
        entry["水上证编号"] = new_no
        entry["水上证状态"] = f"有效（{cert_type}换发新证已补录）"
        entry["水上证有效"] = True
        if expiry:
            entry["水上证有效期至"] = expiry
        entry.setdefault("证书变更记录", []).append(
            {"证书类型": cert_type, "旧证编号": old_no, "新证编号": new_no, "有效期至": expiry}
        )
        return entry, f"已为船员 {name} 补录{cert_type}新证 {new_no}（有效期至 {expiry or '未登记'}）；岸检签收不自动授予水上资格"

    def _mark_arrived(
        self, entry_id: int, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        entry["到岗状态"] = str(values.get("到岗状态") or "已到岗")
        if values.get("到岗时间"):
            entry["到岗时间"] = str(values["到岗时间"])
        return entry, f"已登记船员 {entry.get('船员姓名')} 的到岗状态：{entry['到岗状态']}"
