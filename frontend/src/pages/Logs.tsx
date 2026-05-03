import { useEffect, useState, useRef } from 'react'
import { api } from '../api'

export default function Logs() {
  const [projects, setProjects] = useState<any[]>([])
  const [selected, setSelected] = useState('')
  const [logs, setLogs] = useState<any[]>([])
  const [selectedLog, setSelectedLog] = useState('')
  const [autoScroll, setAutoScroll] = useState(true)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    api.settings().then(s => {
      const pids = Object.keys(s.projects)
      setProjects(pids.map(id => ({ id, name: s.projects[id].name })))
      if (pids.length > 0) setSelected(pids[0])
    })
  }, [])

  useEffect(() => {
    if (!selected) return
    api.logs(selected, 100).then(d => {
      const logList = d.logs || []
      setLogs(logList)
      if (logList.length > 0 && !selectedLog) {
        setSelectedLog(logList[0].name)
      }
    }).catch(console.error)
    const interval = setInterval(() => {
      api.logs(selected, 100).then(d => setLogs(d.logs || [])).catch(() => {})
    }, 5000)
    return () => clearInterval(interval)
  }, [selected])

  useEffect(() => {
    if (autoScroll && endRef.current) {
      endRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [logs, autoScroll])

  const filteredLogs = selectedLog ? logs.filter(l => l.name === selectedLog) : logs

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <h1 style={{ fontSize: 24, fontWeight: 700 }}>实时日志</h1>
        <label style={{ fontSize: 13, color: '#a1a1aa', cursor: 'pointer' }}>
          <input type="checkbox" checked={autoScroll} onChange={e => setAutoScroll(e.target.checked)} style={{ marginRight: 6 }} />
          自动滚动
        </label>
      </div>

      <div style={{ display: 'flex', gap: 8, marginBottom: 16, flexWrap: 'wrap', alignItems: 'center' }}>
        {projects.map(p => (
          <button key={p.id} onClick={() => { setSelected(p.id); setSelectedLog('') }} style={{
            padding: '6px 16px', borderRadius: 6, cursor: 'pointer',
            background: selected === p.id ? '#a78bfa' : '#27272a',
            color: selected === p.id ? '#fff' : '#a1a1aa',
            border: 'none', fontSize: 13,
          }}>
            {p.name}
          </button>
        ))}

        {logs.length > 0 && (
          <select
            value={selectedLog}
            onChange={e => setSelectedLog(e.target.value)}
            style={{
              padding: '6px 12px', borderRadius: 6, border: '1px solid #3f3f46',
              background: '#27272a', color: '#a1a1aa', fontSize: 13, marginLeft: 8,
            }}
          >
            <option value="">全部日志</option>
            {logs.map(l => (
              <option key={l.name} value={l.name}>{l.name}</option>
            ))}
          </select>
        )}
      </div>

      {filteredLogs.length === 0 && <div style={{ color: '#71717a' }}>暂无日志文件。</div>}

      {filteredLogs.map(log => (
        <div key={log.name} style={{
          background: '#18181b', border: '1px solid #27272a', borderRadius: 8,
          marginBottom: 12, overflow: 'hidden',
        }}>
          <div style={{
            padding: '8px 16px', background: '#1e1e22', borderBottom: '1px solid #27272a',
            display: 'flex', justifyContent: 'space-between', fontSize: 13,
          }}>
            <span style={{ fontWeight: 600 }}>{log.name}</span>
            <span style={{ color: '#71717a', fontSize: 11 }}>{log.path}</span>
          </div>
          <pre style={{
            padding: 16, fontSize: 12, color: '#a1a1aa', maxHeight: 400,
            overflow: 'auto', whiteSpace: 'pre-wrap', margin: 0,
          }}>
            {log.content || '(空)'}
          </pre>
        </div>
      ))}
      <div ref={endRef} />
    </div>
  )
}
