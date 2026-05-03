import { useEffect, useState, useCallback, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, connectWS } from '../api'

const STATE_LABELS: Record<string, string> = {
  RUNNING_SUPERVISOR: '正在调度',
  RUNNING_BUILDER: '正在写代码',
  RUNNING_VERIFIER: '正在验收',
  RUNNING_DIAGNOSTICIAN: '正在诊断',
  RUNNING_ARCHIVIST: '正在归档',
  READY_IDLE: '待命',
  BLOCKED_BY_M2: 'M2 阻塞',
  M3_ALLOWED: '允许进入 M3',
  ERROR_STUCK: '疑似卡住',
  STOPPED: '已停止',
}

const STATE_COLORS: Record<string, { bg: string; fg: string }> = {
  RUNNING_SUPERVISOR: { bg: '#60a5fa22', fg: '#60a5fa' },
  RUNNING_BUILDER: { bg: '#fbbf2422', fg: '#fbbf24' },
  RUNNING_VERIFIER: { bg: '#a78bfa22', fg: '#a78bfa' },
  RUNNING_DIAGNOSTICIAN: { bg: '#34d39922', fg: '#34d399' },
  RUNNING_ARCHIVIST: { bg: '#6ee7b722', fg: '#6ee7b7' },
  READY_IDLE: { bg: '#27272a', fg: '#a1a1aa' },
  BLOCKED_BY_M2: { bg: '#f8717122', fg: '#f87171' },
  M3_ALLOWED: { bg: '#6ee7b722', fg: '#6ee7b7' },
  ERROR_STUCK: { bg: '#f8717122', fg: '#f87171' },
  STOPPED: { bg: '#71717a22', fg: '#71717a' },
}

const WORKER_PROMPTS: Record<string, string> = {
  supervisor: '.agent/workers/supervisor.md',
  builder: '.agent/workers/builder.md',
  verifier: '.agent/workers/verifier.md',
  diagnostician: '.agent/workers/diagnostician.md',
  archivist: '.agent/workers/archivist.md',
}

const WORKER_LABELS: Record<string, string> = {
  supervisor: '运行 Supervisor',
  builder: '运行开发',
  verifier: '运行验收',
  diagnostician: '运行诊断',
  archivist: '运行归档',
}

function getStateExplanation(state: string, decision: any): string {
  if (decision?.explanation_zh) return decision.explanation_zh
  switch (state) {
    case 'RUNNING_SUPERVISOR':
      return 'Supervisor 正在调度，尚未确认进入 Builder 写代码。'
    case 'RUNNING_BUILDER':
      return 'Builder 正在写代码。'
    case 'RUNNING_VERIFIER':
      return 'Verifier 正在验收。'
    case 'RUNNING_DIAGNOSTICIAN':
      return 'Diagnostician 正在诊断问题根因。'
    case 'RUNNING_ARCHIVIST':
      return 'Archivist 正在归档报告和 checkpoint。'
    case 'READY_IDLE':
      return 'Runtime 在，但当前没有 agent 正在执行任务。'
    case 'BLOCKED_BY_M2':
      return `M2 未通过，M3 被阻塞。${decision?.m3_block_reason?.join('；') || ''}`
    case 'M3_ALLOWED':
      return 'M2 已通过，可以进入 M3。'
    case 'ERROR_STUCK':
      return '有 agent 进程，但日志超过 10 分钟未更新，疑似卡住。'
    case 'STOPPED':
      return 'Runtime 未启动，tmux session 不存在。'
    default:
      return ''
  }
}

