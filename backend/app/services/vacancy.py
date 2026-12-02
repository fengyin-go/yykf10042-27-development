"""空岗登记领域服务：空岗巡检补班受理单的受理规则与跨模块同步。

同一张受理单（VAC-S24-01）承载两条可分开办理的请求：
1. 码头设备检查（岸检，H1）：小余凭有效岸检资质独立签收，赶上第一小时设备交接；
2. 水上巡检（水上，H2）：开工时校验有效水上证与仍有效的时段，按
   「唯一正式候补一次接班」或「小赵 H1 末到岗后从原单重试」的规则办理。

规则在本服务内强制执行：
- 没有可独立下水且时段空闲的正式候补时，原时段保持「待派」并保留缺少资格原因；
- 同一排期只能有一位正式候补；
- 已在其他排期实领时段的船员不能被夺用（待办与排期分段双来源核对）；
- 岸检签收不授予水上巡检资格，水上开工必须重新校验证书与时段；
- 每次实际占用都同步到关联的「船员待办」模块。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.scenario_data import SCENARIO_DATE, SLOTS
from app.services.base import BaseModuleService
from app.store import store

# 视为“时段已实际占用”的待办状态 / 排期分段状态。
OCCUPIED_TODO_STATES = {"已实领", "已签收", "已完成"}
OCCUPIED_SEG_STATES = {"已实领", "已签收", "已接班"}

KNOWN_CREW_NAMES = ["小余", "小赵", "老周", "老吴"]

# 规范化（去空白与标点）后的动作别名 -> 标准命令。
_ACTION_ALIASES: dict[str, str] = {
    # 岸检
    "试办岸检": "shore_sign",
    "办理岸检": "shore_sign",
    "签收岸检": "shore_sign",
    "岸检签收": "shore_sign",
    "岸检试办": "shore_sign",
    "试办码头检查": "shore_sign",
    "办理码头设备检查": "shore_sign",
    "码头设备检查签收": "shore_sign",
    "岸检办理": "shore_sign",
    "先签小余的独立岸检": "shore_sign",
    "先签小余岸检": "shore_sign",
    "办理岸检请求": "shore_sign",
    "凭空岗单办理岸检": "shore_sign",
    "shore_sign": "shore_sign",
    # 水上开工 / 自动候补核对
    "水上开工": "water_start",
    "水上巡检开工": "water_start",
    "办理水上开工": "water_start",
    "开工水上巡检": "water_start",
    "提交接班": "water_start",
    "空岗提交接班": "water_start",
    "受理接班": "water_start",
    "water_start": "water_start",
    # 小赵到岗（场景推进）
    "小赵到岗": "arrive_zhao",
    "标记小赵到岗": "arrive_zhao",
    "登记小赵到岗": "arrive_zhao",
    "小赵已到岗": "arrive_zhao",
    "推进小赵到岗": "arrive_zhao",
    "第一小时结束小赵到岗": "arrive_zhao",
    "arrive_zhao": "arrive_zhao",
    # 从原单重试水上接班
    "重试水上接班": "water_retry",
    "从原单重试": "water_retry",
    "原单重试": "water_retry",
    "从原单重试水上接班": "water_retry",
    "水上接班重试": "water_retry",
    "重试水上": "water_retry",
    "小赵接班": "water_retry",
    "水上接班": "water_retry",
    "办理水上接班": "water_retry",
    "受理水上接班": "water_retry",
    "水上接班请求": "water_retry",
    "water_retry": "water_retry",
    # 补录小余新水上证
    "补录小余新证": "renew_yu_cert",
    "补录小余水上证": "renew_yu_cert",
    "补录证书": "renew_yu_cert",
    "补录水上证": "renew_yu_cert",
    "小余新证": "renew_yu_cert",
    "小余新证补录": "renew_yu_cert",
    "登记小余新证": "renew_yu_cert",
    "补录新证": "renew_yu_cert",
    "新证补录": "renew_yu_cert",
    "renew_yu_cert": "renew_yu_cert",
    # 小余排第二小时（核对原占用）
    "安排小余第二小时": "yu_h2_attempt",
    "小余排第二小时": "yu_h2_attempt",
    "排到第二小时": "yu_h2_attempt",
    "尝试排到第二小时": "yu_h2_attempt",
    "小余第二小时": "yu_h2_attempt",
    "小余第二小时补班": "yu_h2_attempt",
    "安排小余第二小时水上": "yu_h2_attempt",
    "yu_h2_attempt": "yu_h2_attempt",
    # 候补核对
    "核对候补": "check_candidates",
    "候补核对": "check_candidates",
    "核对候补为何暂时办不了": "check_candidates",
    "核对候补为何办不了": "check_candidates",
    "候补资格核对": "check_candidates",
    "核对可独立下水候补": "check_candidates",
    "check_candidates": "check_candidates",
    # 指定唯一正式候补
    "指定正式候补": "designate_sub",
    "登记正式候补": "designate_sub",
    "指定候补": "designate_sub",
    "设置正式候补": "designate_sub",
    "任命正式候补": "designate_sub",
    "designate_sub": "designate_sub",
    # 正式候补一次接班分支
    "正式候补一次接班": "substitute_takeover",
    "候补一次接班": "substitute_takeover",
    "正式候补接班": "substitute_takeover",
    "候补接班": "substitute_takeover",
    "由正式候补一次接班": "substitute_takeover",
    "正式候补一次接班并重排设备交接": "substitute_takeover",
    "substitute_takeover": "substitute_takeover",
    # 单据自身流转
    "提交受理": "submit",
    "提交空岗单": "submit",
    "受理登记": "submit",
    "撤回受理单": "withdraw",
    "撤回空岗单": "withdraw",
    "撤销受理单": "withdraw",
    "撤回记录": "withdraw",
    "withdraw": "withdraw",
}

_CANONICAL_LABELS = {
    "shore_sign": "试办岸检",
    "water_start": "水上开工",
    "arrive_zhao": "小赵到岗",
    "water_retry": "重试水上接班",
    "renew_yu_cert": "补录小余新证",
    "yu_h2_attempt": "安排小余第二小时",
    "check_candidates": "核对候补",
    "designate_sub": "指定正式候补",
    "substitute_takeover": "正式候补一次接班",
    "submit": "提交受理",
    "withdraw": "撤回受理单",
}

_PUNCT_RE = re.compile(r"[\s　·・:：\-—_（）()【】\[\]、，,。.!！?？/\\]+")


def _normalize(text: Any) -> str:
    return _PUNCT_RE.sub("", str(text or ""))


@dataclass
class CommandContext:
    db: Any
    forms: list[dict[str, Any]]
    form: dict[str, Any]
    crew: list[dict[str, Any]]
    schedules: list[dict[str, Any]]
    todos: list[dict[str, Any]]
    values: dict[str, Any] = field(default_factory=dict)
    candidate: str | None = None
    raw_action: str = ""


class VacancyService(BaseModuleService):
    MODULE = "vacancy"
    ENTITY = "空岗补班受理单"
    OPERATION_TERM = "办理空岗补班"
    LIST_FIELDS = [
        "受理单号", "关联排期", "空岗来源", "值班员", "空岗时段",
        "承办进度", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["受理单号", "关联排期"]
    STATUS_ORDER = ["待受理", "办理中", "部分受理", "已补齐", "已撤回"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = ["撤回受理单"]

    # ------------------------------------------------------------------ 解析
    def resolve_action(
        self, action: str, values: dict[str, Any] | None = None
    ) -> tuple[str | None, str | None]:
        """把界面/验收脚本里的中文动作名与带人名的变体归一到标准命令。"""
        values = values or {}
        raw = str(action or "").strip()
        n = _normalize(raw)
        canonical = _ACTION_ALIASES.get(raw) or _ACTION_ALIASES.get(n)
        hint = (
            values.get("candidate")
            or values.get("assignee")
            or values.get("候补姓名")
            or values.get("name")
            or values.get("船员姓名")
        )
        hint = str(hint).strip() if hint else None
        if canonical is None:
            # 处理「水上接班-小赵」这类动词后直接跟人名的写法。
            for alias_norm, command in _ACTION_ALIASES.items():
                alias_n = _normalize(alias_norm)
                if len(alias_n) >= 3 and n.startswith(alias_n) and n != alias_n:
                    tail = n[len(alias_n):]
                    name = next((name for name in KNOWN_CREW_NAMES if name in tail), None)
                    if name:
                        canonical = command
                        hint = hint or name
                        break
        if not hint:
            hint = next((name for name in KNOWN_CREW_NAMES if name in raw), None)
        return canonical, hint

    # ------------------------------------------------------------------ 入口
    def run_action(
        self,
        entry_id: int,
        action: str,
        values: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        values = dict(values or {})
        canonical, hint = self.resolve_action(action, values)
        if canonical is None:
            available = "、".join(dict.fromkeys(_CANONICAL_LABELS.values()))
            return None, f"动作「{action}」不属于空岗补班受理单可执行范围；可执行动作：{available}。"
        candidate = hint
        with store.transaction() as db:
            forms = store.read(db, self.MODULE)
            form = next((row for row in forms if int(row.get("id", 0)) == int(entry_id)), None)
            if form is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            ctx = CommandContext(
                db=db,
                forms=forms,
                form=form,
                crew=store.read(db, "crew"),
                schedules=store.read(db, "schedule"),
                todos=store.read(db, "todo"),
                values=values,
                candidate=candidate,
                raw_action=action,
            )
            ok, message = self.dispatch(canonical, ctx)
            # 失败也要落盘受理单上的缺因/核对/事件留痕；失败处理器不得改动派工与待办。
            store.save(db, self.MODULE, forms)
            store.save(db, "crew", ctx.crew)
            store.save(db, "schedule", ctx.schedules)
            store.save(db, "todo", ctx.todos)
            return (form if ok else None), message

    def dispatch(self, canonical: str, ctx: CommandContext) -> tuple[bool, str]:
        handler = getattr(self, f"_cmd_{canonical}", None)
        if handler is None:
            return False, f"空岗补班命令 {canonical} 尚未实现"
        return handler(ctx)

    # ------------------------------------------------------------ 登记新单
    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        rows = store.rows(self.MODULE)
        entry: dict[str, Any] = {
            "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
        }
        entry.update({field: values.get(field) or "" for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        entry["场景"] = "自定义空岗"
        entry["scene"] = {
            "phase": "h1_start",
            "phase_label": "首小时开始",
            "date": SCENARIO_DATE,
            "yu_cert_renewed": False,
        }
        entry["slots"] = [dict(slot) for slot in SLOTS]
        schedule = self._schedule(store.rows("schedule"), str(values.get("关联排期") or ""))
        lines: dict[str, Any] = {}
        if schedule and schedule.get("任务分段"):
            for seg in schedule["任务分段"]:
                code = seg.get("code") or f"LINE-{len(lines) + 1}"
                lines[code] = {
                    "code": code,
                    "name": seg.get("name", ""),
                    "kind": seg.get("kind", ""),
                    "slot": seg.get("slot", ""),
                    "slot_label": seg.get("slot_label", ""),
                    "requirement": seg.get("requirement", ""),
                    "assignee": None,
                    "计划承办人": seg.get("assignee") if seg.get("kind") == "岸检" else None,
                    "计划接班人": seg.get("计划接班人"),
                    "state": "待办理" if seg.get("kind") == "岸检" else "待派",
                    "签收单号": None,
                    "签收时间": None,
                    "接班时间": None,
                    "cert_check": None,
                    "开工校验": None,
                    "reason": None,
                }
        entry["lines"] = lines
        entry["正式候补"] = None
        entry["候补指定记录"] = []
        entry["候补核对"] = None
        entry["原占用核对"] = None
        entry["events"] = [
            {
                "seq": 1,
                "时间": self._now(),
                "阶段": "空岗登记",
                "动作": "空岗登记",
                "ok": True,
                "消息": f"值班员登记空岗巡检补班受理单 {entry.get('受理单号')}，关联排期 {entry.get('关联排期')}。",
            }
        ]
        rows.append(entry)
        return entry, []

    # ------------------------------------------------------------ 共享查询
    @staticmethod
    def _now() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M")

    @staticmethod
    def _crew(crew: list[dict[str, Any]], name: str | None) -> dict[str, Any] | None:
        if not name:
            return None
        return next((row for row in crew if row.get("船员姓名") == name), None)

    @staticmethod
    def _schedule(schedules: list[dict[str, Any]], code: str) -> dict[str, Any] | None:
        return next(
            (row for row in schedules if str(row.get("登记编号") or row.get("排期编号") or "") == str(code)),
            None,
        )

    @staticmethod
    def _segment(schedule: dict[str, Any], code: str) -> dict[str, Any] | None:
        return next(
            (seg for seg in (schedule.get("任务分段") or []) if seg.get("code") == code),
            None,
        )

    @staticmethod
    def _slot_label(slot: str) -> str:
        return next((item["label"] for item in SLOTS if item["code"] == slot), str(slot or ""))

    @staticmethod
    def _slot_window(slot: str) -> str:
        return next((item["window"] for item in SLOTS if item["code"] == slot), "")

    @classmethod
    def _slot_from_text(cls, text: str) -> str:
        text = str(text or "")
        for code in ("H1", "H2", "H3"):
            if code in text.upper():
                return code
        if "第一小时" in text:
            return "H1"
        if "第二小时" in text:
            return "H2"
        if "第三小时" in text:
            return "H3"
        return ""

    def occupancy_index(
        self, schedules: list[dict[str, Any]], todos: list[dict[str, Any]]
    ) -> dict[tuple[str, str], list[dict[str, Any]]]:
        """汇总船员在各时段已实际领走的占用（待办 + 排期分段双来源）。"""
        occ: dict[tuple[str, str], list[dict[str, Any]]] = {}

        def add(name: Any, slot: Any, source: Any, ref: Any, state: Any, kind: str) -> None:
            if not name or not slot:
                return
            occ.setdefault((str(name), str(slot)), []).append(
                {"来源排期": str(source or "—"), "凭证": str(ref or "—"), "状态": str(state or ""), "来源类型": kind}
            )

        for todo in todos:
            if todo.get("status") in OCCUPIED_TODO_STATES:
                slot = todo.get("时段代码") or self._slot_from_text(todo.get("占用时段"))
                add(
                    todo.get("船员姓名"), slot, todo.get("关联排期"),
                    todo.get("待办编号"), todo.get("status"), "船员待办",
                )
        for schedule in schedules:
            code = schedule.get("登记编号") or schedule.get("排期编号")
            for seg in schedule.get("任务分段") or []:
                if seg.get("state") in OCCUPIED_SEG_STATES and seg.get("assignee"):
                    add(
                        seg.get("assignee"), seg.get("slot"), code,
                        seg.get("code"), seg.get("state"), "排期分段",
                    )
        return occ

    def _cert_check(self, crew_row: dict[str, Any], kind: str) -> tuple[bool, str]:
        if kind == "岸检":
            if crew_row.get("岸检资质") == "有效":
                return True, f"岸检资质有效（证书 {crew_row.get('证书编号') or crew_row.get('登记编号')}）"
            return False, "缺少有效岸检资质，不能签收码头设备检查"
        expiry = str(crew_row.get("水上证有效期至") or "")
        if crew_row.get("水上证有效") is True:
            if expiry and expiry < SCENARIO_DATE:
                return False, f"水上证已过期（有效期至 {expiry}），开工校验不通过"
            return True, (
                f"水上证有效（{crew_row.get('水上证编号') or crew_row.get('证书编号')}，"
                f"有效期至 {expiry or '长期'}）"
            )
        status = crew_row.get("水上证状态") or "无水上证记录"
        if "过期" in str(status) and expiry:
            return False, f"水上证已过期（有效期至 {expiry}），不能独立下水"
        if "换发" in str(status):
            return False, f"水上证当前不可用（{status}）；岸检签收不授予水上巡检资格"
        return False, f"水上证不可用：{status}；岸检签收不授予水上巡检资格"

    def _arrival_check(self, crew_row: dict[str, Any], slot: str) -> tuple[bool, str]:
        status = str(crew_row.get("到岗状态") or "")
        if crew_row.get("全天在岗") or status in ("在岗", "已到岗") or status.startswith("已到岗"):
            return True, status or "在岗"
        if status:
            return False, f"{crew_row.get('船员姓名')}当前尚未到岗（{status}），{self._slot_label(slot)}开工时不在岗"
        return False, f"{crew_row.get('船员姓名')}到岗状态未登记，{self._slot_label(slot)}开工无法确认在岗"

    def evaluate(
        self,
        form: dict[str, Any],
        crew: list[dict[str, Any]],
        schedules: list[dict[str, Any]],
        todos: list[dict[str, Any]],
        kind: str,
        slot: str,
        candidate: str | None = None,
    ) -> list[dict[str, Any]]:
        """按开工规则核对每名场景船员：证书、到岗、时段有效性、跨排期占用。"""
        occ = self.occupancy_index(schedules, todos)
        phase_label = form.get("scene", {}).get("phase_label", "")
        roster = [row for row in crew if row.get("场景") == "S24"] or crew
        line_code = "DOCK" if kind == "岸检" else "WATER"
        line = (form.get("lines") or {}).get(line_code) or {}
        reports: list[dict[str, Any]] = []
        for row in roster:
            name = str(row.get("船员姓名") or "")
            blockers: list[str] = []
            cert_ok, cert_detail = self._cert_check(row, kind)
            if not cert_ok:
                blockers.append(cert_detail)
            arrival_ok, arrival_detail = self._arrival_check(row, slot)
            if not arrival_ok:
                blockers.append(arrival_detail)
            sources = occ.get((name, slot), [])
            if sources:
                detail = "；".join(
                    f"{item['来源排期']}排期 {item['状态']}（凭证 {item['凭证']}）" for item in sources
                )
                blockers.append(
                    f"{self._slot_label(slot)}时段已在其他排期实领：{detail}；已在其他排期实领时段的船员不能被夺用"
                )
            if line.get("state") == "已接班" and line.get("assignee") and line["assignee"] != name:
                blockers.append(
                    f"本单{line.get('name', kind)}已由 {line['assignee']} 接班，同一任务不得重复派工"
                )
            reports.append(
                {
                    "船员姓名": name,
                    "班组": row.get("所属班组", ""),
                    "角色": row.get("角色", ""),
                    "正式候补": bool(row.get("正式候补")),
                    "候补排期": row.get("候补排期", ""),
                    "岸检资质": row.get("岸检资质", ""),
                    "水上证状态": row.get("水上证状态", ""),
                    "水上证有效": bool(row.get("水上证有效")),
                    "水上证有效期至": row.get("水上证有效期至", ""),
                    "到岗状态": row.get("到岗状态", ""),
                    "核对阶段": phase_label,
                    "任务": kind,
                    "时段": slot,
                    "eligible": not blockers,
                    "blockers": blockers,
                    "occupancy": sources,
                }
            )
        if candidate:
            matched = [report for report in reports if report["船员姓名"] == candidate]
            if matched:
                return matched
        return reports

    # ------------------------------------------------------------ 事件/状态
    def _event(self, form: dict[str, Any], action: str, ok: bool, message: str) -> None:
        events = form.setdefault("events", [])
        seq = max((int(event.get("seq", 0)) for event in events), default=0) + 1
        events.append(
            {
                "seq": seq,
                "时间": self._now(),
                "阶段": form.get("scene", {}).get("phase_label", ""),
                "动作": action,
                "ok": ok,
                "消息": message,
            }
        )

    def _refresh_form_status(self, form: dict[str, Any]) -> None:
        dock = (form.get("lines") or {}).get("DOCK", {})
        water = (form.get("lines") or {}).get("WATER", {})
        dock_done = dock.get("state") == "已签收"
        water_done = water.get("state") == "已接班"
        if dock_done and water_done:
            form["status"] = "已补齐"
            form["pending"] = False
            form["abnormal"] = False
            form["承办进度"] = (
                f"岸检已签收（{dock.get('assignee')}·{dock.get('slot_label')}）；"
                f"水上已接班（{water.get('assignee')}·{water.get('slot_label')}）；实际占用时段均已同步船员待办"
            )
        elif dock_done:
            form["status"] = "部分受理"
            form["pending"] = True
            form["abnormal"] = True
            reason = water.get("reason") or "等待具备有效水上证的接班人"
            form["承办进度"] = f"岸检已签收（{dock.get('assignee')}）；水上待派：{reason}"
        elif water_done:
            form["status"] = "部分受理"
            form["pending"] = True
            form["abnormal"] = True
            form["承办进度"] = f"水上已接班（{water.get('assignee')}）；岸检待签收"

    def _upsert_todo(
        self,
        ctx: CommandContext,
        *,
        todo_no: str,
        name: str,
        schedule_code: str,
        task_type: str,
        slot: str,
        plan_time: str,
        status: str,
        note: str,
    ) -> dict[str, Any]:
        rows = ctx.todos
        slot_text = f"{slot} {self._slot_label(slot)} {self._slot_window(slot)}".strip()
        existing = next((row for row in rows if row.get("待办编号") == todo_no), None)
        payload = {
            "船员姓名": name,
            "关联排期": schedule_code,
            "任务类型": task_type,
            "占用时段": slot_text,
            "时段代码": slot,
            "计划时间": plan_time,
            "来源受理单": ctx.form.get("受理单号", ""),
            "备注": note,
            "status": status,
            "pending": status in ("待执行", "已实领"),
            "abnormal": False,
        }
        if existing is not None:
            existing.update(payload)
            return existing
        entry_id = max((int(row.get("id", 0)) for row in rows), default=0) + 1
        row = {"id": entry_id, "待办编号": todo_no, **payload}
        rows.append(row)
        return row

    # ------------------------------------------------------------ 命令：岸检
    def _cmd_shore_sign(self, ctx: CommandContext) -> tuple[bool, str]:
        form = ctx.form
        dock = form["lines"]["DOCK"]
        if dock.get("state") == "已签收":
            message = (
                f"S24 码头设备检查（岸检）已由 {dock.get('assignee')} 签收"
                f"（签收单 {dock.get('签收单号')}），实际 H1 占用已同步待办，无需重复办理。"
            )
            self._event(form, _CANONICAL_LABELS["shore_sign"], True, message)
            return True, message
        name = ctx.candidate or dock.get("计划承办人") or "小余"
        if self._crew(ctx.crew, name) is None:
            message = f"岸检试办未通过：船员档案中没有「{name}」，无法办理 S24 码头设备检查。"
            self._event(form, _CANONICAL_LABELS["shore_sign"], False, message)
            return False, message
        reports = self.evaluate(form, ctx.crew, ctx.schedules, ctx.todos, "岸检", dock["slot"], candidate=name)
        report = reports[0]
        if not report.get("eligible"):
            blockers = "；".join(report["blockers"])
            message = f"首小时试办 S24 岸检未通过：{name} 暂不能签收码头设备检查——{blockers}。"
            dock["state"] = "待办理"
            dock["reason"] = blockers
            self._event(form, _CANONICAL_LABELS["shore_sign"], False, message)
            return False, message
        now = self._now()
        sign_no = "SIGN-S24-DOCK-H1-01"
        cert_check = {
            "校验时间": now,
            "证书": report["岸检资质"] or self._crew(ctx.crew, name).get("证书编号", ""),
            "校验通过": True,
            "说明": "岸检资质有效；岸检签收仅确认码头设备检查可独立验收",
        }
        dock.update(
            state="已签收", assignee=name, 签收单号=sign_no, 签收时间=now,
            cert_check=cert_check, reason=None,
        )
        schedule = self._schedule(ctx.schedules, form.get("关联排期") or "S24")
        if schedule is not None:
            seg = self._segment(schedule, dock["code"])
            if seg is not None:
                seg.update(state="已签收", assignee=name, signed=True, 签收单号=sign_no, 开工校验=cert_check)
        todo = self._upsert_todo(
            ctx,
            todo_no=f"TODO-S24-DOCK-{dock['slot']}-{name}",
            name=name,
            schedule_code=form.get("关联排期") or "S24",
            task_type="码头设备检查（岸检·第一小时设备交接）",
            slot=dock["slot"],
            plan_time=f"{SCENARIO_DATE} 08:00",
            status="已签收",
            note="空岗补班受理单岸检独立签收，赶上第一小时设备交接；岸检签收不授予水上巡检资格。",
        )
        self._refresh_form_status(form)
        message = (
            f"首小时试办 S24 岸检成功：{name} 凭有效岸检资质独立签收「码头设备检查」"
            f"（签收单 {sign_no}），赶上第一小时设备交接；实际占用 {dock['slot']} 时段已同步船员待办 {todo['待办编号']}。"
            f"岸检签收不授予水上巡检资格，水上巡检开工仍须单独校验水上证与有效时段。"
        )
        self._event(form, _CANONICAL_LABELS["shore_sign"], True, message)
        return True, message

    # ------------------------------------------------------------ 命令：水上
    def _mark_water_pending(self, form: dict[str, Any], reports: list[dict[str, Any]], message: str) -> None:
        water = form["lines"]["WATER"]
        water["state"] = "待派"
        water["reason"] = message
        form["候补核对"] = {
            "核对时间": self._now(),
            "任务": "水上巡检",
            "时段": water.get("slot", "H2"),
            "结论": message,
            "候选核对": reports,
        }

    def _compose_water_failure(
        self, form: dict[str, Any], reports: list[dict[str, Any]], designated: str | None
    ) -> str:
        details: list[str] = []
        for report in reports:
            if report["船员姓名"] not in KNOWN_CREW_NAMES:
                continue
            if report["eligible"]:
                continue
            details.append(f"{report['船员姓名']}（{'；'.join(report['blockers'])}）")
        head = (
            "水上开工失败：没有可独立下水且时段仍空闲的正式候补，原时段继续待派并保留缺少资格原因。"
        )
        sub_part = f"本单唯一正式候补为「{designated}」" if designated else "本单尚未指定正式候补"
        return f"{head}{sub_part}；候补暂时办不了的核对结果——" + "；".join(details) + "。"

    def _assign_water(
        self,
        ctx: CommandContext,
        name: str,
        report: dict[str, Any],
        *,
        retry: bool,
        via: str | None = None,
    ) -> tuple[bool, str]:
        form = ctx.form
        water = form["lines"]["WATER"]
        slot = water.get("slot", "H2")
        crew_row = self._crew(ctx.crew, name) or {}
        now = self._now()
        cert_ok, cert_detail = self._cert_check(crew_row, "水上")
        if not cert_ok:
            # 防御性二次校验：开工时点必须证书仍有效。
            message = f"水上开工校验未通过：{name} 的{cert_detail}，不能参加水上巡检。"
            self._mark_water_pending(form, self.evaluate(form, ctx.crew, ctx.schedules, ctx.todos, "水上", slot), message)
            self._event(form, _CANONICAL_LABELS["water_retry"] if retry else _CANONICAL_LABELS["water_start"], False, message)
            return False, message
        start_check = {
            "校验时间": now,
            "阶段": form.get("scene", {}).get("phase_label", ""),
            "证书校验": cert_detail,
            "证书通过": True,
            "时段校验": f"{slot} {self._slot_window(slot)}，时段仍有效",
            "时段通过": True,
            "到岗校验": report.get("到岗状态", ""),
            "开工校验通过": True,
        }
        water.update(state="已接班", assignee=name, 接班时间=now, 开工校验=start_check, reason=None)
        schedule = self._schedule(ctx.schedules, form.get("关联排期") or "S24")
        if schedule is not None:
            seg = self._segment(schedule, "WATER")
            if seg is not None:
                seg.update(state="已接班", assignee=name, 开工校验=start_check, 缺少资格原因=None)
        todo = self._upsert_todo(
            ctx,
            todo_no=f"TODO-S24-WATER-{slot}-{name}",
            name=name,
            schedule_code=form.get("关联排期") or "S24",
            task_type="水上巡检（开工证书＋时段校验通过）",
            slot=slot,
            plan_time=f"{SCENARIO_DATE} 09:00",
            status="已实领",
            note="空岗补班受理单水上接班；开工时已校验有效水上证与仍有效时段，实际占用同步船员待办。",
        )
        self._refresh_form_status(form)
        channel = via or ("从原单重试受理" if retry else "受理")
        message = (
            f"水上接班办理成功（{channel}）：{name} 接办 S24 水上巡检（{self._slot_label(slot)} "
            f"{self._slot_window(slot)}）；开工校验通过——{cert_detail}；{slot} 时段仍有效。"
            f"实际占用时段已同步关联船员待办 {todo['待办编号']}。"
        )
        self._event(
            form,
            _CANONICAL_LABELS["water_retry"] if retry else _CANONICAL_LABELS["water_start"],
            True,
            message,
        )
        return True, message

    def _water_dispatch(self, ctx: CommandContext, *, retry: bool) -> tuple[bool, str]:
        form = ctx.form
        water = form["lines"]["WATER"]
        slot = water.get("slot", "H2")
        if water.get("state") == "已接班" and water.get("assignee"):
            message = (
                f"S24 水上巡检已由 {water['assignee']} 接班并通过开工校验"
                f"（{water.get('开工校验', {}).get('校验时间', '')}），同一原单无需重复接班。"
            )
            self._event(form, _CANONICAL_LABELS["water_retry"] if retry else _CANONICAL_LABELS["water_start"], True, message)
            return True, message
        reports = self.evaluate(form, ctx.crew, ctx.schedules, ctx.todos, "水上", slot)
        by_name = {report["船员姓名"]: report for report in reports}
        action_label = _CANONICAL_LABELS["water_retry"] if retry else _CANONICAL_LABELS["water_start"]

        # 1) 显式指定接班人（界面按钮或带人名的动作）：按开工规则逐项校验。
        if ctx.candidate:
            report = by_name.get(ctx.candidate)
            if report is None:
                message = f"水上接班失败：船员档案中没有「{ctx.candidate}」，无法从原单办理。"
                self._event(form, action_label, False, message)
                return False, message
            if not report["eligible"]:
                message = (
                    f"水上开工校验未通过：{ctx.candidate} 暂时办不了 S24 水上巡检——"
                    f"{'；'.join(report['blockers'])}。原时段继续待派，缺少资格原因已保留在受理单。"
                )
                self._mark_water_pending(form, reports, message)
                self._event(form, action_label, False, message)
                return False, message
            return self._assign_water(ctx, ctx.candidate, report, retry=retry)

        designated = form.get("正式候补") or None
        # 2) 受理规则的正式候补分支：本排期唯一正式候补可独立下水且时段空闲，则一次接班。
        designated_report = by_name.get(designated) if designated else None
        if designated_report is not None and designated_report["eligible"]:
            return self._assign_water(ctx, designated, designated_report, retry=retry, via="正式候补一次接班")
        other_subs = [report for report in reports if report["正式候补"] and report["eligible"]]
        if other_subs:
            picked = other_subs[0]
            return self._assign_water(ctx, picked["船员姓名"], picked, retry=retry, via="正式候补一次接班")
        # 3) 从原单重试时，优先该单计划接班人小赵（到岗事件已登记后校验通过）。
        if retry:
            planned = water.get("计划接班人") or "小赵"
            planned_report = by_name.get(planned)
            if planned_report is not None and planned_report["eligible"]:
                return self._assign_water(ctx, planned, planned_report, retry=True)
        # 4) 当前场景下任何满足开工规则的船员都可接班（例如小赵到岗后直接开工）。
        eligible_general = [report for report in reports if report["eligible"]]
        if eligible_general and form.get("scene", {}).get("phase") != "h1_start":
            picked = eligible_general[0]
            return self._assign_water(ctx, picked["船员姓名"], picked, retry=retry)

        message = self._compose_water_failure(form, reports, designated)
        self._mark_water_pending(form, reports, message)
        self._event(form, action_label, False, message)
        return False, message

    def _cmd_water_start(self, ctx: CommandContext) -> tuple[bool, str]:
        return self._water_dispatch(ctx, retry=False)

    def _cmd_water_retry(self, ctx: CommandContext) -> tuple[bool, str]:
        return self._water_dispatch(ctx, retry=True)

    # ------------------------------------------------------------ 命令：场景推进
    def _cmd_arrive_zhao(self, ctx: CommandContext) -> tuple[bool, str]:
        form = ctx.form
        name = ctx.candidate or "小赵"
        crew_row = self._crew(ctx.crew, name)
        if crew_row is None:
            message = f"到岗登记失败：船员档案中没有「{name}」。"
            self._event(form, _CANONICAL_LABELS["arrive_zhao"], False, message)
            return False, message
        crew_row["到岗状态"] = "已到岗（第一小时结束 09:00 到岗）"
        crew_row["到岗时间"] = f"{SCENARIO_DATE} 09:00"
        form["scene"]["phase"] = "zhao_arrived"
        form["scene"]["phase_label"] = "小赵已到岗（第一小时结束）"
        message = (
            f"已登记 {name} 于第一小时结束时到岗，水上证有效（有效期至 {crew_row.get('水上证有效期至')}）。"
            f"值班员可从原受理单 {form.get('受理单号')} 重试水上接班，开工时将再次校验证书与 H2 时段。"
        )
        self._event(form, _CANONICAL_LABELS["arrive_zhao"], True, message)
        return True, message

    def _cmd_renew_yu_cert(self, ctx: CommandContext) -> tuple[bool, str]:
        form = ctx.form
        name = ctx.candidate or "小余"
        crew_row = self._crew(ctx.crew, name)
        if crew_row is None:
            message = f"证书补录失败：船员档案中没有「{name}」。"
            self._event(form, _CANONICAL_LABELS["renew_yu_cert"], False, message)
            return False, message
        new_no = str(ctx.values.get("证书编号") or ctx.values.get("新证编号") or "SW-YU-2026-NEW-12")
        expiry = str(ctx.values.get("有效期至") or "2028-12-02")
        old_no = crew_row.get("水上证编号", "")
        crew_row["水上证编号"] = new_no
        crew_row["水上证状态"] = f"有效（{SCENARIO_DATE} 换发新证已补录）"
        crew_row["水上证有效"] = True
        crew_row["水上证有效期至"] = expiry
        crew_row.setdefault("证书变更记录", []).append(
            {
                "时间": self._now(),
                "证书类型": "水上巡检证",
                "旧证编号": old_no,
                "新证编号": new_no,
                "有效期至": expiry,
                "办理说明": "值班员凭换发回执在船员档案补录",
            }
        )
        form["scene"]["yu_cert_renewed"] = True
        message = (
            f"已补录 {name} 的新水上证（{new_no}，有效期至 {expiry}），档案资格状态转为有效。"
            f"此前 S24 岸检签收只确认码头设备检查，不授予水上巡检资格；把 {name} 排到水上时段时，"
            f"开工仍须校验新证书与仍有效的时段，并核对第二小时的原占用。"
        )
        self._event(form, _CANONICAL_LABELS["renew_yu_cert"], True, message)
        return True, message

    # ------------------------------------------------------------ 命令：小余 H2
    def _cmd_yu_h2_attempt(self, ctx: CommandContext) -> tuple[bool, str]:
        form = ctx.form
        name = ctx.candidate or "小余"
        slot = "H2"
        reports = self.evaluate(form, ctx.crew, ctx.schedules, ctx.todos, "水上", slot, candidate=name)
        report = reports[0] if reports else None
        sources = report["occupancy"] if report else []
        form["原占用核对"] = {
            "核对时间": self._now(),
            "船员": name,
            "目标时段": slot,
            "占用凭证": sources,
            "结论": None,
        }
        if sources:
            source_text = "；".join(
                f"{item['来源排期']}排期 {item['状态']}（凭证 {item['凭证']}，来源{item['来源类型']}）"
                for item in sources
            )
            form["原占用核对"]["结论"] = "blocked_keep_original_occupancy"
            message = (
                f"安排 {name} 排到第二小时（H2）被受理规则拒绝：核对原占用发现 {name} 的 H2 时段"
                f"已在其他排期实领——{source_text}。已在其他排期实领时段的船员不能被夺用，"
                f"S25 原占用记录与关联船员待办保持不变。"
            )
            self._event(form, _CANONICAL_LABELS["yu_h2_attempt"], False, message)
            return False, message
        if report is None or not report["eligible"]:
            blockers = "；".join(report["blockers"]) if report else "船员档案缺失"
            form["原占用核对"]["结论"] = "blocked_qualification"
            message = f"安排 {name} 第二小时未通过开工校验：{blockers}。"
            self._event(form, _CANONICAL_LABELS["yu_h2_attempt"], False, message)
            return False, message
        # 无跨排期占用且证书有效时的正常补排路径（预置演练数据下不会走到）。
        todo = self._upsert_todo(
            ctx,
            todo_no=f"TODO-S24-WATER-H2-{name}-EXTRA",
            name=name,
            schedule_code=form.get("关联排期") or "S24",
            task_type="水上巡检（第二小时补排）",
            slot=slot,
            plan_time=f"{SCENARIO_DATE} 09:00",
            status="已实领",
            note="补录新证后申请第二小时补排；证书与时段校验通过，且无跨排期占用。",
        )
        form["原占用核对"]["结论"] = "assigned"
        message = f"{name} 第二小时补排受理通过，证书与时段校验有效，占用已同步船员待办 {todo['待办编号']}。"
        self._event(form, _CANONICAL_LABELS["yu_h2_attempt"], True, message)
        return True, message

    # ------------------------------------------------------------ 命令：候补规则
    def _cmd_designate_sub(self, ctx: CommandContext) -> tuple[bool, str]:
        form = ctx.form
        name = (
            ctx.candidate
            or str(ctx.values.get("候补姓名") or ctx.values.get("船员姓名") or "").strip()
            or form.get("正式候补")
            or "老周"
        )
        existing = form.get("正式候补")
        if existing and existing != name:
            message = (
                f"指定正式候补失败：排期 S24 同一排期只能有一位正式候补，当前已指定「{existing}」且在任，"
                f"不能再指定「{name}」；已在其他排期实领时段的船员也不能被夺用为候补。"
            )
            self._event(form, _CANONICAL_LABELS["designate_sub"], False, message)
            return False, message
        if existing == name:
            message = (
                f"S24 的唯一正式候补仍为「{name}」，指定保持有效；候补能否接班以开工时证书有效性与"
                f"时段占用校验为准。"
            )
            self._event(form, _CANONICAL_LABELS["designate_sub"], True, message)
            return True, message
        form["正式候补"] = name
        form.setdefault("候补指定记录", []).append(
            {
                "排期": form.get("关联排期", "S24"),
                "候补": name,
                "指定时间": self._now(),
                "状态": "在任",
                "说明": "同一排期只能有一位正式候补",
            }
        )
        crew_row = self._crew(ctx.crew, name)
        if crew_row is not None:
            crew_row["正式候补"] = True
            crew_row["候补排期"] = form.get("关联排期", "S24")
        message = f"已指定「{name}」为 S24 唯一正式候补；其一次接班仍须通过水上证与时段开工校验。"
        self._event(form, _CANONICAL_LABELS["designate_sub"], True, message)
        return True, message

    def _cmd_substitute_takeover(self, ctx: CommandContext) -> tuple[bool, str]:
        form = ctx.form
        sub = ctx.candidate or form.get("正式候补")
        if not sub:
            message = "正式候补一次接班失败：S24 尚未指定正式候补。"
            self._event(form, _CANONICAL_LABELS["substitute_takeover"], False, message)
            return False, message
        reports = self.evaluate(form, ctx.crew, ctx.schedules, ctx.todos, "水上", "H2", candidate=sub)
        report = reports[0] if reports else None
        if report is None or not report["eligible"]:
            blockers = "；".join(report["blockers"]) if report else "候补档案缺失"
            message = (
                f"正式候补一次接班未获受理规则通过：{sub} 暂时办不了 S24 水上巡检——{blockers}。"
                f"可改走「先签小余独立岸检、等小赵 H1 末到岗接水上」的路径；"
                f"同一排期只能有一位正式候补，且不能夺用已在其他排期实领时段的船员。"
            )
            self._mark_water_pending(form, self.evaluate(form, ctx.crew, ctx.schedules, ctx.todos, "水上", "H2"), message)
            self._event(form, _CANONICAL_LABELS["substitute_takeover"], False, message)
            return False, message
        # 合格正式候补分支：一次接班覆盖仍开放的任务。
        # H1 窗口内接班仍可赶上设备交接（签收岸检）；若 H1 交接已过，则重排错过的交接。
        dock = form["lines"]["DOCK"]
        phase = form.get("scene", {}).get("phase")
        schedule_s24 = self._schedule(ctx.schedules, form.get("关联排期") or "S24")
        if dock.get("state") != "已签收" and phase == "h1_start":
            dock_reports = self.evaluate(form, ctx.crew, ctx.schedules, ctx.todos, "岸检", "H1", candidate=sub)
            dock_report = dock_reports[0] if dock_reports else None
            if dock_report is not None and dock_report["eligible"]:
                now = self._now()
                sign_no = "SIGN-S24-DOCK-SUB-01"
                dock.update(
                    state="已签收", assignee=sub, 签收单号=sign_no, 签收时间=now,
                    cert_check={"校验时间": now, "证书": dock_report["岸检资质"], "校验通过": True}, reason=None,
                )
                if schedule_s24 is not None:
                    seg = self._segment(schedule_s24, "DOCK")
                    if seg is not None:
                        seg.update(state="已签收", assignee=sub, signed=True, 签收单号=sign_no)
                self._upsert_todo(
                    ctx, todo_no=f"TODO-S24-DOCK-H1-{sub}", name=sub,
                    schedule_code=form.get("关联排期") or "S24",
                    task_type="码头设备检查（正式候补一次接班）", slot="H1",
                    plan_time=f"{SCENARIO_DATE} 08:00", status="已签收",
                    note="正式候补一次接班签收岸检，赶上第一小时设备交接。",
                )
        elif dock.get("state") != "已签收":
            dock["state"] = "待重排交接"
            dock["reason"] = "第一小时设备交接窗口已过，按受理规则重排错过的设备交接至 H3"
            if schedule_s24 is not None:
                seg = self._segment(schedule_s24, "DOCK")
                if seg is not None:
                    seg.update(state="待重排交接", 重排时段="H3 第三小时 10:00–11:00")
            self._upsert_todo(
                ctx, todo_no="TODO-S24-HANDOVER-RESCHED", name=sub,
                schedule_code=form.get("关联排期") or "S24",
                task_type="码头设备交接（错过 H1 后重排 H3）", slot="H3",
                plan_time=f"{SCENARIO_DATE} 10:00", status="已实领",
                note="正式候补一次接班后，重排错过的第一小时设备交接。",
            )
        water_ok, water_message = self._assign_water(ctx, sub, report, retry=False, via="正式候补一次接班")
        self._refresh_form_status(form)
        message = f"正式候补 {sub} 一次接班受理成功，并按规则处理岸检与错过的设备交接重排。{water_message}"
        self._event(form, _CANONICAL_LABELS["substitute_takeover"], water_ok, message)
        return water_ok, message

    # ------------------------------------------------------------ 命令：核对/流转
    def _cmd_check_candidates(self, ctx: CommandContext) -> tuple[bool, str]:
        form = ctx.form
        kind = str(ctx.values.get("kind") or "水上")
        slot = str(ctx.values.get("slot") or ("H1" if kind == "岸检" else "H2"))
        reports = self.evaluate(form, ctx.crew, ctx.schedules, ctx.todos, kind, slot)
        form["候补核对"] = {
            "核对时间": self._now(),
            "任务": kind,
            "时段": slot,
            "候选核对": reports,
        }
        eligible = [report["船员姓名"] for report in reports if report["eligible"]]
        blocked = [
            f"{report['船员姓名']}：{'；'.join(report['blockers'])}"
            for report in reports if not report["eligible"]
        ]
        message = (
            f"候补核对完成（{kind}·{slot}）：当前可办理＝{('、'.join(eligible) or '无')}；"
            f"暂时办不了＝{'；'.join(blocked) if blocked else '无'}。"
        )
        self._event(form, _CANONICAL_LABELS["check_candidates"], True, message)
        return True, message

    def _cmd_submit(self, ctx: CommandContext) -> tuple[bool, str]:
        form = ctx.form
        form["status"] = "办理中"
        form["pending"] = True
        message = f"空岗补班受理单 {form.get('受理单号')} 已提交受理，进入补班办理流程。"
        self._event(form, _CANONICAL_LABELS["submit"], True, message)
        return True, message

    def _cmd_withdraw(self, ctx: CommandContext) -> tuple[bool, str]:
        form = ctx.form
        form["status"] = "已撤回"
        form["pending"] = False
        form["abnormal"] = True
        message = (
            f"空岗补班受理单 {form.get('受理单号')} 已撤回；此前已同步到船员待办的占用记录保留，"
            f"需由值班员另行核对，不会自动夺用或删除。"
        )
        self._event(form, _CANONICAL_LABELS["withdraw"], True, message)
        return True, message

    # ------------------------------------------------------------ 态势/重置
    def snapshot(self) -> dict[str, Any]:
        forms = store.rows(self.MODULE)
        form = next((row for row in forms if row.get("关联排期") == "S24"), forms[0] if forms else None)
        crew = store.rows("crew")
        schedules = store.rows("schedule")
        todos = store.rows("todo")
        checks: dict[str, list[dict[str, Any]]] = {}
        if form is not None:
            checks["水上"] = self.evaluate(form, crew, schedules, todos, "水上", "H2")
            checks["岸检"] = self.evaluate(form, crew, schedules, todos, "岸检", "H1")
        return {
            "ok": True,
            "date": SCENARIO_DATE,
            "slots": SLOTS,
            "forms": forms,
            "crew": crew,
            "schedules": schedules,
            "todos": todos,
            "checks": checks,
        }

    def candidate_report(self, form_id: int, kind: str = "水上", slot: str = "H2") -> dict[str, Any]:
        forms = store.rows(self.MODULE)
        form = next((row for row in forms if int(row.get("id", 0)) == int(form_id)), None)
        if form is None:
            return {"ok": False, "message": f"{self.ENTITY} {form_id} 不存在或已归档"}
        reports = self.evaluate(
            form, store.rows("crew"), store.rows("schedule"), store.rows("todo"), kind, slot
        )
        return {"ok": True, "form_id": form_id, "kind": kind, "slot": slot, "candidates": reports}

    def reset_scenario(self) -> dict[str, Any]:
        """把 S24 演练的四个模块恢复到种子初始态，便于重复验收。"""
        from app.seed import SEED_ROWS

        with store.transaction() as db:
            for module in ("vacancy", "todo", "crew", "schedule"):
                store.save(db, module, [dict(row) for row in SEED_ROWS[module]])
        return self.snapshot()


vacancy_service = VacancyService()
