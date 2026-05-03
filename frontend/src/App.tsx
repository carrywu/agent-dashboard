import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Overview from './pages/Overview'
import ProjectDetail from './pages/ProjectDetail'
import Workers from './pages/Workers'
import Logs from './pages/Logs'
import Reports from './pages/Reports'
import Timeline from './pages/Timeline'
import Alerts from './pages/Alerts'
import Settings from './pages/Settings'

const navItems = [
  { path: '/', label: '总览' },
  { path: '/workers', label: '工作节点' },
  { path: '/logs', label: '实时日志' },
  { path: '/reports', label: '报告' },
  { path: '/timeline', label: '执行历史' },
  { path: '/alerts', label: '告警' },
  { path: '/settings', label: '设置' },
]

export default function App() {
  return (
    <BrowserRouter>
      <div style={{ display: 'flex', minHeight: '100vh' }}>
        <nav style={{
          width: 200, background: '#18181b', borderRight: '1px solid #27272a',
          padding: '16px 0', flexShrink: 0,
        }}>
          <div style={{ padding: '0 16px 16px', fontSize: 18, fontWeight: 700, color: '#a78bfa' }}>
            Agent 控制台
          </div>
          {navItems.map(item => (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === '/'}
              style={({ isActive }) => ({
                display: 'block',
                padding: '10px 16px',
                color: isActive ? '#a78bfa' : '#a1a1aa',
                textDecoration: 'none',
                background: isActive ? '#27272a' : 'transparent',
                fontSize: 14,
              })}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <main style={{ flex: 1, padding: 24, overflow: 'auto' }}>
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/project/:projectId" element={<ProjectDetail />} />
            <Route path="/workers" element={<Workers />} />
            <Route path="/logs" element={<Logs />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/timeline" element={<Timeline />} />
            <Route path="/alerts" element={<Alerts />} />
            <Route path="/settings" element={<Settings />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
