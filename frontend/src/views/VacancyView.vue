<template>
  <section class="page vacancy-page" data-module="vacancy">
    <header class="page-head">
      <div>
        <h2>空岗登记 · 空岗巡检补班受理单</h2>
        <p class="page-desc">
          值班员对 S24 原夜班撤出后的空岗巡检开立补班受理单：同一单据办理码头设备检查（岸检）签收与水上巡检接班，
          开工校验证书和仍有效的时段，候补资格、同一排期唯一候补、跨排期实领占用全部留痕并同步船员待办。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记空岗
        </button>
        <button class="btn" data-testid="vac-refresh" type="button" @click="reload">刷新态势</button>
        <button class="btn ghost" data-testid="vac-reset" type="button" @click="onReset">重置演练数据</button>
      </div>
    </header>

    <p
      v-if="message"
      class="vac-message"
      :class="message.ok ? 'is-ok' : 'is-bad'"
      role="status"
      data-testid="vac-message"
      :data-ok="String(message.ok)"
    >
      {{ message.text }}
    </p>
    <p v-if="loadError" class="error-text" role="alert">{{ loadError }}</p>

    <article class="panel script-panel" data-testid="vac-script">
      <h3>验收演练脚本（全部动作作用于同一张原单 VAC-S24-01）</h3>
      <ol class="script-steps">
        <li
          v-for="step in steps"
          :key="step.key"
          class="script-step"
          :class="{ done: step.done }"
          :data-testid="`script-step-${step.key}`"
          :data-done="String(step.done)"
        >
          <span class="step-dot">{{ step.done ? '✓' : step.index }}</span>
          <div class="step-text">
            <strong>{{ step.title }}</strong>
            <small>{{ step.detail }}</small>
          </div>
        </li>
      </ol>
    </article>

    <p v-if="!snapshot" class="panel loading-panel" role="status">正在读取空岗补班态势…</p>

    <template v-else-if="form">
      <div class="phase-bar">
        <span class="phase-badge" data-testid="vac-phase">{{ form.scene.phase_label }}</span>
        <span v-for="slot in snapshot.slots" :key="slot.code" class="slot-chip">
          {{ slot.code }} · {{ slot.label }} {{ slot.window }}<em v-if="slot.note">（{{ slot.note }}）</em>
        </span>
        <span class="form-status" :data-status="form.status" data-testid="vac-form-status">
          单据状态：{{ form.status }}
        </span>
      </div>

      <div class="vac-grid">
        <div class="vac-main">
          <article class="panel form-card" :data-testid="`row-${form.id}`" :data-status="form.status">
            <header class="card-head">
              <div>
                <h3>
                  {{ form.受理单号 }}
                  <span class="muted">关联排期 {{ form.关联排期 }} · {{ form.空岗来源 }}</span>
                </h3>
                <p class="muted meta-line">值班员：{{ form.值班员 }} ｜ 空岗时段：{{ form.空岗时段 }}</p>
              </div>
              <span class="status-pill" :data-status="form.status">{{ form.status }}</span>
            </header>
            <p class="progress-line" data-testid="vac-progress">{{ form.承办进度 }}</p>

            <div class="line-grid">
              <article
                v-for="line in taskLines"
                :key="line.code"
                class="line-card"
                :data-testid="`line-${line.code}`"
                :data-state="line.state"
              >
                <div class="line-head">
                  <span class="kind-tag" :class="line.kind === '岸检' ? 'kind-shore' : 'kind-water'">{{ line.kind }}</span>
                  <strong>{{ line.name }}</strong>
                  <span class="line-state" :data-state="line.state">{{ line.state }}</span>
                </div>
                <dl class="line-meta">
                  <dt>时段</dt>
                  <dd>{{ line.slot_label || line.slot }}</dd>
                  <dt>作业要求</dt>
                  <dd>{{ line.requirement }}</dd>
                  <dt>承办人</dt>
                  <dd>{{ line.assignee || '—（原时段待派）' }}</dd>
                  <template v-if="line.cert_check">
                    <dt>签收核验</dt>
                    <dd class="check-ok">{{ line.cert_check['证书'] }} · 校验通过 ✓</dd>
                  </template>
                  <template v-if="line.开工校验">
                    <dt>开工校验</dt>
                    <dd class="check-ok">
                      证书 ✓ / 时段仍有效 ✓<br />
                      <small>{{ line.开工校验['证书校验'] }}；{{ line.开工校验['时段校验'] }}</small>
                    </dd>
                  </template>
                  <template v-if="line.reason">
                    <dt>缺少资格原因</dt>
                    <dd class="reason-text" data-testid="vac-water-reason">{{ line.reason }}</dd>
                  </template>
                </dl>
              </article>
            </div>

            <div class="action-bar-title">值班员从同一空岗单提交接班（动作名与验收脚本一致）</div>
            <div class="action-grid">
              <button
                v-for="btn in actionButtons"
                :key="btn.key"
                type="button"
                class="btn"
                :class="{ primary: btn.primary }"
                :data-testid="`action-${form.id}-${btn.action}`"
                :data-vac-action="btn.key"
                :disabled="busyKey === btn.key"
                @click="runCommand(btn)"
              >
                {{ busyKey === btn.key ? '办理中…' : btn.action }}
              </button>
              <label class="designate-pick">
                <span>指定正式候补（同一排期仅一位）</span>
                <select v-model="designateName" data-testid="vac-designate-name">
                  <option v-for="name in designateOptions" :key="name" :value="name">{{ name }}</option>
                </select>
              </label>
            </div>
          </article>

          <article class="panel">
            <header class="card-head">
              <h3>候补为何暂时办不了 · 水上 H2 开工核对</h3>
              <button
                type="button"
                class="btn"
                data-testid="vac-btn-check"
                :disabled="busyKey === 'check'"
                @click="runCommand(checkButton)"
              >
                核对候补
              </button>
            </header>
            <div class="table-scroll">
              <table class="data-table candidate-table">
                <thead>
                  <tr>
                    <th>船员</th><th>角色/班组</th><th>水上证</th><th>到岗状态</th><th>H2 时段占用</th><th>核对结论</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="r in waterReports"
                    :key="r.船员姓名"
                    :data-testid="`vac-candidate-${r.船员姓名}`"
                    :data-eligible="String(r.eligible)"
                  >
                    <td>
                      <strong>{{ r.船员姓名 }}</strong>
                      <small v-if="r.正式候补">（{{ r.候补排期 }}正式候补）</small>
                    </td>
                    <td>{{ r.角色 }}<br /><small class="muted">{{ r.班组 }}</small></td>
                    <td>
                      <span class="badge" :class="r.水上证有效 ? 'badge-ok' : 'badge-bad'">{{ r.水上证状态 }}</span>
                      <small v-if="r.水上证有效期至" class="block">有效期至 {{ r.水上证有效期至 }}</small>
                    </td>
                    <td><small>{{ r.到岗状态 }}</small></td>
                    <td>
                      <span v-if="!r.occupancy.length" class="badge badge-ok">时段空闲</span>
                      <span v-else class="badge badge-bad">
                        {{ r.occupancy.map((o) => `${o.来源排期}·${o.状态}`).join('；') }}
                      </span>
                    </td>
                    <td>
                      <span v-if="r.eligible" class="badge badge-ok">满足开工规则，可办理</span>
                      <ul v-else class="blocker-list">
                        <li v-for="(b, i) in r.blockers" :key="i">{{ b }}</li>
                      </ul>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </article>

          <article class="panel">
            <header class="card-head"><h3>受理单办理留痕（事件流）</h3></header>
            <ol class="event-log" data-testid="vac-event-log">
              <li v-for="ev in [...form.events].reverse()" :key="ev.seq" :class="{ 'event-bad': !ev.ok }">
                <span class="ev-seq">#{{ ev.seq }}</span>
                <span class="ev-meta">{{ ev.时间 }} ｜ {{ ev.阶段 }} ｜ {{ ev.动作 }} ｜ {{ ev.ok ? '成功' : '未通过' }}</span>
                <span class="ev-msg">{{ ev.消息 }}</span>
              </li>
            </ol>
          </article>
        </div>

        <aside class="vac-side">
          <article class="panel">
            <h3>船员档案 · 证书与班组</h3>
            <div class="table-scroll">
              <table class="data-table compact">
                <thead>
                  <tr><th>船员</th><th>班组</th><th>岸检资质</th><th>水上证</th><th>到岗</th></tr>
                </thead>
                <tbody>
                  <tr v-for="c in scenarioCrew" :key="c.id" :data-testid="`vac-crew-${c.船员姓名}`">
                    <td>
                      <strong>{{ c.船员姓名 }}</strong>
                      <small v-if="c.正式候补" class="block">正式候补·{{ c.候补排期 }}</small>
                    </td>
                    <td><small>{{ c.所属班组 }}</small></td>
                    <td><span class="badge" :class="c.岸检资质 === '有效' ? 'badge-ok' : 'badge-muted'">{{ c.岸检资质 || '—' }}</span></td>
                    <td>
                      <span class="badge" :class="c.水上证有效 ? 'badge-ok' : 'badge-bad'">{{ c.水上证状态 || '无记录' }}</span>
                    </td>
                    <td><small>{{ c.到岗状态 || '—' }}</small></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </article>

          <article class="panel">
            <h3>关联船员待办 · 实际占用时段同步</h3>
            <div class="table-scroll">
              <table class="data-table compact" data-testid="vac-todo-table">
                <thead>
                  <tr><th>待办</th><th>船员 / 排期</th><th>占用时段</th><th>状态</th><th>来源受理单</th></tr>
                </thead>
                <tbody>
                  <tr v-for="t in snapshot.todos" :key="t.id" :data-testid="`vac-todo-row-${t.id}`" :data-status="t.status">
                    <td>{{ t.待办编号 }}<br /><small class="muted">{{ t.任务类型 }}</small></td>
                    <td>{{ t.船员姓名 }}<br /><small class="muted">{{ t.关联排期 }}</small></td>
                    <td><small>{{ t.占用时段 }}</small></td>
                    <td><span class="status-pill small" :data-status="t.status">{{ t.status }}</span></td>
                    <td><small>{{ t.来源受理单 }}</small></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </article>

          <article class="panel">
            <h3>巡检排期分段（S24 / S25 / S26）</h3>
            <div v-for="s in scenarioSchedules" :key="s.id" class="sched-card" :data-testid="`vac-schedule-${s.登记编号}`">
              <div class="sched-head"><strong>{{ s.登记编号 }}</strong> · <span class="muted">{{ s.巡检路线 }}</span></div>
              <div
                v-for="g in s.任务分段 || []"
                :key="g.code"
                class="seg-row"
                :data-testid="`vac-seg-${g.code}`"
              >
                <span class="kind-tag" :class="g.kind === '岸检' ? 'kind-shore' : 'kind-water'">{{ g.kind }}</span>
                <span class="seg-name">{{ g.name }}（{{ g.slot }}）</span>
                <span class="status-pill small" :data-status="g.state">
                  {{ g.state }}{{ g.assignee ? '·' + g.assignee : '' }}
                </span>
              </div>
            </div>
          </article>
        </aside>
      </div>
    </template>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记空岗 · {{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input
            v-model="createValues[field]"
            :data-testid="`create-${field}`"
            :required="meta.fields.slice(0, 3).includes(field)"
          />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { createEntry, moduleMeta, runAction } from '@/api/backend-service'
import {
  loadVacancySnapshot,
  resetVacancyScenario,
  type VacancyForm,
  type VacancySnapshot,
} from '@/api/vacancy'

const meta = moduleMeta('vacancy')
const snapshot = ref<VacancySnapshot | null>(null)
const loadError = ref('')
const message = ref<{ ok: boolean; text: string } | null>(null)
const busyKey = ref('')
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const designateName = ref('老周')

const designateOptions = ['老周', '老吴', '小赵', '小余']

type ActionButton = {
  key: string
  action: string
  primary?: boolean
  values?: Record<string, unknown>
}

const actionButtons: ActionButton[] = [
  { key: 'shore', action: '试办岸检', primary: true },
  { key: 'water-start', action: '水上开工' },
  { key: 'arrive', action: '小赵到岗' },
  { key: 'retry', action: '重试水上接班', values: { candidate: '小赵' } },
  { key: 'renew-yu', action: '补录小余新证' },
  { key: 'yu-h2', action: '安排小余第二小时' },
  { key: 'check', action: '核对候补' },
  { key: 'designate', action: '指定正式候补' },
  { key: 'sub-takeover', action: '正式候补一次接班' },
  { key: 'withdraw', action: '撤回受理单' },
]

const checkButton: ActionButton = { key: 'check', action: '核对候补' }

const form = computed<VacancyForm | null>(() => {
  const forms = snapshot.value?.forms ?? []
  return forms.find((item) => item.关联排期 === 'S24') ?? forms[0] ?? null
})
const formId = computed(() => form.value?.id ?? 1)
const taskLines = computed(() => (form.value ? Object.values(form.value.lines) : []))
const waterReports = computed(() => snapshot.value?.checks?.['水上'] ?? [])
const scenarioCrew = computed(() =>
  (snapshot.value?.crew ?? []).filter((c) => c.场景 === 'S24' || ['小余', '小赵', '老周', '老吴'].includes(c.船员姓名)),
)
const scenarioSchedules = computed(() =>
  (snapshot.value?.schedules ?? []).filter((s) => ['S24', 'S25', 'S26'].includes(s.登记编号)),
)

const steps = computed(() => {
  const f = form.value
  const events = f?.events ?? []
  const waterFailed = events.some((e) => e.动作 === '水上开工' && !e.ok)
  const arrived = f?.scene.phase === 'zhao_arrived' || f?.lines.WATER?.assignee === '小赵'
  const waterDone = f?.lines.WATER?.state === '已接班'
  const certRenewed = Boolean(f?.scene.yu_cert_renewed)
  const yuBlocked = f?.原占用核对?.结论 === 'blocked_keep_original_occupancy'
  return [
    { key: 'register', index: 1, title: '空岗登记 S24', detail: '值班员开立补班受理单 VAC-S24-01', done: Boolean(f) },
    { key: 'shore', index: 2, title: '首小时试办岸检', detail: '小余独立签收码头设备检查，赶上 H1 设备交接', done: f?.lines.DOCK?.state === '已签收' },
    { key: 'water-fail', index: 3, title: '水上开工核对候补', detail: '无独立下水的合格正式候补，原时段待派并保留缺因', done: waterFailed },
    { key: 'arrive', index: 4, title: '小赵第一小时结束到岗', detail: '登记到岗，水上证有效', done: Boolean(arrived) },
    { key: 'retry', index: 5, title: '从原单重试水上接班', detail: '小赵接 H2 水上巡检，证书＋时段开工校验，同步待办', done: Boolean(waterDone && f?.lines.WATER?.assignee === '小赵') },
    { key: 'renew', index: 6, title: '补录小余新水上证', detail: '档案补录新证；岸检签收不授予水上资格', done: certRenewed },
    { key: 'yu-h2', index: 7, title: '尝试小余排第二小时', detail: '核对 S25 原占用：已实领时段不能夺用', done: Boolean(yuBlocked) },
  ]
})

async function reload() {
  loadError.value = ''
  try {
    snapshot.value = await loadVacancySnapshot()
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : '空岗态势读取失败'
  }
}

async function runCommand(btn: ActionButton) {
  if (!form.value || busyKey.value) return
  busyKey.value = btn.key
  message.value = null
  const values = btn.key === 'designate'
    ? { 候补姓名: designateName.value }
    : (btn.values ?? {})
  try {
    const result = await runAction('vacancy', formId.value, btn.action, values)
    message.value = { ok: result.ok, text: result.message }
    await reload()
  } catch (error) {
    message.value = { ok: false, text: error instanceof Error ? error.message : '操作失败' }
  } finally {
    busyKey.value = ''
  }
}

async function onReset() {
  busyKey.value = 'reset'
  message.value = null
  try {
    snapshot.value = await resetVacancyScenario()
    designateName.value = '老周'
    message.value = { ok: true, text: 'S24 演练数据已重置为首小时开始时的初始状态，可按脚本重新验收。' }
  } catch (error) {
    message.value = { ok: false, text: error instanceof Error ? error.message : '重置失败' }
  } finally {
    busyKey.value = ''
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  message.value = null
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  message.value = null
  try {
    const result = await createEntry('vacancy', createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    message.value = { ok: true, text: result.message }
    await reload()
  } catch (error) {
    message.value = { ok: false, text: error instanceof Error ? error.message : '登记失败' }
  } finally {
    creating.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
.vacancy-page { --vac-green: #175849; --vac-amber: #ab6e29; --vac-red: #b42318; --vac-blue: #1f6feb; }
.panel {
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 10px;
  padding: 14px 16px;
  margin-bottom: 14px;
}
.panel h3 { margin: 0 0 10px; font-size: 15px; color: #192e27; }
.muted { color: var(--muted, #50665e); font-weight: 400; }
.block { display: block; }
.loading-panel { color: var(--muted, #50665e); }

.vac-message {
  margin: 10px 0;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.7;
  border: 1px solid;
  white-space: pre-wrap;
}
.vac-message.is-ok { background: #ecf7ef; border-color: #b7e0c2; color: #16503a; }
.vac-message.is-bad { background: #fdf1f0; border-color: #f3c2bd; color: #912018; }

.script-panel { background: linear-gradient(180deg, #fbfdf9, #fff); }
.script-steps { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 8px; }
.script-step { display: flex; gap: 10px; align-items: flex-start; padding: 8px 10px; border: 1px solid #e2e8e2; border-radius: 8px; background: #f7f9f6; }
.script-step.done { border-color: #9cc7a8; background: #eef7f0; }
.step-dot {
  flex: 0 0 24px; height: 24px; width: 24px; border-radius: 50%;
  display: grid; place-items: center; font-size: 12px; font-weight: 700;
  background: #d7e0d8; color: #41564b;
}
.script-step.done .step-dot { background: #2f8f5b; color: #fff; }
.step-text strong { display: block; font-size: 13px; }
.step-text small { display: block; color: var(--muted, #50665e); line-height: 1.5; margin-top: 2px; }

.phase-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 14px; }
.phase-badge { background: #173c32; color: #e7f2ea; border-radius: 999px; padding: 6px 14px; font-size: 13px; font-weight: 700; }
.slot-chip { background: #fff; border: 1px solid var(--border, #cfdbd5); border-radius: 999px; padding: 5px 12px; font-size: 12px; color: #344e40; }
.slot-chip em { font-style: normal; color: var(--muted, #50665e); }
.form-status { margin-left: auto; font-size: 13px; font-weight: 700; color: #344e40; }

.vac-grid { display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(320px, 1fr); gap: 14px; align-items: start; }
.vac-side { display: flex; flex-direction: column; gap: 0; }
@media (max-width: 1100px) { .vac-grid { grid-template-columns: 1fr; } }

.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; margin-bottom: 8px; }
.card-head h3 { margin-bottom: 2px; }
.meta-line { font-size: 12px; margin: 2px 0 0; }
.progress-line { margin: 6px 0 12px; padding: 8px 10px; background: #f2f6f1; border-left: 3px solid #708c70; border-radius: 4px; font-size: 13px; line-height: 1.6; }

.status-pill { display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; background: #e6ede7; color: #344e40; white-space: nowrap; }
.status-pill.small { padding: 2px 8px; font-size: 11px; }
.status-pill[data-status='已补齐'] { background: #dcf3e4; color: #166534; }
.status-pill[data-status='部分受理'] { background: #fdf0dc; color: #8a5310; }
.status-pill[data-status='已撤回'] { background: #fde2e0; color: #912018; }
.status-pill[data-status='已签收'], .status-pill[data-status='已完成'] { background: #dcf3e4; color: #166534; }
.status-pill[data-status='已实领'], .status-pill[data-status='已接班'] { background: #e0ecff; color: #1d4ed8; }
.status-pill[data-status='待派'], .status-pill[data-status='待办理'], .status-pill[data-status='待执行'] { background: #eceff1; color: #52606d; }
.status-pill[data-status='待重排交接'] { background: #fdf0dc; color: #8a5310; }

.line-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 12px; }
@media (max-width: 720px) { .line-grid { grid-template-columns: 1fr; } }
.line-card { border: 1px solid var(--border, #cfdbd5); border-radius: 8px; padding: 10px 12px; background: #fcfdfb; }
.line-card[data-state='已签收'], .line-card[data-state='已接班'] { border-color: #9cc7a8; background: #f4faf6; }
.line-card[data-state='待派'] { border-color: #e3c9a8; background: #fdfaf4; }
.line-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }
.line-state { margin-left: auto; font-size: 12px; font-weight: 700; color: #52606d; }
.line-card[data-state='已签收'] .line-state, .line-card[data-state='已接班'] .line-state { color: #166534; }
.line-card[data-state='待派'] .line-state { color: #8a5310; }
.kind-tag { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-weight: 700; }
.kind-shore { background: #e7efe4; color: #3f5f3a; }
.kind-water { background: #e2edf7; color: #1c4e80; }
.line-meta { display: grid; grid-template-columns: 64px 1fr; gap: 4px 8px; margin: 0; font-size: 12.5px; line-height: 1.6; }
.line-meta dt { color: var(--muted, #50665e); }
.line-meta dd { margin: 0; }
.check-ok { color: #166534; }
.reason-text { color: #912018; background: #fdf1f0; border-radius: 6px; padding: 6px 8px; }

.action-bar-title { font-size: 12px; color: var(--muted, #50665e); margin: 4px 0 8px; }
.action-grid { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.action-grid .btn { min-height: 38px; padding: 7px 12px; font-size: 13px; }
.designate-pick { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted, #50665e); margin-left: auto; }
.designate-pick select { padding: 7px 8px; border: 1px solid #9eafa4; border-radius: 6px; font: inherit; }

.badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11.5px; font-weight: 700; white-space: normal; }
.badge-ok { background: #dcf3e4; color: #166534; }
.badge-bad { background: #fde2e0; color: #912018; }
.badge-muted { background: #eceff1; color: #52606d; }
.blocker-list { margin: 0; padding-left: 16px; color: #912018; font-size: 12px; line-height: 1.6; }
.data-table.compact th, .data-table.compact td { padding: 7px 8px; font-size: 12.5px; }
.candidate-table td { vertical-align: top; }

.event-log { list-style: none; margin: 0; padding: 0; max-height: 320px; overflow-y: auto; background: #1e293b; color: #e2e8f0; border-radius: 8px; padding: 10px 12px; font-size: 12px; }
.event-log li { display: grid; grid-template-columns: 38px 1fr; gap: 2px 8px; padding: 7px 0; border-bottom: 1px solid #334155; }
.event-log li:last-child { border-bottom: none; }
.ev-seq { color: #7dd3fc; font-family: monospace; }
.ev-meta { color: #94a3b8; grid-column: 2; }
.ev-msg { grid-column: 1 / -1; line-height: 1.6; }
.event-log li.event-bad .ev-msg { color: #fca5a5; }

.sched-card { border: 1px solid #e2e8e2; border-radius: 8px; padding: 8px 10px; margin-bottom: 8px; background: #fcfdfb; }
.sched-head { font-size: 12.5px; margin-bottom: 6px; line-height: 1.5; }
.seg-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12.5px; padding: 4px 0; border-top: 1px dashed #e2e8e2; }
.seg-name { flex: 1; min-width: 120px; }
</style>
