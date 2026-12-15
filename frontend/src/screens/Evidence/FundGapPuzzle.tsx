import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { fundGapErrorText, getFundGapPuzzle, submitFundGapPuzzle, type FundGapPuzzle } from '../../api/puzzleApi'
import { ApiHttpError } from '../../api/httpApi'
import { investigate } from '../../api/investigationApi'
import { progressErrorText } from '../../api/progressApi'
import { FUND_GAP_RECORD_ACTION } from '../../data/npcActions'
import { useGameStore } from '../../store/gameStore'
import styles from './FundGapPuzzle.module.css'

const won = (n: number) => n.toLocaleString('ko-KR')

/** 퍼즐 모달: 금액이 맞지 않는 행을 모두 골라 제출. 정답 표시·힌트 없음, 판정은 서버 */
function PuzzleModal({ sessionId, initial, host, onClose }: { sessionId: string; initial: FundGapPuzzle; host: Element; onClose: () => void }) {
  const [puzzle, setPuzzle] = useState(initial)
  const [picked, setPicked] = useState<string[]>([])
  const [msg, setMsg] = useState<{ text: string; ok?: boolean } | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    // Esc는 퍼즐만 닫는다(바깥 증거함 팝업까지 닫히지 않게 먼저 가로챈다)
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onClose() } }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [onClose])

  const toggle = (id: string) => setPicked((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]))
  // 정답 뒤 회계 자료 받기(팀장 합의: 퍼즐 응답 revision으로 조사 호출). 실패하면 「관련 자료 확인」으로 다시 받는다
  const [recordDone, setRecordDone] = useState(false)
  const collectRecord = async (revision: number) => {
    try {
      const r = await investigate(sessionId, FUND_GAP_RECORD_ACTION, revision)
      await useGameStore.getState().handleEvents(r.created ? [{ type: 'evidence_found', id: r.evidenceId }] : [])
      setRecordDone(true)
      setMsg({ text: r.created ? '분석이 확인되어 새 자료를 확보했습니다. 증거함에서 확인하세요.' : '분석이 확인되었습니다. 관련 자료는 이미 확보했습니다.', ok: true })
    } catch (e) {
      setMsg({ text: `분석은 확인되었습니다. 관련 자료는 받지 못했습니다. ${progressErrorText(e)}` })
    } finally {
      await useGameStore.getState().refresh().catch(() => undefined)
    }
  }
  // 다시 들어온 사람용: 최신 revision을 받아 다시 시도
  const retryRecord = async () => {
    setBusy(true)
    try { const p = await getFundGapPuzzle(sessionId); setPuzzle(p); await collectRecord(p.revision) }
    catch (e) { setMsg({ text: progressErrorText(e) }) }
    finally { setBusy(false) }
  }

  const submit = async () => {
    setBusy(true); setMsg(null)
    try {
      const r = await submitFundGapPuzzle(sessionId, puzzle.revision, picked)
      setPuzzle((p) => ({ ...p, revision: r.revision, completed: r.completed }))
      if (r.accepted) {
        await collectRecord(r.revision)
      } else {
        setMsg({ text: '선택한 행이 맞지 않습니다. 다시 확인해 보세요.' })
      }
    } catch (e) {
      if (e instanceof ApiHttpError && e.status === 409) {
        try { setPuzzle(await getFundGapPuzzle(sessionId)) } catch { /* 안내만 */ }
      }
      setMsg({ text: fundGapErrorText(e) })
    } finally {
      setBusy(false)
    }
  }

  return createPortal(
    <div className={styles.backdrop} onClick={onClose}>
      <div className={styles.modal} role="dialog" aria-modal="true" aria-label="자금 공백 분석" onClick={(e) => e.stopPropagation()}>
        <header>
          <h3 className="serif">자금 공백 분석</h3>
          <button type="button" className={styles.close} onClick={onClose} autoFocus>닫기</button>
        </header>
        <p className={styles.lead}>장부 금액과 공지 금액이 일치하지 않는 행을 모두 고른 뒤 제출하세요.</p>
        <table className={styles.table}>
          <thead><tr><th scope="col">선택</th><th scope="col">거래 코드</th><th scope="col">장부 금액</th><th scope="col">공지 금액</th></tr></thead>
          <tbody>
            {puzzle.rows.map((row) => (
              <tr key={row.rowId} className={picked.includes(row.rowId) ? styles.on : undefined}>
                <td><input type="checkbox" checked={picked.includes(row.rowId)} disabled={puzzle.completed} onChange={() => toggle(row.rowId)} aria-label={`${row.transactionCode} 선택`} /></td>
                <td className={styles.code}>{row.transactionCode}</td>
                <td className={styles.num}>{won(row.ledgerAmount)}</td>
                <td className={styles.num}>{won(row.noticeAmount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {msg && <p className={msg.ok ? styles.ok : styles.msg} role="status">{msg.text}</p>}
        <footer>
          {puzzle.completed
            ? <>
                <span className={styles.done}>분석을 마쳤습니다</span>
                {!recordDone && <button type="button" className={styles.submit} disabled={busy} onClick={() => void retryRecord()}>{busy ? '확인 중…' : '관련 자료 확인'}</button>}
              </>
            : <button type="button" className={styles.submit} disabled={busy || picked.length === 0} onClick={() => void submit()}>{busy ? '확인 중…' : `제출 (${picked.length}행)`}</button>}
        </footer>
      </div>
    </div>,
    host,
  )
}

/** 비교 중인 증거가 퍼즐 관련 증거와 같은지(순서 무관). 필드가 없는 예전 서버면 통과 */
const matches = (required: string[] | undefined, picks: string[]) =>
  !required || (required.length === picks.length && required.every((id) => picks.includes(id)))

/** 증거 비교 화면의 「자금 공백 분석」 버튼. 서버가 퍼즐을 열어 주고 관련 증거를 비교 중일 때만 보인다 */
export default function FundGapEntry({ enabled, picks, launchPuzzle }: {
  enabled: boolean
  picks: string[]
  launchPuzzle?: FundGapPuzzle
}) {
  const sessionId = useGameStore((s) => s.session?.sessionId)
  const revision = useGameStore((s) => s.session?.revision)
  const picksKey = [...picks].sort().join(',')
  const [puzzle, setPuzzle] = useState<FundGapPuzzle | null>(null)
  const [preparing, setPreparing] = useState(false)
  const [open, setOpen] = useState(false)
  const btnRef = useRef<HTMLButtonElement>(null)
  const autoOpened = useRef(new Set<string>())
  const lastLaunch = useRef<FundGapPuzzle | undefined>(undefined)
  const pendingLaunch = useRef<FundGapPuzzle | null>(null)

  // Reset comparison state, but never dismiss a live puzzle solely because
  // submitting an answer or collecting its reward increments the revision.
  useEffect(() => {
    setPuzzle(null); setPreparing(false); setOpen(false)
    pendingLaunch.current = null
    lastLaunch.current = undefined
  }, [enabled, sessionId, picksKey])

  useEffect(() => {
    if (!enabled || !sessionId || open) return
    let alive = true
    setPreparing(false)
    // Reuse an explicitly requested, current server-authorized puzzle once.
    if (launchPuzzle) {
      if (lastLaunch.current !== launchPuzzle && launchPuzzle.revision === revision &&
          matches(launchPuzzle.requiredEvidenceIds, picks)) {
        lastLaunch.current = launchPuzzle
        pendingLaunch.current = launchPuzzle
        setPuzzle(launchPuzzle)
        return
      }
    }
    // A previous 403 is not permanent: retry after an inference changes the
    // revision, or after the selected pair changes while enabled stays true.
    getFundGapPuzzle(sessionId)
      .then((p) => {
        const latest = useGameStore.getState().session
        if (!alive || latest?.sessionId !== sessionId ||
            latest.currentChapter !== 'CH02' || latest.phase !== 'INVESTIGATION' ||
            (latest.revision !== undefined && latest.revision !== p.revision)) return
        setPuzzle(p)
      })
      .catch((e) => {
        if (!alive) return
        setPuzzle(null)
        setPreparing(e instanceof ApiHttpError && e.status === 503)
      })
    return () => { alive = false }
  }, [enabled, sessionId, revision, picksKey, launchPuzzle, open])

  // Wait until the entry button is mounted so the portal uses the correct
  // enclosing dialog. Closing the modal does not trigger another automatic open.
  useEffect(() => {
    if (!enabled || !sessionId || open || !puzzle || !btnRef.current ||
        (revision !== undefined && puzzle.revision !== revision)) return
    const ids = puzzle.requiredEvidenceIds
    const explicit = pendingLaunch.current === puzzle
    const current = useGameStore.getState().session
    const approvedPair = Array.isArray(ids) && ids.length === 2 &&
      new Set(ids).size === 2 && matches(ids, picks) &&
      ids.every(id => current?.foundEvidence.includes(id))
    if (!explicit && (!approvedPair || puzzle.completed)) return
    const key = `${sessionId}:${puzzle.puzzleId}`
    if (!explicit && autoOpened.current.has(key)) return
    pendingLaunch.current = null
    autoOpened.current.add(key)
    setOpen(true)
  }, [enabled, sessionId, revision, picksKey, puzzle, open])

  if (!enabled || !sessionId) return null
  if (preparing) return <button type="button" className={`btn ${styles.entry}`} disabled title={fundGapErrorText(new ApiHttpError('', 503))}>자금 공백 분석 · 준비 중</button>
  if (!puzzle || !sessionId || !matches(puzzle.requiredEvidenceIds, picks) ||
      (!open && revision !== undefined && puzzle.revision !== revision)) return null
  return (
    <>
      <button ref={btnRef} type="button" className={`btn ${styles.entry}`} onClick={() => setOpen(true)}>
        자금 공백 분석{puzzle.completed ? ' · 완료' : ''}
      </button>
      {/* 통합 화면에서는 증거함이 <dialog>(최상위층) 안에 있으므로 그 안에 띄워야 위에 보인다 */}
      {open && <PuzzleModal sessionId={sessionId} initial={puzzle} host={btnRef.current?.closest('dialog') ?? document.body} onClose={() => setOpen(false)} />}
    </>
  )
}
