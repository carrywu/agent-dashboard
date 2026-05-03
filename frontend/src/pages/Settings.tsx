import { useEffect, useState } from 'react'
import { api } from '../api'

export default function Settings() {
  const [settings, setSettings] = useState<any>(null)
  const [processes, setProcesses] = useState<any[]>([])

  useEffect(() => {
    api.settings().then(setSettings).catch(console.error)
    api.processes().then(d => setProcesses(d.processes || [])).catch(console.error)
  }, [])

  if (!settings) return <div style={{ color: '#a1a1aa' }}>加载中...</div>

  return (
    <div>
      <h1 style={{ fontSize: 24, fontWeight: 700, marginBottom: 24 }}>设置</h1>

      <section style={cardStyle}>
        <h2 style={sectionTitle}>服务器</h2>
        <div style={{ fontSize: 13, color: '#a1a1aa' }}>
          <div>监听地址: <b>{settings.server.host}</b></div>
          <div>端口: <b>{settings.server.port}</b></div>
        </div>
      </section>

      <section style={{ ...cardStyle, marginTop: 16 }}>
        <h2 style={sectionTitle}>项目配置 (projects.yaml)</h2>
        {Object.entries(settings.projects).map(([pid, cfg]: [string, any]) => (
          <div key={pid} style={{
            background: '#1e1e22', borderRadius: 6, padding: 16, marginBottom: 12,
          }}>
            <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 8 }}>{cfg.name} <span style={{ color: '#71717a', fontWeight: 400 }}>({pid})</span></h3>
            <div style={{ fontSize: 12, color: '#a1a1aa', display: 'grid', gap: 4 }}>
              <div>项目根目录: <code style={{ color: '#a78bfa' }}>{cfg.root}</code></div>
              <div>Tmux Session: <code style={{ color: '#a78bfa' }}>{cfg.tmux_session}</code></div>
              <div>编排脚本: <code style={{ color: '#a78bfa' }}>{cfg.orchestrator}</code></div>
              <div>Worker: {cfg.workers?.join(', ')}</div>
              <div>卡片类型: <code style={{ color: '#a78bfa' }}>{cfg.card_type}</code></div>
              <div>报告目录: {cfg.report_dirs?.join(', ')}</div>
              <div>关键文件:</div>
              <ul style={{ marginLeft: 16 }}>
                {Object.entries(cfg.key_files || {}).map(([k, v]) => (
                  <li key={k}>{k}: <code>{String(v)}</code></li>
                ))}
              </ul>
            </div>
          </div>
        ))}
      </section>

      <section style={{ ...cardStyle, marginTop: 16 }}>
        <h2 style={sectionTitle}>安全策略</h2>
        <div style={{ fontSize: 12, color: '#a1a1aa', display: 'grid', gap: 8 }}>
          <div>
            <div style={{ color: '#71717a', marginBottom: 4 }}>白名单命令:</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
              {['run-worker', 'status', 'start', 'stop', 'resume', 'continue', 'enter-m3', 'stop-worker'].map(c => (
                <span key={c} style={{
                  fontSize: 11, padding: '2px 8px', borderRadius: 4,
                  background: '#064e3b22', color: '#6ee7b7', border: '1px solid #064e3b',
                }}>{c}</span>
              ))}
            </div>
          </div>
          <div>
            <div style={{ color: '#71717a', marginBottom: 4 }}>脱敏规则:</div>
            <div>自动遮盖 sk-*, Bearer token, API_KEY, password 等敏感信息</div>
          </div>
          <div>
            <div style={{ color: '#71717a', marginBottom: 4 }}>禁止读取:</div>
            <div>.env, *.env, *.key, *.pem</div>
          </div>
        </div>
      </section>

      <section style={{ ...cardStyle, marginTop: 16 }}>
        <h2 style={sectionTitle}>相关进程 ({processes.length})</h2>
        <div style={{ maxHeight: 400, overflow: 'auto' }}>
          {processes.map(p => (
            <div key={p.pid} style={{
              display: 'flex', justifyContent: 'space-between', alignItems: 'center',
              padding: '6px 0', borderBottom: '1px solid #27272a', fontSize: 12,
            }}>
              <div>
                <span style={{ color: '#a78bfa', marginRight: 8 }}>PID {p.pid}</span>
                <span style={{ color: '#6ee7b7' }}>{p.name}</span>
              </div>
              <div style={{ color: '#71717a', maxWidth: 400, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {p.cmdline}
              </div>
              <div style={{ color: '#71717a' }}>{p.memory_mb}MB</div>
            </div>
          ))}
        </div>
      </section>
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
  fontSize: 16,
  fontWeight: 600,
  marginBottom: 12,
}
