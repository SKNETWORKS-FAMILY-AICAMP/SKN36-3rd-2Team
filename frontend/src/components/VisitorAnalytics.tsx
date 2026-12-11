import { useEffect, useState } from 'react'
import { request } from '../api/httpApi'

const VISITOR = 'case001-analytics-visitor-v1'
const ROUTE = '/games/analytics/visit'

export default function VisitorAnalytics() {
  const [enabled, setEnabled] = useState(false)

  useEffect(() => {
    let alive = true
    void request<{ enabled: boolean }>(ROUTE, { credentials: 'omit', cache: 'no-store' }, 3000)
      .then(value => { if (alive) setEnabled(value.enabled === true) })
      .catch(() => {})
    return () => { alive = false }
  }, [])

  // A visible browser counts at most once per UTC hour on the server.
  useEffect(() => {
    if (!enabled) return
    let busy = false
    let lastHour = ''
    const ping = async () => {
      if (busy || document.visibilityState !== 'visible') return
      try {
        const hour = new Date().toISOString().slice(0, 13)
        if (lastHour === hour) return
        let id = localStorage.getItem(VISITOR)
        if (!id) {
          id = crypto.randomUUID()
          localStorage.setItem(VISITOR, id)
        }
        busy = true
        await request<{ recorded: boolean }>(ROUTE, {
          method: 'POST', credentials: 'omit', cache: 'no-store',
          body: JSON.stringify({ visitorId: id }),
        }, 3000)
        lastHour = hour
      } catch { /* Analytics must not block the game. */ }
      finally { busy = false }
    }
    void ping()
    const timer = window.setInterval(() => { void ping() }, 60000)
    const visible = () => { void ping() }
    document.addEventListener('visibilitychange', visible)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [enabled])

  return null
}
