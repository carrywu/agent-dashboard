import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api'

export default function ProjectDetail() {
  const { projectId } = useParams()
  const [data, setData] = useState<any>(null)

  useEffect(() => {
    if (projectId) api.project(projectId).then(setData).catch(console.error)
  }, [projectId])

  if (!data) return <div style={{ color: '#a1a1aa' }}>加载中...</div>

  const status = data.status
  const card = data.card
  const tmux = status.tmux

  return (
    <div>
      <h1 style={{ fontSize: 24, fontWeight: 700, marginBottom: 8 }}>{status.name}</h1>
      <div style={{ fontSize: 13, color: '#a1a1aa', marginBottom: 24 }}>{status.root}</div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        {/* Tmux 信息 */}
        <section style={cardStyle}>
          <h2 style={sectionTitle}>Tmux Session: {tmux.name}</h2>
          <div style={{ marginBottom: 8 }}>
            状态: <b style={{color: tmux.exists ? "#6ee7b7" : "#f87171"}}>{tmux.exists ? "运行中" : "未找到"}</b>
          </div>
          <div style={{marginBottom: 8}}>活跃窗口: <b>{tmux.active_window || "无"}</b></div>
          <table style={{ width: '100%', fontSize: 13, borderCollapse: 'collapse' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid #27272a' }}>
                <th style={thStyle}>窗口</th>
                <th style={thStyle}>命令</th>
                <th style={thStyle}>活跃</th>
              </tr>
            </thead>
            <tbody>
              {tmux.windows?.map((w: any) => (
                <tr key={w.name} style={{ borderBottom: '1px solid #1e1e22' }}>
                  <td style={tdStyle}>{w.name}</td>
                  <td style={tdStyle}>{w.pane_command || 'bash'}</td>
                  <td style={tdStyle}>
                    <span style={{
                      display: 'inline-block', width: 8, height: 8, borderRadius: '50%',
                      background: w.active ? '#6ee7b7' : '#3f3f46',
                    }} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        {/* 关键文件 */}
        <section style={cardStyle}>
          <h2 style={sectionTitle}>关键文件</h2>
          {status.key_files?.map((kf: any) => (
            <div key={kf.name} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid #1e1e22', fontSize: 13 }}>
              <span>
                <span style={{ display: 'inline-block', width: 8, height: 8, borderRadius: '50%', background: kf.exists ? '#6ee7b7' : '#f87171', marginRight: 8 }} />
                {kf.name}
              </span>
              <span style={{ color: '#71717a' }}>{kf.mtime_str || '—'}</span>
            </div>
          ))}
        </section>

        {/* 相关进程 */}
        <section style={cardStyle}>
          <h2 style={sectionTitle}>相关进程 ({status.processes?.length || 0})</h2>
          <div style={{ maxHeight: 300, overflow: 'auto' }}>
            {status.processes?.map((p: any) => (
              <div key={p.pid} style={{ padding: '4px 0', fontSize: 12, borderBottom: '1px solid #1e1e22' }}>
                <span style={{ color: '#a78bfa', marginRight: 8 }}>PID {p.pid}</span>
                <span style={{ color: '#6ee7b7' }}>{p.name}</span>
                <span style={{ color: '#71717a', marginLeft: 8 }}>{p.cmdline?.slice(0, 80)}</span>
                <span style={{ float: 'right', color: '#71717a' }}>{p.memory_mb}MB</span>
              </div>
            ))}
          </div>
        </section>

        {/* 行测系统 M 阶段详情 */}
        {data.card_type === 'exam' && card && (
          <section style={cardStyle}>
            <h2 style={sectionTitle}>M 阶段分析</h2>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
              <Metric label="当前阶段" value={card.current_m_stage || 'M2'} />
              <Metric label="M2 通过" value={card.m2_pass === null ? '未知' : card.m2_pass ? '是' : '否'} color={card.m2_pass ? '#6ee7b7' : '#f87171'} />
              <Metric label="第 7 题" value={card.q7_recovered === null ? '未知' : card.q7_recovered ? '已恢复' : '未恢复'} />
              <Metric label="回退失败" value={String(card.fallback_failed_count)} color={card.fallback_failed_count > 0 ? '#fbbf24' : '#6ee7b7'} />
              <Metric label="文本跨度" value={card.source_text_span_coverage || '无'} />
              <Metric label="材料分组" value={card.material_group_coverage || '无'} />
            </div>
            {Object.keys(card.latest_reports || {}).length > 0 && (
              <div style={{ marginTop: 12 }}>
                <div style={{ fontSize: 12, color: '#71717a', marginBottom: 4 }}>最新报告</div>
                {Object.entries(card.latest_reports).map(([name, ts]) => (
                  <div key={name} style={{ fontSize: 12, color: '#a1a1aa' }}>{name}: {String(ts)}</div>
                ))}
              </div>
            )}
          </section>
        )}

      </div>

      {/* 最近日志 */}
      {status.recent_logs && (
        <section style={{ ...cardStyle, marginTop: 20 }}>
          <h2 style={sectionTitle}>最近日志</h2>
          <pre style={{ fontSize: 12, color: '#a1a1aa', whiteSpace: 'pre-wrap', maxHeight: 300, overflow: 'auto' }}>
            {status.recent_logs}
          </pre>
        </section>
      )}

      {/* 报告列表 */}
      <section style={{ ...cardStyle, marginTop: 20 }}>
        <h2 style={sectionTitle}>报告 ({status.recent_reports?.length || 0})</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 8 }}>
          {status.recent_reports?.map((r: any) => (
            <div key={r.name} style={{ background: '#1e1e22', padding: '8px 12px', borderRadius: 4, fontSize: 13 }}>
              <div style={{ fontWeight: 500 }}>{r.name}</div>
              <div style={{ fontSize: 11, color: '#71717a' }}>{r.size}B — {r.mtime_str}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}

function Metric({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div style={{ background: '#1e1e22', padding: '8px 12px', borderRadius: 4 }}>
      <div style={{ fontSize: 11, color: '#71717a', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 15, fontWeight: 600, color: color || '#e4e4e7' }}>{value}</div>
    </div>
  )
}

const cardStyle: React.CSSProperties = {
  background: '#18181b',
  border: '1px solid #27272a',
  borderRadius: 8,
  padding: 20,
}

const sectionTitle: React.CSSProperties = {
  fontSize: 15,
  fontWeight: 600,
  marginBottom: 12,
  color: '#e4e4e7',
}

const thStyle: React.CSSProperties = {
  textAlign: 'left',
  padding: '6px 8px',
  color: '#71717a',
  fontWeight: 500,
}

const tdStyle: React.CSSProperties = {
  padding: '6px 8px',
}
