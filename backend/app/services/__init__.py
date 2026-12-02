"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.beacon import BeaconService
from app.services.waterway import WaterwayService
from app.services.route import RouteService
from app.services.schedule import ScheduleService
from app.services.crew import CrewService
from app.services.inspection import InspectionService
from app.services.maintenance import MaintenanceService
from app.services.fault import FaultService
from app.services.sparepart import SparepartService
from app.services.weather import WeatherService
from app.services.vessel import VesselService
from app.services.notice import NoticeService
from app.services.light import LightService
from app.services.power import PowerService
from app.services.signal import SignalService
from app.services.position import PositionService
from app.services.tower import TowerService
from app.services.battery import BatteryService
from app.services.panel import PanelService
from app.services.commcheck import CommcheckService
from app.services.todo import TodoService
from app.services.vacancy import VacancyService, vacancy_service

SERVICES: dict[str, BaseModuleService] = {
    "beacon": BeaconService(),
    "waterway": WaterwayService(),
    "route": RouteService(),
    "schedule": ScheduleService(),
    "crew": CrewService(),
    "inspection": InspectionService(),
    "maintenance": MaintenanceService(),
    "fault": FaultService(),
    "sparepart": SparepartService(),
    "weather": WeatherService(),
    "vessel": VesselService(),
    "notice": NoticeService(),
    "light": LightService(),
    "power": PowerService(),
    "signal": SignalService(),
    "position": PositionService(),
    "tower": TowerService(),
    "battery": BatteryService(),
    "panel": PanelService(),
    "commcheck": CommcheckService(),
    # 空岗登记 / 空岗巡检补班受理单（主 key 为 vacancy，另挂两个常见别名）
    "vacancy": vacancy_service,
    "vacant": vacancy_service,
    "vacancy-order": vacancy_service,
    # 船员待办：实际占用时段的同步落点
    "todo": TodoService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
