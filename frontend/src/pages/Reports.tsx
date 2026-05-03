import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'

const PRIORITY_REPORTS = [
  'CHECKPOINT.md',
  'HANDOFF.md',
  'RESUME_PROMPT.md',
  'final-report.md',
  'verifier-report.md',
  'builder-report.md',
  'diagnosis-report.md',
  'M2_CONTINUATION_FIX_REPORT.md',
  'before-after-comparison-v2.md',
]

export default function Reports() {
  const [searchParams] = useSearchParams()
  const [projects, setProjects] = useState<any[]>([])
  const [selected, setSelected] = useState(searchParams.get('project') || '')
  const [reports, setReports] = useState<any[]>([])
  const [latestReports, setLatestReports] = useState<any[]>([])
  const [viewing, setViewing] = useState<{ name: string; content: string } | null>(null)
  const [sortBy, setSortBy] = useState<'name' | 'time'>('time')

  useEffect(() => {
    api.settings().then(s => {
      const pids = Object.keys(s.projects)
      setProjects(pids.map(id => ({ id, name: s.projects[id].name })))
      if (!selected && pids.length > 0) setSelected(pids[0])
      else if (selected && !pids.includes(selected)) setSelected(pids[0])
    })
  }, [])

  useEffect(() => {
    if (!selected) return
    api.reports(selected).then(d => setReports(d.reports || [])).catch(console.error)
    api.latestReports(selected).then(d => setLatestReports(d.reports || [])).catch(() => {})
  }, [selected])

  const viewReport = async (name: string) => {
    try {
      const d = await api.reportContent(selected, name)
      setViewing({ name: d.name, content: d.content })
    } catch (e: any) {
      alert(`错误: ${e.message}`)
    }
  }

  const viewLatestReport = (r: any) => {
    setViewing({ name: r.name, content: r.content_preview })
  }

  const copyContent = () => {
    if (viewing?.content) {
      navigator.clipboard.writeText(viewing.content)
    }
  }

  const sortedReports = [...reports].sort((a, b) => {
    if (sortBy === 'time') return (b.mtime || 0) - (a.mtime || 0)
    return a.name.localeCompare(b.name)
  })

  // Find which priority reports exist
  const existingPriority = PRIORITY_REPORTS.filter(pr =>
    reports.some(r => r.name === pr) || latestReports.some(r => r.name === pr)
  )

  return (
    <div>
      <h1 style={{ fontSize: 24, fontWeight: 700, marginBottom: 16 }}>报告</h1>

      <div style={{ display: 'flex', gap: 8, marginBottom: 16, flexWrap: 'wrap', alignItems: 'center' }}>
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
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 8, alignItems: 'center' }}>
          <span style={{ fontSize: 12, color: '#71717a' }}>排序：</span>
          <button onClick={() => setSortBy('time')} style={{
            ...sortBtn, background: sortBy === 'time' ? '#a78bfa' : '#27272a',
            color: sortBy === 'time' ? '#fff' : '#a1a1aa',
          }}>按时间</button>
          <button onClick={() => setSortBy('name')} style={{
            ...sortBtn, background: sortBy === 'name' ? '#a78bfa' : '#27272a',
            color: sortBy === 'name' ? '#fff' : '#a1a1aa',
          }}>按名称</button>
        </div>
      </div>

      {/* Priority reports quick access */}
      {existingPriority.length > 0 && (
        <div style={{
          background: '#18181b', border: '1px solid #27272a', borderRadius: 8,
          padding: 16, marginBottom: 20,
        }}>
          <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 12, color: '#a78bfa' }}>关键报告</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {existingPriority.map(name => {
              const lr = latestReports.find(r => r.name === name)
              const rep = reports.find(r => r.name === name)
              const mtime = lr?.mtime_str || rep?.mtime_str || ''
              return (
                <button
                  key={name}
                  onClick={() => lr ? viewLatestReport(lr) : viewReport(name)}
                  style={{
                    padding: '6px 12px', borderRadius: 6, cursor: 'pointer',
                    background: '#27272a', border: '1px solid #3f3f46',
                    color: '#a1a1aa', fontSize: 12, textAlign: 'left',
                  }}
                >
                  <div style={{ fontWeight: 600, marginBottom: 2 }}>{name}</div>
                  {mtime && <div style={{ fontSize: 10, color: '#71717a' }}>{mtime}</div>}
                </button>
              )
            })}
          </div>
        </div>
      )}

      {/* Report viewer */}
      {viewing && (
        <div style={{
          background: '#18181b', border: '1px solid #a78bfa', borderRadius: 8,
          padding: 20, marginBottom: 20,
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
            <h2 style={{ fontSize: 16, fontWeight: 600, color: '#a78bfa' }}>{viewing.name}</h2>
            <div style={{ display: 'flex', gap: 8 }}>
              <button onClick={copyContent} style={btnStyle}>复制内容</button>
              <button onClick={() => setViewing(null)} style={btnStyle}>关闭</button>
            </div>
          </div>
          <pre style={{
            fontSize: 13, color: '#a1a1aa', whiteSpace: 'pre-wrap',
            maxHeight: 500, overflow: 'auto', background: '#0f1117',
            padding: 16, borderRadius: 4, border: '1px solid #27272a',
          }}>
            {viewing.content}
          </pre>
        </div>
      )}

      {/* All reports */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: 12 }}>
        {sortedReports.map(r => (
          <div
            key={r.name}
            onClick={() => viewReport(r.name)}
            style={{
              background: '#18181b', border: '1px solid #27272a', borderRadius: 8,
              padding: 16, cursor: 'pointer', transition: 'border-color 0.2s',
            }}
            onMouseEnter={e => (e.currentTarget.style.borderColor = '#a78bfa')}
            onMouseLeave={e => (e.currentTarget.style.borderColor = '#27272a')}
          >
            <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 4 }}>{r.name}</div>
            <div style={{ fontSize: 12, color: '#71717a' }}>
              {formatBytes(r.size)} &mdash; {r.mtime_str}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function formatBytes(b: number): string {
  if (b < 1024) return `${b}B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)}KB`
  return `${(b / 1024 / 1024).toFixed(1)}MB`
}

const btnStyle: React.CSSProperties = {
  padding: '4px 12px', borderRadius: 4, border: '1px solid #3f3f46',
  background: '#27272a', color: '#a1a1aa', cursor: 'pointer', fontSize: 12,
}

const sortBtn: React.CSSProperties = {
  padding: '4px 10px', borderRadius: 4, border: 'none',
  cursor: 'pointer', fontSize: 12,
}
