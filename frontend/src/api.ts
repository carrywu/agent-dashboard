const BASE = ''

async function fetchJSON(path: string) {
  const res = await fetch(BASE + path, {
    headers: { 'Authorization': 'Bearer dashboard-local-token-2026' },
  })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

async function postJSON(path: string, body: any) {
  const res = await fetch(BASE + path, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': 'Bearer dashboard-local-token-2026',
    },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export const api = {
  overview: () => fetchJSON('/api/overview'),
  project: (id: string) => fetchJSON(`/api/project/${id}`),
  workers: (id: string) => fetchJSON(`/api/project/${id}/workers`),
  logs: (id: string, lines = 50) => fetchJSON(`/api/project/${id}/logs?lines=${lines}`),
  reports: (id: string) => fetchJSON(`/api/project/${id}/reports`),
  reportContent: (id: string, name: string) => fetchJSON(`/api/project/${id}/report/${name}`),
  timeline: (id?: string) => fetchJSON(`/api/timeline${id ? `?project_id=${id}` : ''}`),
  alerts: (id?: string) => fetchJSON(`/api/alerts${id ? `?project_id=${id}` : ''}`),
  ackAlert: (id: number) => postJSON(`/api/alerts/${id}/ack`, {}),
  settings: () => fetchJSON('/api/settings'),
  processes: () => fetchJSON('/api/processes'),
  gpu: () => fetchJSON('/api/gpu'),
  fileChanges: (id?: string) => fetchJSON(`/api/file-changes${id ? `?project_id=${id}` : ''}`),
  runWorker: (projectId: string, worker: string, promptFile?: string) =>
    postJSON('/api/control/run-worker', { project_id: projectId, worker, prompt_file: promptFile || '' }),
  orchestratorCmd: (projectId: string, command: string) =>
    postJSON('/api/control/orchestrator', { project_id: projectId, command }),
  // v1.1 APIs
  runtimeDecision: (id: string) => fetchJSON(`/api/project/${id}/runtime-decision`),
  latestReports: (id: string) => fetchJSON(`/api/project/${id}/latest-reports`),
  activity: (id: string) => fetchJSON(`/api/project/${id}/activity`),
  continueManaged: (projectId: string) => postJSON('/api/control/continue', { project_id: projectId }),
  startRuntime: (projectId: string) => postJSON('/api/control/start-runtime', { project_id: projectId }),
  enterM3Target: (projectId: string) => postJSON('/api/control/enter-m3-target', { project_id: projectId }),
  stopActiveWorker: (projectId: string) => postJSON('/api/control/stop-active-worker', { project_id: projectId, confirm: true }),
  timelineEntries: (id?: string) => fetchJSON(`/api/timeline-entries${id ? `?project_id=${id}` : ''}`),
}

export function connectWS(onMessage: (data: any) => void): WebSocket {
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const ws = new WebSocket(`${protocol}//${location.host}/ws`)
  ws.onmessage = (e) => {
    try {
      onMessage(JSON.parse(e.data))
    } catch {}
  }
  ws.onclose = () => {
    setTimeout(() => connectWS(onMessage), 3000)
  }
  return ws
}
