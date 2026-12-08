import { useEffect, useState } from 'react'
import { submitInference, progressErrorText } from '../../api/progressApi'
import { useGameStore } from '../../store/gameStore'
import styles from './FundGapPuzzle.module.css'

/** 증거 비교 화면의 「추론 제출」. 맞는 조합인지는 서버가 정하고, 화면에는 결과 한 줄만 보인다(추론 내용은 보이지 않음) */
export default function InferenceEntry({ picks }: { picks: string[] }) {
  const session = useGameStore((s) => s.session)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ text: string; ok?: boolean } | null>(null)
  useEffect(() => setMsg(null), [picks.join()])

  if (!session || session.phase !== 'INVESTIGATION' || (picks.length < 2 || picks.length > 3)) return null

  const submit = async () => {
    if (busy || session.revision === undefined) return
    setBusy(true); setMsg(null)
    try {
      const r = await submitInference(session.sessionId, session.revision, picks)
      setMsg(r.accepted
        ? { text: '선택한 자료를 잇는 추론이 수사 기록에 남았습니다.', ok: true }
        : { text: '선택한 자료로는 새로 확인되는 것이 없습니다.' })
    } catch (e) {
      setMsg({ text: progressErrorText(e) })
    } finally {
      // 추론이 받아들여지면 revision이 바뀌고, 스토리 이벤트는 화면이 알아서 띄운다
      await useGameStore.getState().refresh().catch(() => undefined)
      setBusy(false)
    }
  }

  return (
    <>
      <button type="button" className={`btn ${styles.entry}`} disabled={busy} onClick={() => void submit()}>
        {busy ? '확인 중…' : '추론 제출'}
      </button>
      {msg && <p className={msg.ok ? styles.ok : styles.msg} role="status">{msg.text}</p>}
    </>
  )
}