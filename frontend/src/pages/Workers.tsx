import { useEffect, useState } from 'react'
import { api } from '../api'

const WORKER_PROMPTS: Record<string, string> = {
  supervisor: '.agent/SUPERVISOR.md',
  builder: '.agent/workers/builder.md',
  verifier: '.agent/workers/verifier.md',
  diagnostician: '.agent/workers/diagnostician.md',
  archivist: '.agent/workers/archivist.md',
}

const WORKER_LABELS: Record<string, string> = {
  supervisor: '调度',
  builder: '构建',
  verifier: '验收',
  diagnostician: '诊断',
  archivist: '归档',
}

export default function Workers() {
  const [projects, setProjects] = useState<any[]>([])
  const [selected, setSelected] = useState('')
  const [workers, setWorkers] = useState<any[]>([])
  const [decision, setDecision] = useState<any>(null)
  const [expanded, setExpanded] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [actionLoading, setActionLoading] = useState('')
  const [actionResult, setActionResult] = useState('')

  useEffect(() => {
    api.settings().then(s => {
      const pids = Object.keys(s.projects)
      setProjects(pids.map(id => ({ id, name: s.projects[id].name })))
      if (pids.length > 0) setSelected(pids[0])
    })
  }, [])

  useEffect(() => {
    if (!selected) return
    setLoading(true)
    Promise.all([
      api.workers(selected),
      api.runtimeDecision(selected).catch(() => null),
    ]).then(([w, d]) => {
      setWorkers(w.workers || [])
      setDecision(d)
      setLoading(false)
    }).catch(() => setLoading(false))
  }, [selected])

  const handleRun = async (worker: string) => {
    setActionLoading(worker)
    setActionResult('')
    try {
      const promptFile = WORKER_PROMPTS[worker] || ''
      await api.runWorker(selected, worker, promptFile)
      setActionResult(`已发送 ${worker} 运行命令`)
      setTimeout(() => {
        api.workers(selected).then(d => setWorkers(d.workers || [])).catch(() => {})
      }, 2000)
    } catch (e: any) {
      setActionResult(`运行 ${worker} 失败: ${e.message}`)
    } finally {
      setActionLoading('')
    }
  }

  const handleViewReport = (worker: string) => {
    const reportName = `${worker}-report.md`
    window.open(`/reports?name=${reportName}`, '_blank')
  }

  const isWorkerActive = (workerName: string): boolean => {
    return decision?.active_worker === workerName
  }

  return (
    <div>
      <h1 style={{ fontSize: 24, fontWeight: 700, marginBottom: 16 }}>工作节点</h1>

      {/* Project selector */}
      <div style={{ display: 'flex', gap: 8, marginBottom: 20 }}>
        {projects.map(p => (
          <button key={p.id} onClick={() => setSelected(p.id)} style={{
            padding: '6px 16px', borderRadius: 6, cursor: 'pointer',
            background: selected === p.id ? '#a78bfa' : '#27272a',
            color: selected === p.id ? '#fff' : '#a1a1aa',
            border: 'none', fontSize: 13,
          }}>
            {p.name}
          </button>
        ))}
      </div>

      {/* Action result */}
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

      {loading && <div style={{ color: '#a1a1aa' }}>加载中...</div>}

      {/* Worker cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(420px, 1fr))', gap: 16 }}>
        {workers.map(w => {
          const isActive = isWorkerActive(w.name)
          const label = WORKER_LABELS[w.name] || w.name

          return (
            <div key={w.name} style={{
              background: '#18181b',
              border: `1px solid ${isActive ? '#a78bfa' : '#27272a'}`,
              borderRadius: 8, padding: 16,
            }}>
              {/* Header */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <span style={{
                    display: 'inline-block', width: 12, height: 12, borderRadius: '50%',
                    background: isActive ? '#6ee7b7' : '#3f3f46',
                    boxShadow: isActive ? '0 0 8px #6ee7b744' : 'none',
                  }} />
                  <div>
                    <h3 style={{ fontSize: 16, fontWeight: 600 }}>{w.name}</h3>
                    <span style={{ fontSize: 11, color: '#71717a' }}>{label}</span>
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button
                    onClick={() => setExpanded(expanded === w.name ? null : w.name)}
                    style={btnStyle}
                  >
                    {expanded === w.name ? '收起' : '展开'}
                  </button>
                  <button
                    onClick={() => handleViewReport(w.name)}
                    style={{ ...btnStyle, background: '#60a5fa22', color: '#60a5fa' }}
                  >
                    报告
                  </button>
                  <button
                    onClick={() => handleRun(w.name)}
                    style={{ ...btnStyle, background: '#a78bfa22', color: '#a78bfa' }}
                    disabled={!!actionLoading}
                  >
                    {actionLoading === w.name ? '发送中...' : '运行'}
                  </button>
                </div>
              </div>

              {/* Status bar */}
              <div style={{
                display: 'flex', gap: 12, marginBottom: 8, fontSize: 12, color: '#71717a',
              }}>
                {w.tmux_window && (
                  <span>窗口: {w.tmux_window.name}</span>
                )}
                {w.current_command && w.current_command !== 'bash' && (
                  <span style={{ color: '#fbbf24' }}>
                    命令: {w.current_command}
                  </span>
                )}
                {isActive && (
                  <span style={{ color: '#6ee7b7', fontWeight: 600 }}>● 运行中</span>
                )}
              </div>

              {/* Expanded content */}
              {expanded === w.name && (
                <div style={{ marginTop: 8 }}>
                  {w.task && (
                    <div style={{ marginBottom: 12 }}>
                      <div style={{ fontSize: 12, color: '#a78bfa', fontWeight: 600, marginBottom: 4 }}>当前任务</div>
                      <pre style={preStyle}>{w.task}</pre>
                    </div>
                  )}
                  {w.report && (
                    <div style={{ marginBottom: 12 }}>
                      <div style={{ fontSize: 12, color: '#6ee7b7', fontWeight: 600, marginBottom: 4 }}>最新报告</div>
                      <pre style={preStyle}>{w.report}</pre>
                    </div>
                  )}
                  {w.log_tail && (
                    <div>
                      <div style={{ fontSize: 12, color: '#71717a', fontWeight: 600, marginBottom: 4 }}>日志尾部</div>
                      <pre style={preStyle}>{w.log_tail}</pre>
                    </div>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

const btnStyle: React.CSSProperties = {
  padding: '4px 10px', borderRadius: 4, border: '1px solid #3f3f46',
  background: '#27272a', color: '#a1a1aa', cursor: 'pointer', fontSize: 12,
}

const preStyle: React.CSSProperties = {
  fontSize: 12, color: '#a1a1aa', background: '#0f1117', padding: 12,
  borderRadius: 4, maxHeight: 200, overflow: 'auto', whiteSpace: 'pre-wrap',
  border: '1px solid #27272a',
}