export default function Overview() {
  const [data, setData] = useState<any>(null)
  const [decisions, setDecisions] = useState<Record<string, any>>({})
  const [wsStatus, setWsStatus] = useState('connecting')
  const [actionLoading, setActionLoading] = useState('')
  const [actionResult, setActionResult] = useState('')
  const nav = useNavigate()
  const wsRef = useRef<WebSocket | null>(null)
  const dataHashRef = useRef('')

  const loadData = useCallback(async () => {
    try {
      const d = await api.overview()
      setData(d)
      const decs: Record<string, any> = {}
      for (const pid of Object.keys(d)) {
        try {
          decs[pid] = await api.runtimeDecision(pid)
        } catch {}
      }
      setDecisions(decs)
    } catch (e) {
      console.error(e)
    }
  }, [])

  useEffect(() => {
    loadData()

    // 只建立一次 WS 连接
    if (wsRef.current) return

    const ws = connectWS((msg) => {
      if (msg.type === 'status_update') {
        setWsStatus('connected')
        // 只在数据真正变化时才更新，避免无意义重渲染
        if (msg.decisions) {
          const newHash = JSON.stringify(msg.decisions)
          if (newHash !== dataHashRef.current) {
            dataHashRef.current = newHash
            if (msg.data) setData(msg.data)
            setDecisions(msg.decisions)
          }
        } else if (msg.data) {
          const newHash = JSON.stringify(msg.data)
          if (newHash !== dataHashRef.current) {
            dataHashRef.current = newHash
            setData(msg.data)
          }
        }
      }
    })
    ws.onopen = () => setWsStatus('connected')
    ws.onclose = () => {
      setWsStatus('disconnected')
      wsRef.current = null
    }
    wsRef.current = ws

    return () => {
      // 不在 cleanup 中关闭 WS，避免 StrictMode 双重关闭
    }
  }, [loadData])

  const handleAction = async (action: string, projectId: string, fn: () => Promise<any>) => {
    setActionLoading(action)
    setActionResult('')
    try {
      const result = await fn()
      setActionResult(`${action}: ${result.ok ? '已发送' : '失败'}`)
      setTimeout(() => loadData(), 2000)
    } catch (e: any) {
      setActionResult(`${action} 失败: ${e.message}`)
    } finally {
      setActionLoading('')
    }
  }

  if (!data) return <div style={{ color: '#a1a1aa' }}>加载中...</div>

  const wsLabel = wsStatus === 'connected' ? '已连接' : wsStatus === 'connecting' ? '连接中...' : '已断开'

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
        <h1 style={{ fontSize: 24, fontWeight: 700 }}>Agent 运行控制台</h1>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <button onClick={loadData} style={btnStyle} disabled={actionLoading === 'refresh'}>
            {actionLoading === 'refresh' ? '刷新中...' : '刷新'}
          </button>
          <span style={{
            fontSize: 12, padding: '4px 8px', borderRadius: 4,
            background: wsStatus === 'connected' ? '#064e3b' : '#7f1d1d',
            color: wsStatus === 'connected' ? '#6ee7b7' : '#fca5a5',
          }}>
            WebSocket: {wsLabel}
          </span>
        </div>
      </div>

      {actionResult && (
        <div style={{
          background: actionResult.includes('失败') ? '#7f1d1d22' : '#064e3b22',
          border: `1px solid ${actionResult.includes('失败') ? '#f87171' : '#6ee7b7'}`,
          borderRadius: 8, padding: '10px 16px', marginBottom: 16, fontSize: 13,
          color: actionResult.includes('失败') ? '#fca5a5' : '#6ee7b7',
        }}>
          {actionResult}
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(520px, 1fr))', gap: 20 }}>
        {Object.entries(data).map(([pid, info]: [string, any]) => {
          const decision = decisions[pid]
          return (
            <ExamProjectCard
              key={pid}
              projectId={pid}
              info={info}
              decision={decision}
              onNavigate={() => nav(`/project/${pid}`)}
              onAction={handleAction}
              actionLoading={actionLoading}
            />
          )
        })}
      </div>
    </div>
  )
}

// ============================================================
// 行测系统卡片
// ============================================================

