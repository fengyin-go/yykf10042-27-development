/** 空岗登记控制台：S24 补班受理单态势快照与演练重置。 */
import { request } from './client'
import type { EntryRow } from '@/data/types'

export type Slot = { code: string; label: string; window: string; note?: string }

export type TaskLine = {
  code: string
  name: string
  kind: string
  slot: string
  slot_label?: string
  requirement?: string
  assignee?: string | null
  计划承办人?: string
  计划接班人?: string
  state: string
  签收单号?: string | null
  签收时间?: string | null
  接班时间?: string | null
  cert_check?: Record<string, unknown> | null
  开工校验?: Record<string, unknown> | null
  reason?: string | null
}

export type VacancyEvent = {
  seq: number
  时间: string
  阶段: string
  动作: string
  ok: boolean
  消息: string
}

export type CandidateReport = {
  船员姓名: string
  班组: string
  角色: string
  正式候补: boolean
  候补排期: string
  岸检资质: string
  水上证状态: string
  水上证有效: boolean
  水上证有效期至: string
  到岗状态: string
  核对阶段: string
  任务: string
  时段: string
  eligible: boolean
  blockers: string[]
  occupancy: { 来源排期: string; 凭证: string; 状态: string; 来源类型: string }[]
}

export type VacancyForm = EntryRow & {
  受理单号: string
  关联排期: string
  空岗来源: string
  值班员: string
  空岗时段: string
  承办进度: string
  scene: { phase: string; phase_label: string; date: string; yu_cert_renewed: boolean }
  slots: Slot[]
  lines: Record<string, TaskLine>
  正式候补: string | null
  候补指定记录: { 排期: string; 候补: string; 指定时间: string; 状态: string; 说明?: string }[]
  候补核对: { 核对时间: string; 任务: string; 时段: string; 结论: string; 候选核对?: CandidateReport[] } | null
  原占用核对: { 核对时间: string; 船员: string; 目标时段: string; 占用凭证: CandidateReport['occupancy']; 结论: string | null } | null
  events: VacancyEvent[]
}

export type ScenarioCrew = EntryRow & {
  船员姓名: string
  所属班组: string
  角色?: string
  岸检资质?: string
  水上证状态?: string
  水上证有效?: boolean
  水上证编号?: string
  水上证有效期至?: string
  到岗状态?: string
  全天在岗?: boolean
  正式候补?: boolean
  候补排期?: string
}

export type ScheduleSegment = {
  code: string
  name: string
  kind: string
  slot: string
  slot_label?: string
  requirement?: string
  assignee?: string | null
  state: string
  signed?: boolean
  签收单号?: string | null
  开工校验?: Record<string, unknown> | null
  缺少资格原因?: string | null
  重排时段?: string
}

export type ScenarioSchedule = EntryRow & {
  登记编号: string
  计划日期: string
  巡检路线: string
  船员班组: string
  预计耗时: string
  任务分段?: ScheduleSegment[]
}

export type ScenarioTodo = EntryRow & {
  待办编号: string
  船员姓名: string
  关联排期: string
  任务类型: string
  占用时段: string
  时段代码?: string
  计划时间: string
  来源受理单: string
  备注: string
}

export type VacancySnapshot = {
  ok: boolean
  date: string
  slots: Slot[]
  forms: VacancyForm[]
  crew: ScenarioCrew[]
  schedules: ScenarioSchedule[]
  todos: ScenarioTodo[]
  checks: Record<string, CandidateReport[]>
}

export async function loadVacancySnapshot(): Promise<VacancySnapshot> {
  const response = await request('/api/vacancy-console/snapshot')
  if (!response.ok) throw new Error('空岗补班态势读取失败')
  return (await response.json()) as VacancySnapshot
}

export async function resetVacancyScenario(): Promise<VacancySnapshot> {
  const response = await request('/api/vacancy-console/reset', { method: 'POST' })
  if (!response.ok) throw new Error('演练数据重置失败')
  return (await response.json()) as VacancySnapshot
}
