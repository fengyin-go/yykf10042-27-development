"""空岗登记控制台接口：一次返回受理单、船员证书/占用、排期分段与待办的完整态势。

通用资源动作接口 POST /api/vacancy/{id}/actions 仍是主办理通道（动作名兼容
验收脚本里的中文说法）；本路由提供态势快照、候补核对、语义化命令与演练重置，
路径固定且在资源路由之前注册，避免被 /api/{module}/{entry_id} 动态路由吞掉。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Any

from app.schemas import ActionResult
from app.services.vacancy import vacancy_service

router = APIRouter(prefix="/api/vacancy-console", tags=["空岗登记控制台"])


class CommandPayload(BaseModel):
    command: str
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


@router.get("/snapshot")
def snapshot() -> dict[str, Any]:
    """空岗补班全量态势：受理单（含事件留痕/缺因/核对）、船员、排期、待办与候选核对。"""
    return vacancy_service.snapshot()


@router.get("/forms/{form_id}/candidates")
def candidates(form_id: int, kind: str = "水上", slot: str = "H2") -> dict[str, Any]:
    report = vacancy_service.candidate_report(form_id, kind=kind, slot=slot)
    if not report.get("ok"):
        raise HTTPException(status_code=404, detail=report.get("message", "受理单不存在"))
    return report


@router.post("/forms/{form_id}/commands", response_model=ActionResult)
def run_command(form_id: int, payload: CommandPayload) -> ActionResult:
    entry, message = vacancy_service.run_action(form_id, payload.command.strip(), payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/reset")
def reset() -> dict[str, Any]:
    """把 S24 演练数据恢复到首小时开始时的初始状态（重复验收用）。"""
    return vacancy_service.reset_scenario()