function ExamProjectCard({
  projectId, info, decision, onNavigate, onAction, actionLoading,
}: {
  projectId: string; info: any; decision: any
  onNavigate: () => void
  onAction: (action: string, pid: string, fn: () => Promise<any>) => void
  actionLoading: string
}) {
  const status = info.status
  const card = info.card
  const tmux = status.tmux
  const state = decision?.runtime_state || 'READY_IDLE'
  const stateLabel = STATE_LABELS[state] || state
  const stateColor = STATE_COLORS[state] || STATE_COLORS.READY_IDLE

  const handleRunWorker = (worker: string) => {
    const prompt = WORKER_PROMPTS[worker] || ''
    const actionKey = `run-${worker}`
    // Builder 需要检查 diagnosis-report
    if (worker === 'builder') {
      const hasDiag = card?.latest_reports && Object.keys(card.latest_reports).some((k: string) => k.includes('diagnosis'))
      if (!hasDiag) {
        if (!confirm('diagnosis-report 不存在或可能过旧，确定要运行 Builder 吗？')) return
      }
    }
    // Verifier 需要检查 builder-report
    if (worker === 'verifier') {
      const hasBuilder = card?.latest_reports && Object.keys(card.latest_reports).some((k: string) => k.includes('builder'))
      if (!hasBuilder) {
        if (!confirm('builder-report 不存在或可能过旧，确定要运行 Verifier 吗？')) return
      }
    }
    onAction(actionKey, projectId, () => api.runWorker(projectId, worker, prompt))
  }

  const handleCopyResume = async () => {
    try {
      const d = await api.latestReports(projectId)
      const rp = d.reports?.find((r: any) => r.name === 'RESUME_PROMPT.md')
      if (rp) {
        await navigator.clipboard.writeText(rp.content_preview)
        alert('已复制 RESUME_PROMPT.md 内容到剪贴板')
      } else {
        alert('未找到 RESUME_PROMPT.md')
      }
    } catch (e: any) {
      alert('复制失败: ' + e.message)
    }
  }

  return (
    <div style={{
      background: '#18181b', border: '1px solid #27272a', borderRadius: 8,
      padding: 20, transition: 'border-color 0.2s',
    }}>
      {/* Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <div>
          <h2 style={{ fontSize: 18, fontWeight: 600, marginBottom: 4 }}>{status.name}</h2>
          <div style={{ fontSize: 12, color: '#71717a' }}>{status.root}</div>
        </div>
        <span style={{
          fontSize: 14, padding: '6px 16px', borderRadius: 6, fontWeight: 700,
          background: stateColor.bg, color: stateColor.fg,
        }}>
          {stateLabel}
        </span>
      </div>

      {/* Status explanation */}
      <div style={{
        background: '#1e1e22', borderRadius: 6, padding: 12, marginBottom: 16,
        fontSize: 13, color: '#a1a1aa', lineHeight: 1.6,
      }}>
        {getStateExplanation(state, decision)}
      </div>

      {/* Decision details grid */}
      {decision && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 16 }}>
          <Metric label="当前阶段" value={decision.current_stage || 'M2'} />
          <Metric label="目标阶段" value={decision.target_stage || 'M3'} />
          <Metric label="活跃 Worker" value={decision.active_worker || '无'} color={decision.active_worker ? '#60a5fa' : '#71717a'} />
          <Metric label="正在写代码" value={decision.is_writing_code ? '是' : '否'} color={decision.is_writing_code ? '#fbbf24' : '#71717a'} />
          <Metric label="M2 通过" value={decision.m2_pass ? '是' : '否'} color={decision.m2_pass ? '#6ee7b7' : '#f87171'} />
          <Metric label="M3 允许" value={decision.m3_allowed ? '是' : '否'} color={decision.m3_allowed ? '#6ee7b7' : '#f87171'} />
          <Metric label="Gate 状态" value={decision.gate_status || '未知'} />
          <Metric label="最近活动" value={decision.last_activity_at?.slice(5, 16) || '无'} />
          <Metric label="最近日志" value={decision.last_log_updated_at?.slice(5, 16) || '无'} />
          <Metric label="最近报告" value={decision.last_report_updated_at?.slice(5, 16) || '无'} />
        </div>
      )}

      {/* M3 block reasons */}
      {decision?.m3_block_reason?.length > 0 && (
        <div style={{ marginBottom: 16 }}>
          <div style={{ fontSize: 12, color: '#f87171', fontWeight: 600, marginBottom: 4 }}>M3 阻塞原因：</div>
          {decision.m3_block_reason.map((r: string, i: number) => (
            <div key={i} style={{ fontSize: 12, color: '#fca5a5', paddingLeft: 8 }}>&bull; {r}</div>
          ))}
        </div>
      )}

      {/* Next action */}
      {decision?.next_recommended_action && (
        <div style={{
          background: '#1b1e2e', borderRadius: 6, padding: 10, marginBottom: 16,
          fontSize: 12, color: '#a78bfa',
        }}>
          下一步：{decision.next_recommended_action}
        </div>
      )}

      {/* Exam card details */}
      {card && (
        <div style={{ background: '#1e1b2e', borderRadius: 6, padding: 12, marginBottom: 16 }}>
          <div style={{ fontSize: 12, color: '#a78bfa', fontWeight: 600, marginBottom: 8 }}>M 阶段详情</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, fontSize: 12 }}>
            <div>第7题: <b style={{ color: card.q7_recovered ? '#6ee7b7' : '#f87171' }}>{card.q7_recovered === null ? '未知' : card.q7_recovered ? '已恢复' : '未恢复'}</b></div>
            <div>回退失败: <b style={{ color: card.fallback_failed_count > 0 ? '#fbbf24' : '#6ee7b7' }}>{card.fallback_failed_count}</b></div>
            <div>文本跨度: <b>{card.source_text_span_coverage || '无'}</b></div>
            <div>材料分组: <b>{card.material_group_coverage || '无'}</b></div>
          </div>
        </div>
      )}

      {/* Control buttons - primary actions */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
        <button
          onClick={() => onAction('start-runtime', projectId, () => api.startRuntime(projectId))}
          style={btnStyle}
          disabled={!!actionLoading}
        >
          {actionLoading === 'start-runtime' ? '发送中...' : '启动 Runtime'}
        </button>
        <button
          onClick={() => onAction('continue', projectId, () => api.continueManaged(projectId))}
          style={{ ...btnStyle, background: '#a78bfa22', color: '#a78bfa', borderColor: '#a78bfa' }}
          disabled={!!actionLoading}
        >
          {actionLoading === 'continue' ? '发送中...' : '继续托管'}
        </button>
        <button
          onClick={() => {
            if (decision?.m3_allowed) {
              onAction('enter-m3', projectId, () => api.enterM3Target(projectId))
            } else {
              if (confirm('M2 未通过，将运行 gated prompt（先修 M2，不直接进入 M3）。确定？')) {
                onAction('enter-m3', projectId, () => api.enterM3Target(projectId))
              }
            }
          }}
          style={{
            ...btnStyle,
            background: decision?.m3_allowed ? '#6ee7b722' : '#fbbf2422',
            color: decision?.m3_allowed ? '#6ee7b7' : '#fbbf24',
            borderColor: decision?.m3_allowed ? '#6ee7b7' : '#fbbf24',
          }}
          disabled={!!actionLoading}
        >
          {actionLoading === 'enter-m3' ? '发送中...' : decision?.m3_allowed ? '进入 M3' : '目标进入 M3（先修 M2）'}
        </button>
      </div>

      {/* Worker action buttons */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
        {['supervisor', 'diagnostician', 'builder', 'verifier', 'archivist'].map(w => (
          <button
            key={w}
            onClick={() => handleRunWorker(w)}
            style={{
              ...btnStyle,
              fontSize: 12,
              background: decision?.active_worker === w ? '#a78bfa44' : '#27272a',
              borderColor: decision?.active_worker === w ? '#a78bfa' : '#3f3f46',
            }}
            disabled={!!actionLoading || decision?.active_worker === w}
          >
            {actionLoading === `run-${w}` ? '发送中...' : decision?.active_worker === w ? `${w} 运行中` : WORKER_LABELS[w]}
          </button>
        ))}
      </div>

      {/* Utility buttons */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 16 }}>
        <button
          onClick={handleCopyResume}
          style={{ ...btnStyle, fontSize: 12 }}
        >
          复制续跑提示词
        </button>
        <button
          onClick={() => window.location.href = `/reports?project=${projectId}`}
          style={{ ...btnStyle, fontSize: 12 }}
        >
          打开最新报告
        </button>
        {decision?.is_developing && (
          <button
            onClick={() => {
              if (confirm('确认停止当前 worker？只停止 hermes 进程，不影响 tmux session。')) {
                onAction('stop-worker', projectId, () => api.stopActiveWorker(projectId))
              }
            }}
            style={{ ...btnStyle, background: '#f8717122', color: '#f87171', borderColor: '#f87171', fontSize: 12 }}
            disabled={!!actionLoading}
          >
            {actionLoading === 'stop-worker' ? '停止中...' : '停止当前 Worker'}
          </button>
        )}
      </div>

      {/* Tmux windows */}
      <div style={{ marginBottom: 12 }}>
        <div style={{ fontSize: 12, color: '#71717a', marginBottom: 6 }}>Tmux 窗口</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {tmux.windows?.map((w: any) => (
            <span key={w.name} style={{
              fontSize: 11, padding: '3px 8px', borderRadius: 4,
              background: w.active ? '#a78bfa22' : '#27272a',
              border: w.active ? '1px solid #a78bfa' : '1px solid #3f3f46',
              color: w.active ? '#a78bfa' : '#a1a1aa',
            }}>
              {w.name}
              {w.pane_command && w.pane_command !== 'bash' && (
                <span style={{ color: '#71717a', marginLeft: 4 }}>({w.pane_command})</span>
              )}
            </span>
          ))}
        </div>
      </div>

      {/* Recent reports */}
      <div style={{ marginTop: 8, fontSize: 11, color: '#71717a' }}>
        {status.recent_reports?.slice(0, 3).map((r: any) => (
          <div key={r.name}>{r.name} &mdash; {r.mtime_str}</div>
        ))}
      </div>

      {/* Navigate button */}
      <div style={{ marginTop: 12, textAlign: 'right' }}>
        <button onClick={onNavigate} style={{ ...btnStyle, fontSize: 12 }}>
          查看详情 &rarr;
        </button>
      </div>
    </div>
  )
}

function Metric({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div style={{ background: '#1e1e22', padding: '6px 10px', borderRadius: 4 }}>
      <div style={{ fontSize: 11, color: '#71717a', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 14, fontWeight: 600, color: color || '#e4e4e7' }}>{value}</div>
    </div>
  )
}

const btnStyle: React.CSSProperties = {
  padding: '6px 14px', borderRadius: 6, border: '1px solid #3f3f46',
  background: '#27272a', color: '#a1a1aa', cursor: 'pointer', fontSize: 13,
}
