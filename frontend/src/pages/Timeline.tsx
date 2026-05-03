import { useEffect, useState } from 'react'
import { api } from '../api'

export default function Timeline() {
  const [entries, setEntries] = useState<any[]>([])
  const [filter, setFilter] = useState('')

  useEffect(() => {
    api.timelineEntries().then(d => setEntries(d.entries || [])).catch(console.error)
    const interval = setInterval(() => {
      api.timelineEntries().then(d => setEntries(d.entries || [])).catch(() => {})
    }, 10000)
    return () => clearInterval(interval)
  }, [])

  const filtered = filter
    ? entries.filter(r => r.project_id === filter || r.worker === filter || r.action?.includes(filter))
    : entries

  return (
    <div>
      <h1 style={{ fontSize: 24, fontWeight: 700, marginBottom: 16 }}>执行历史</h1>

      <div style={{ marginBottom: 16 }}>
        <input
          value={filter}
          onChange={e => setFilter(e.target.value)}
          placeholder="按项目、worker 或动作筛选..."
          style={{
            padding: '8px 12px', borderRadius: 6, border: '1px solid #3f3f46',
            background: '#18181b', color: '#e4e4e7', fontSize: 13, width: 300,
          }}
        />
      </div>

      {filtered.length === 0 && <div style={{ color: '#71717a' }}>暂无执行记录。</div>}

      <div style={{ position: 'relative' }}>
        <div style={{ position: 'absolute', left: 16, top: 0, bottom: 0, width: 2, background: '#27272a' }} />
        {filtered.map((entry, i) => (
          <div key={entry.id || i} style={{ display: 'flex', marginBottom: 16, position: 'relative' }}>
            <div style={{
              width: 34, flexShrink: 0, display: 'flex', justifyContent: 'center', paddingTop: 4,
            }}>
              <div style={{
                width: 12, height: 12, borderRadius: '50%', background: '#a78bfa',
                border: '2px solid #18181b', zIndex: 1,
              }} />
            </div>
            <div style={{
              background: '#18181b', border: '1px solid #27272a', borderRadius: 8,
              padding: '12px 16px', flex: 1,
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                <span style={{ fontWeight: 600, fontSize: 14 }}>{entry.action || '操作'}</span>
                <span style={{ fontSize: 11, color: '#71717a' }}>{entry.timestamp}</span>
              </div>
              <div style={{ fontSize: 12, color: '#a1a1aa', marginBottom: 4 }}>
                项目: <span style={{ color: '#a78bfa' }}>{entry.project_id}</span>
                {entry.worker && <> — Worker: <span style={{ color: '#6ee7b7' }}>{entry.worker}</span></>}
              </div>
              {entry.prompt_file && (
                <div style={{ fontSize: 12, color: '#71717a', wordBreak: 'break-all' }}>
                  Prompt: {entry.prompt_file}
                </div>
              )}
              {entry.exit_code && (
                <span style={{
                  display: 'inline-block', marginTop: 4, fontSize: 11, padding: '2px 8px',
                  borderRadius: 4, background: '#a78bfa22', color: '#a78bfa',
                }}>
                  退出码: {entry.exit_code}
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
