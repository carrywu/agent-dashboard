import { useEffect, useState } from 'react'
import { api } from '../api'

export default function Alerts() {
  const [alerts, setAlerts] = useState<any[]>([])
  const [filter, setFilter] = useState<'all' | 'warn' | 'error' | 'info'>('all')

  const load = () => api.alerts().then(d => setAlerts(d.alerts || [])).catch(console.error)

  useEffect(() => {
    load()
    const interval = setInterval(load, 15000)
    return () => clearInterval(interval)
  }, [])

  const handleAck = async (id: number) => {
    await api.ackAlert(id)
    load()
  }

  const filtered = filter === 'all' ? alerts : alerts.filter(a => a.level === filter)

  const filterLabels: Record<string, string> = {
    all: '全部',
    info: '信息',
    warn: '警告',
    error: '错误',
  }

  return (
    <div>
      <h1 style={{ fontSize: 24, fontWeight: 700, marginBottom: 16 }}>告警</h1>

      <div style={{ display: 'flex', gap: 8, marginBottom: 20 }}>
        {['all', 'info', 'warn', 'error'].map(l => (
          <button key={l} onClick={() => setFilter(l as any)} style={{
            padding: '6px 16px', borderRadius: 6, cursor: 'pointer',
            background: filter === l ? '#a78bfa' : '#27272a',
            color: filter === l ? '#fff' : '#a1a1aa',
            border: 'none', fontSize: 13,
          }}>
            {filterLabels[l]}
          </button>
        ))}
      </div>

      {filtered.length === 0 && <div style={{ color: '#71717a' }}>暂无告警。</div>}

      {filtered.map(alert => (
        <div key={alert.id} style={{
          background: '#18181b', border: '1px solid #27272a', borderRadius: 8,
          padding: '12px 16px', marginBottom: 8, display: 'flex',
          justifyContent: 'space-between', alignItems: 'center',
          opacity: alert.acknowledged ? 0.5 : 1,
        }}>
          <div>
            <span style={{
              fontSize: 11, padding: '2px 6px', borderRadius: 4, marginRight: 8,
              background: levelBg(alert.level), color: levelColor(alert.level),
            }}>
              {filterLabels[alert.level] || alert.level}
            </span>
            <span style={{ fontSize: 13 }}>{alert.message}</span>
            <span style={{ fontSize: 11, color: '#71717a', marginLeft: 12 }}>{alert.project_id}</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontSize: 11, color: '#71717a' }}>{alert.timestamp?.slice(0, 19)}</span>
            {!alert.acknowledged && (
              <button onClick={() => handleAck(alert.id)} style={{
                padding: '4px 10px', borderRadius: 4, border: '1px solid #3f3f46',
                background: '#27272a', color: '#a1a1aa', cursor: 'pointer', fontSize: 12,
              }}>
                确认
              </button>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}

function levelColor(l: string): string {
  if (l === 'error') return '#f87171'
  if (l === 'warn') return '#fbbf24'
  return '#60a5fa'
}

function levelBg(l: string): string {
  if (l === 'error') return '#f8717122'
  if (l === 'warn') return '#fbbf2422'
  return '#60a5fa22'
}
