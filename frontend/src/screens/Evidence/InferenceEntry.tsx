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
      const statusText: Record<string, string> = {
        accepted: '선택한 자료를 잇는 추론이 수사 기록에 남았습니다.',
        chapter_ready: '추론이 기록되었습니다. 최종 추리 챕터로 이동할 준비가 되었습니다.',
        already_known: '이 자료 관계는 이미 수사 기록에 반영되어 있습니다.',
        needs_more_investigation: '아직 진행 조건이 남아 있습니다. 공개된 장소와 인물을 더 조사하세요.',
        no_new: '선택한 자료로는 새로 확인되는 것이 없습니다.',
        follow_up_required: '추론은 확인되었지만 관련 인물의 후속 면담이 남아 있습니다.',
      }
      const status = r.status ?? (r.accepted ? 'accepted' : 'no_new')
      // 서버가 공개한 의미를 우선 표시한다. 상태별 기본 문구는 구형 응답의
      // meaning 누락 시에만 사용해, 승인된 설명을 UI가 덮어쓰지 않게 한다.
      const text = r.meaning || statusText[status] || statusText.no_new
      setMsg({
        text: r.chapterBlockers?.length
          ? `${text} ${r.chapterBlockers.join(' ')}`
          : text,
        ok: Boolean(r.accepted),
      })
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
