# 航标巡检调度中心

接收巡检任务请求，分配可过期的航道巡检租约并核对完成回执与设备状态上报。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部通用模块共享工作台
│   ├── src/views/VacancyView.vue        空岗登记控制台（S24 补班受理单）
│   ├── src/data/modules.ts              22个业务模块配置
│   ├── src/api/              统一请求封装（含 vacancy 态势接口）
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/vacancy.py   空岗控制台快照/候补核对/命令/重置接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/vacancy.py 空岗补班受理单受理规则与跨模块同步
│   ├── app/services/todo.py     船员待办（实际占用时段同步落点）
│   ├── app/scenario_data.py     S24 演练场景数据（人物/证书/占用/排期）
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          SQLite 数据仓库与示例/场景种子
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 航标登记 | `beacon` | 航标 | 航标编号、航标类型、安装位置 |
| 航段划分 | `waterway` | 航段 | 航段名称、起点坐标、终点坐标 |
| 巡检路线 | `route` | 巡检路线 | 路线名称、包含航段、巡检周期 |
| 巡检排期 | `schedule` | 巡检排期 | 计划日期、巡检路线、船员班组 |
| 空岗登记 | `vacancy` | 空岗补班受理单 | 受理单号、关联排期、空岗来源、岸检/水上分段、候补核对、事件留痕 |
| 船员档案 | `crew` | 船员 | 船员姓名、技术等级、岸检/水上证书状态与有效期、所属班组、到岗状态 |
| 船员待办 | `todo` | 船员待办 | 待办编号、船员、关联排期、任务类型、占用时段、状态、来源受理单 |
| 巡检报告 | `inspection` | 巡检报告 | 报告日期、巡检路线、巡检结果 |
| 维修记录 | `maintenance` | 维修记录 | 维修日期、维修内容、更换部件 |
| 故障上报 | `fault` | 故障上报 | 故障时间、故障现象、影响范围 |
| 备件管理 | `sparepart` | 备件 | 备件名称、规格型号、现有数量 |
| 气象记录 | `weather` | 气象记录 | 记录日期、风速风向、浪高等级 |
| 船舶轨迹 | `vessel` | 船舶轨迹 | 船舶名称、轨迹时间、途经航段 |
| 航行通告 | `notice` | 航行通告 | 通告编号、发布单位、发布时间 |
| 灯光检测 | `light` | 灯光检测 | 检测日期、光强读数、闪烁频率 |
| 电源状态 | `power` | 电源状态 | 航标编号、电池电压、太阳能板功率 |
| 信号测试 | `signal` | 信号测试 | 测试时间、信号频率、信号强度 |
| 浮标定位 | `position` | 浮标定位 | 浮标编号、当前经度、当前纬度 |
| 塔台巡检 | `tower` | 塔台巡检 | 塔台编号、结构评估、防腐状态 |
| 电池日志 | `battery` | 电池日志 | 电池编号、安装日期、预期寿命 |
| 太阳能板 | `panel` | 太阳能板 | 板体编号、额定功率、清洁日期 |
| 通信检查 | `commcheck` | 通信检查 | 检查时间、通信设备、信号质量 |

## 约定

- 通用模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由；`vacancy` 空岗登记使用定制控制台 `VacancyView.vue`（路由 `/vacancy`），同时仍注册在通用模块表与资源路由上。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`；业务校验不通过时 HTTP 仍为 200、`ok=false` 并带回可读原因，受理单上的缺因与事件留痕照常落盘。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## S24 空岗巡检补班演练

种子数据在服务首次启动时写入（`app/scenario_data.py`，与通用样例同库）：

- **S24**：原夜班撤出，剩余两项可分开办理的任务——`DOCK` 码头设备检查（岸检，H1 第一小时，须赶上设备交接，可独立验收）与 `WATER` 水上巡检（H2 第二小时，开工须校验有效水上证与仍有效时段）；补班入口是同一张受理单 **VAC-S24-01**。
- **小余**：岸检资质有效、H1 在岗；水上证换发中（首小时不可用）；H2 已被排期 **S25** 实领（船员待办 `TODO-YU-H2-S25`）。
- **小赵**：水上证 `WATER-ZHAO-02` 有效（至 2027-06-30），第一小时结束（H1 末）到岗，可接 H2 水上巡检。
- **老周**：S24 唯一指定正式候补，持岸检证但水上证已于 2026-08-31 过期，不能独立下水。
- **老吴**：持有效水上证的正式候补（S26），但 H2 已在 **S26** 实领（`TODO-WU-H2-S26`），不能被 S24 夺用。

受理规则（`app/services/vacancy.py`）：

1. 首小时 `试办岸检`：校验岸检资质与 H1 占用后由小余独立签收，同步 S24 分段与船员待办 `TODO-S24-DOCK-H1-小余`；**岸检签收不授予水上巡检资格**。
2. 首小时 `水上开工`：逐个核对证书有效性、到岗、时段有效性与跨排期实领占用；没有可独立下水且时段空闲的正式候补时，水上段保持 `待派`，并在受理单 `lines.WATER.reason` 与 `候补核对` 中保留每名候补暂时办不了的原因。
3. `指定正式候补` 强制**同一排期只能有一位正式候补**（S24 已指定老周，再指定老吴被拒）；`正式候补一次接班` 仅在该候补通过水上开工校验时成功，并在 H1 交接已过时重排设备交接（H3 待办）。
4. `小赵到岗` 推进场景后，`重试水上接班`（原单重试）校验小赵证书与 H2 时段后接班，同步待办 `TODO-S24-WATER-H2-小赵` 与 S24 水上分段，单据转为 `已补齐`。
5. `补录小余新证` 把小余水上证补录为有效（`SW-YU-2026-NEW-12`，至 2028-12-02）并留证书变更记录；随后 `安排小余第二小时` 仍被 S25 的 H2 原占用拒绝（`blocked_keep_original_occupancy`），S25 排期与待办原记录保持不变。

接口通道：

- 主通道（与前端按钮、验收脚本同路径）：`POST /api/vacancy/{id}/actions`，body `{"action": "试办岸检|水上开工|小赵到岗|重试水上接班|补录小余新证|安排小余第二小时|核对候补|指定正式候补|正式候补一次接班", "values": {"candidate": "小赵", "候补姓名": "老吴", ...}}`；动作名支持中文别名与「水上开工-老周」这类带人名写法。`/api/vacant`、`/api/vacancy-order` 是同一服务的兼容别名。
- 控制台：`GET /api/vacancy-console/snapshot`（受理单/船员/排期/待办/候选核对全量态势）、`GET /api/vacancy-console/forms/{id}/candidates?kind=水上&slot=H2`、`POST /api/vacancy-console/forms/{id}/commands`、`POST /api/vacancy-console/reset`（恢复首小时初始态，便于重复验收）。
- 巡检排期行也提供 `办理岸检（空岗单）`、`办理水上接班（空岗单）` 动作，内部委派给同一受理单流程；船员档案行提供 `补录证书`、`登记到岗` 动作。
- 前端控制台 `http://127.0.0.1:5173/vacancy` 提供脚本步骤清单、任务分段、候选阻断表、船员证书、同步待办、排期分段与事件留痕，按钮沿用 `data-testid="action-{id}-{动作名}"` 约定。

重复演练可直接调用 `POST /api/vacancy-console/reset`，或删除 `backend/runtime/workbench.sqlite3`（也可用环境变量 `WORKBENCH_DB` 指定库文件）后重启后端。
