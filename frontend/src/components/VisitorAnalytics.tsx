import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { request } from '../api/httpApi'

const CONSENT = 'case001-analytics-choice-v1'
const VISITOR = 'case001-analytics-visitor-v1'
const ROUTE = '/games/analytics/visit'
type Choice = 'yes' | 'no' | null

function savedChoice(): Choice {
  try {
    const value = localStorage.getItem(CONSENT)
    return value === 'yes' || value === 'no' ? value : null
  } catch { return null }
}

export default function VisitorAnalytics() {
  const { pathname } = useLocation()
  const [enabled, setEnabled] = useState(false)
  const [choice, setChoice] = useState<Choice>(savedChoice)
  const [editing, setEditing] = useState(false)

  useEffect(() => {
    let alive = true
    void request<{ enabled: boolean }>(ROUTE, { credentials: 'omit', cache: 'no-store' }, 3000)
      .then(value => { if (alive) setEnabled(value.enabled === true) })
      .catch(() => {})
    return () => { alive = false }
  }, [])

  useEffect(() => {
    const sync = () => setChoice(savedChoice())
    window.addEventListener('storage', sync)
    return () => window.removeEventListener('storage', sync)
  }, [])

  // A visible, opted-in browser counts at most once per UTC hour on the server.
  useEffect(() => {
    if (!enabled || choice !== 'yes') return
    let busy = false
    let lastHour = ''
    const ping = async () => {
      if (busy || document.visibilityState !== 'visible') return
      try {
        if (localStorage.getItem(CONSENT) !== 'yes') return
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
  }, [enabled, choice])

  const choose = (value: 'yes' | 'no') => {
    try {
      localStorage.setItem(CONSENT, value)
      if (value === 'no') localStorage.removeItem(VISITOR)
      setChoice(value)
      setEditing(false)
    } catch { setChoice('no'); setEditing(false) }
  }

  if (!enabled || pathname !== '/') return null
  if (choice !== null && !editing) return (
    <button type="button" onClick={() => setEditing(true)} style={{ position: 'fixed', bottom: 8, right: 8, zIndex: 40, fontSize: 12 }}>이용통계 설정</button>
  )
  return (
    <aside aria-label="선택적 이용통계" style={{ position: 'fixed', bottom: 12, right: 12, zIndex: 40, maxWidth: 'min(360px, calc(100vw - 24px))', padding: 16, background: '#151719', color: '#f3f0e8', border: '1px solid #85775e', borderRadius: 8, fontSize: 13 }}>
      <p>이번 7일 운영 분석을 위해 무작위 브라우저 식별자와 방문 시간대를 기록합니다. 동의하지 않아도 게임을 이용할 수 있으며 이 설정에서 이후 수집을 중단할 수 있습니다.</p>
      <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
        <button type="button" className="btn" onClick={() => choose('yes')}>동의</button>
        <button type="button" className="btn" onClick={() => choose('no')}>거부 / 동의 철회</button>
      </div>
    </aside>
  )
}
