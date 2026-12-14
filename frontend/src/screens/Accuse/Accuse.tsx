import { useEffect, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Lock } from 'lucide-react'
import TopNav from '../../components/TopNav'
import CharacterPortrait from '../../components/CharacterPortrait'
import { NPC_PUBLIC, npcName } from '../../data/characters'
import { evidenceName, useGameStore } from '../../store/gameStore'
import { api } from '../../api/client'
import { ApiHttpError } from '../../api/httpApi'
import { isExpandedSession, isGameOver, type AccuseResponse, type ReconstructionAxis, type ReconstructionSelections } from '../../api/types'
import { EvidenceCompare } from '../Evidence/EvidenceParts'
import { withParticle } from '../../lib/korean'
import styles from './Accuse.module.css'

const RECON_ERROR: Record<number, string> = {
  403: '지금은 재구성을 제출할 수 없습니다. 보유하지 않은 증거가 포함됐을 수 있습니다.',
  409: '게임 상태가 바뀌었습니다. 다시 제출해 주세요.',
  422: '네 항목 모두 증거를 2~3개씩 골라 주세요.',
  503: '재구성 기능을 지금 사용할 수 없습니다.',
}

const RECON_AXES: { key: ReconstructionAxis; label: string }[] = [
  { key: 'motive', label: '동기' },
  { key: 'access', label: '접근' },
  { key: 'timeline', label: '시간' },
  { key: 'coverup', label: '은폐' },
]

const AXIS_HELP: Record<ReconstructionAxis, string> = {
  motive: '사건이 발생한 배경과 이해관계를 확인할 수 있는 근거를 선택합니다.',
  access: '관련 인물의 장소 접근 가능성과 이동 정황을 입증할 수 있는 근거를 선택합니다.',
  timeline: '사건 전후의 시간 흐름을 확인할 수 있는 독립적인 근거를 선택합니다.',
  coverup: '사건 이후 기록 변경 및 은폐 정황을 확인할 수 있는 근거를 선택합니다.',
}

const reconDraftKey = (sessionId: string) => `serin-reconstruction-draft:${sessionId}`

export default function Accuse() {
  const navigate = useNavigate()
  const session = useGameStore((s) => s.session)
  const ensure = useGameStore((s) => s.ensureSession)
  const final = useGameStore((s) => s.final)
  const accuse = useGameStore((s) => s.accuse)

  const [quitting, setQuitting] = useState(false)
  const giveUp = useGameStore(s => s.giveUp)
  const [suspect, setSuspect] = useState<string | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [miss, setMiss] = useState<AccuseResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  // 사건 재구성: 항목별로 고른 증거 ID. accepted = 서버가 재구성을 인정함
  const [recon, setRecon] = useState<ReconstructionSelections>({})
  const [reconResult, setReconResult] = useState<'accepted' | 'rejected' | null>(null)
  // 증거를 고르는 중인 재구성 항목(창을 연 항목). 항목마다 전체 증거를 펼치지 않는다
  const [pickerAxis, setPickerAxis] = useState<ReconstructionAxis | null>(null)
  const [step, setStep] = useState(0)
  const [previewEvidence, setPreviewEvidence] = useState<string | null>(null)
  const evidence = useGameStore((s) => s.evidence)
  const refresh = useGameStore((s) => s.refresh)
  const loadEvidence = useGameStore((s) => s.loadEvidence)
  const showRecon = session?.currentChapter === 'CH04' && session.phase === 'INVESTIGATION'
  // 재구성 칩에 증거 이름을 보여주려고 보유 증거 상세를 불러온다 (이미 받은 건 캐시)
  const foundKey = (session?.foundEvidence ?? []).join(',')
  useEffect(() => {
    if (showRecon) session?.foundEvidence.forEach((id) => void loadEvidence(id))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [showRecon, foundKey])

  useEffect(() => {
    if (!session?.sessionId || !showRecon) return
    try {
      const raw = localStorage.getItem(reconDraftKey(session.sessionId))
      if (!raw) return
      const saved = JSON.parse(raw) as { recon?: ReconstructionSelections; step?: number }
      if (saved.recon && typeof saved.recon === 'object') {
        const safe: ReconstructionSelections = {}
        for (const axis of RECON_AXES) {
          const value = saved.recon[axis.key]
          if (Array.isArray(value) && value.every((id) => typeof id === 'string') && value.length <= 3) safe[axis.key] = value
        }
        setRecon(safe)
      }
      if (typeof saved.step === 'number' && Number.isInteger(saved.step)) setStep(Math.max(0, Math.min(RECON_AXES.length, saved.step)))
    } catch { /* 잘못된 초안은 무시하고 서버 상태를 따른다 */ }
  }, [session?.sessionId, showRecon])

  useEffect(() => {
    if (!session?.sessionId || !showRecon) return
    try { localStorage.setItem(reconDraftKey(session.sessionId), JSON.stringify({ recon, step })) } catch { /* 저장소 사용 불가 */ }
  }, [session?.sessionId, showRecon, recon, step])

  useEffect(() => {
    if (session?.reconstructionCompleted) setReconResult('accepted')
  }, [session?.reconstructionCompleted])

  useEffect(() => { void ensure() }, [ensure])
  const found = session?.foundEvidence ?? []

  if (final || session?.phase === 'FINISHED') return <Navigate to="/final" replace />

  const unlocked = session?.unlockedNpcs ?? []
  const can = !!session?.canAccuse
  const ready = can && !!suspect && unlocked.includes(suspect) && !busy

  const quit = async (suspectId: string, previous?: AccuseResponse) => {
    setBusy(true); setError(null)
    const message = await giveUp(suspectId, previous)
    // 성공하면 final이 생기면서 최종 화면으로 넘어간다
    if (message) { setError(message); setMiss(null); setQuitting(false) }
    setBusy(false)
  }

  const filled = RECON_AXES.filter(({ key }) => (recon[key]?.length ?? 0) >= 2)
  const activeAxis = RECON_AXES[Math.min(step, RECON_AXES.length - 1)]
  const activePicks = recon[activeAxis.key] ?? []
  const reviewStep = step === RECON_AXES.length
  const togglePick = (axis: ReconstructionAxis, id: string) => {
    setReconResult(null)
    setRecon((cur) => {
      const list = cur[axis] ?? []
      const next = list.includes(id) ? list.filter((x) => x !== id) : list.length < 3 ? [...list, id] : list
      return { ...cur, [axis]: next }
    })
  }
  const submitRecon = async () => {
    if (!session || busy) return
    setBusy(true); setError(null)
    try {
      // 2개 이상 고른 항목만 보낸다 (서버 규칙: 항목당 2~3개, 4항목 모두)
      const selections = Object.fromEntries(filled.map(({ key }) => [key, recon[key]!]))
      const result = await api.reconstruct(session.sessionId, selections)
      setReconResult(result.accepted ? 'accepted' : 'rejected')
      if (!result.accepted && result.meaning) setError(result.meaning)
    } catch (e) {
      const status = e instanceof ApiHttpError ? e.status : 0
      setError(RECON_ERROR[status] ?? '재구성을 제출하지 못했습니다. 잠시 후 다시 시도해 주세요.')
    } finally {
      setBusy(false)
    }
    await refresh().catch(() => undefined)
  }

  const submit = async () => {
    if (!suspect || busy) return
    setBusy(true); setError(null)
    try {
      const res = await accuse(suspect, [])
      setConfirm(false)
      if (isGameOver(res)) navigate('/final')
      else setMiss(res)
    } catch (e) {
      setConfirm(false)
      setError(e instanceof Error ? e.message : '지목에 실패했습니다.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={styles.page}>
      <TopNav />
      <main className={styles.main}>
        <header className={`${styles.head} page-head`}>
          <div>
            <h1 className="serif">범인 지목</h1>
            <p>범인으로 지목할 인물을 한 명 선택하세요. 지목 자격은 서버에 수집된 증거를 기준으로 검증합니다.</p>
          </div>
          <div className={styles.chances} aria-label={`남은 기회 ${session?.attemptsLeft ?? 0}번`}>
            남은 기회
            <span>{Array.from({ length: 3 }, (_, i) => <i key={i} className={i < (session?.attemptsLeft ?? 0) ? styles.live : ''} />)}</span>
          </div>
        </header>

        {!can && (
          <p className={styles.gate}>
            <Lock size={15} /> {session?.phase === 'PROLOGUE' ? '프롤로그를 마쳐야 지목할 수 있습니다.' : isExpandedSession(session) ? '지목하려면 증거 수와 수집 점수가 각각 절반 이상이어야 합니다.' : '지목하려면 증거 5개 이상과 수집 점수 11점 이상이 필요합니다.'} 현재 {session?.collection.score ?? 0}점 · 확보한 증거 {found.length}개 · 만난 인물 {unlocked.length}명.
            <br />① 인물 대화에서 사건 당일 행적·관계를 질문하고 ② 가진 증거를 제시해 반응을 보면 새 증거와 인물이 열립니다.
          </p>
        )}

        <section className={styles.readiness} aria-label="수사 준비 상태">
          <h2>수사 준비 상태</h2>
          <div className={styles.readinessGrid}>
            <span>증거 수집 <b>{found.length}개</b></span>
            <span>수사 점수 <b>{session?.collection.score ?? 0} / {session?.collection.total ?? 0}</b></span>
            <span>현재 챕터 <b>{session?.currentChapter ?? '—'}</b></span>
            <span>사건 재구성 <b>{session?.reconstructionCompleted ? '완료' : '미완료'}</b></span>
          </div>
          <div className={styles.readinessActions}>
            <button type="button" className="btn btn--sm" onClick={() => navigate('/play')}>추가 조사하기</button>
            {showRecon && <button type="button" className="btn btn--sm" onClick={() => setStep(0)}>사건 재구성하기</button>}
          </div>
        </section>

        {can && !session?.reconstructionCompleted && (
          <p className={styles.estimatedNotice} role="status">현재 범인을 지목할 수 있지만 사건을 충분히 입증하지 않은 상태입니다. 추가 조사 또는 사건 재구성을 완료하면 사건의 전말을 더 명확하게 확인할 수 있습니다.</p>
        )}

        {showRecon && (
          <section aria-label="사건 재구성" className={styles.recon}>
            <header className={styles.reconHead}>
              <div><h2>사건 재구성</h2><p>네 가지 입증 항목을 순서대로 작성합니다. 같은 증거를 여러 항목에 사용할 수 있으며, 정답 여부는 서버가 판정합니다.</p></div>
              <strong>STEP {reviewStep ? 5 : step + 1} / 5</strong>
            </header>
            <nav className={styles.reconSteps} aria-label="사건 재구성 단계">
              {RECON_AXES.map(({ key, label }, index) => (
                <button key={key} type="button" className={step === index ? styles.stepOn : ''} aria-current={step === index ? 'step' : undefined} onClick={() => setStep(index)}>
                  <span>{index + 1}</span>{label}<small>{recon[key]?.length ?? 0}/3</small>
                </button>
              ))}
              <button type="button" className={reviewStep ? styles.stepOn : ''} aria-current={reviewStep ? 'step' : undefined} onClick={() => setStep(RECON_AXES.length)}><span>5</span>검토</button>
            </nav>
            {!reviewStep ? (
              <div className={styles.reconStepBody}>
                <h3>{activeAxis.label}</h3>
                <p>{AXIS_HELP[activeAxis.key]}</p>
                <div className={styles.reconChips}>
                  {activePicks.map((id) => (
                    <button key={id} type="button" className={styles.chipOn} onClick={() => togglePick(activeAxis.key, id)} disabled={busy} aria-label={`${activeAxis.label}에서 ${id} ${evidenceName(id, evidence, session)} 빼기`}>
                      {evidenceName(id, evidence, session)} ✕
                    </button>
                  ))}
                  <button type="button" className={styles.pickBtn} onClick={() => { setPreviewEvidence(null); setPickerAxis(activeAxis.key) }} disabled={busy}>
                    {activePicks.length === 0 ? '+ 증거 고르기' : '+ 바꾸기'}
                  </button>
                </div>
                {previewEvidence && <div className={styles.reconPreview}><EvidenceCompare ids={[previewEvidence]} /></div>}
                <div className={styles.row}>
                  <button type="button" className="btn" onClick={() => setStep((value) => Math.max(0, value - 1))} disabled={step === 0}>이전</button>
                  <button type="button" className="btn btn--primary" onClick={() => setStep((value) => Math.min(RECON_AXES.length, value + 1))} disabled={activePicks.length < 2}>다음 단계</button>
                </div>
              </div>
            ) : (
              <div className={styles.reviewPanel}>
                <h3>전체 근거 확인</h3>
                <p>제출 전 선택한 근거와 누락 항목을 확인하세요. 이 화면은 정답을 미리 판정하지 않습니다.</p>
                <dl className={styles.reconSummary} aria-label="제출할 재구성 근거">
                  {RECON_AXES.map(({ key, label }) => (
                    <div key={key}><dt>{label}</dt><dd>{(recon[key] ?? []).length ? (recon[key] ?? []).map((id) => evidenceName(id, evidence, session)).join(' · ') : '누락 · 2~3개 필요'}</dd></div>
                  ))}
                </dl>
                <div className={styles.row}>
                  <button type="button" className="btn" onClick={() => setStep(RECON_AXES.length - 1)}>이전 단계</button>
                  <button type="button" className="btn btn--primary" disabled={busy || filled.length < RECON_AXES.length} onClick={() => void submitRecon()}>재구성 제출</button>
                </div>
              </div>
            )}
            {pickerAxis && (() => {
              const label = RECON_AXES.find((a) => a.key === pickerAxis)?.label ?? ''
              const picked = recon[pickerAxis] ?? []
              return (
                <div className={styles.pickerBackdrop} onClick={() => setPickerAxis(null)}>
                  <div className={styles.picker} role="dialog" aria-modal="true" aria-label={`${label} 근거 고르기`} onClick={(e) => e.stopPropagation()}
                    onKeyDown={(e) => { if (e.key === 'Escape') setPickerAxis(null) }}>
                    <header>
                      <strong>{label} 근거 고르기</strong>
                      <span>{picked.length} / 3 · 2~3개</span>
                    </header>
                    <div className={styles.reconChips}>
                      {found.map((id) => (
                        <span key={id} className={styles.pickerItem}>
                          <button type="button" aria-pressed={picked.includes(id)} className={picked.includes(id) ? styles.chipOn : ''} onClick={() => togglePick(pickerAxis, id)} disabled={busy || (!picked.includes(id) && picked.length >= 3)}>{id} {evidenceName(id, evidence, session)}</button>
                          <button type="button" className={styles.previewBtn} onClick={() => { void loadEvidence(id); setPreviewEvidence(id) }}>원문 보기</button>
                        </span>
                      ))}
                    </div>
                    <footer>
                      <button type="button" className="btn btn--primary" autoFocus onClick={() => setPickerAxis(null)}>완료</button>
                    </footer>
                  </div>
                </div>
              )
            })()}
            {reconResult && <p className={reconResult === 'accepted' ? styles.rowStart : styles.reconFeedback} role="status">{reconResult === 'accepted' ? '재구성이 확인되었습니다. 서버 기록을 새로고침해도 완료 상태가 유지됩니다.' : (error ?? '전체 근거의 연결성을 다시 확인해 주세요.')}</p>}
          </section>
        )}

        <section aria-label="지목할 인물">
          <h2>범인으로 지목할 인물</h2>
          <ul className={styles.people}>
            {NPC_PUBLIC.map((n) => {
              const open = unlocked.includes(n.id)
              return (
                <li key={n.id}>
                  <button
                    type="button"
                    disabled={!open || !can}
                    className={`${styles.person} ${suspect === n.id ? styles.on : ''}`}
                    onClick={() => setSuspect(n.id)}
                    aria-pressed={suspect === n.id}
                  >
                    {open ? <CharacterPortrait id={n.id} alt="" /> : <span className={styles.sil}><Lock size={20} /></span>}
                    <span>{open ? n.name : '???'}</span>
                  </button>
                </li>
              )
            })}
          </ul>
        </section>



        {session && !busy && !(isExpandedSession(session) && can) && <section>
          {quitting ? <><p>이번 수사를 여기서 끝내고 엔딩을 확인할까요?</p>
            <button className="btn" onClick={() => setQuitting(false)}>계속 조사</button>
            <button className="btn btn--danger" onClick={() => void quit('')}>수사 종료 확정</button></>
            : <button className="btn" onClick={() => setQuitting(true)}>수사 포기</button>}
        </section>}
        {error && <p className={styles.err} role="alert">{error}</p>}
      </main>
      <div className={`${styles.dock} panel`} role="region" aria-label="선택 요약">
        <p className={styles.dockText}>
          <span>지목 <b>{suspect ? npcName(suspect) : '— 인물을 고르세요'}</b></span>
        </p>
        <button type="button" className="btn btn--danger" disabled={!ready} onClick={() => setConfirm(true)}>
          지목하기
        </button>
      </div>

      <AnimatePresence>
        {(confirm || miss) && (
          <motion.div className={styles.backdrop} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <motion.div className={`${styles.modal} panel`} role="dialog" aria-modal="true" initial={{ y: 16, opacity: 0 }} animate={{ y: 0, opacity: 1 }}>
              {confirm ? (
                <>
                  <h3 className="serif">{suspect ? withParticle(npcName(suspect), '을(를)') : ''} 지목하시겠습니까?</h3>
                  <p>이 인물을 범인으로 지목하시겠습니까? 지목이 성립하면 기회가 한 번 차감됩니다.</p>
                  <div className={styles.row}>
                    <button type="button" className="btn" onClick={() => setConfirm(false)} disabled={busy}>다시 생각한다</button>
                    <button type="button" className="btn btn--danger" onClick={() => void submit()} disabled={busy}>
                      {busy ? '판정 중…' : '지목 확정'}
                    </button>
                  </div>
                </>
              ) : miss && (
                <>
                  {miss.result === 'NOT_ENOUGH_EVIDENCE' ? (
                    <>
                      <h3 className="serif">단서가 더 필요합니다</h3>
                      <p>아직 지목할 만큼 단서가 모이지 않았습니다. 기회는 줄어들지 않았습니다.</p>
                    </>
                  ) : (
                    <>
                      <h3 className="serif">이 지목은 성립하지 않았습니다</h3>
                      <p>남은 기회 {miss.attemptsLeft}번. 더 조사하고 다시 판단하세요. 다른 인물을 지목하려면 선택을 변경하세요.</p>
                    </>
                  )}
                  <div className={styles.row}>
                    {/* 확장판은 지목 조건을 채우면 서버가 포기를 받지 않아 버튼을 숨긴다 */}
                    {!(isExpandedSession(session) && can) && (
                      <button type="button" className="btn btn--primary" onClick={() => void quit(suspect ?? '', miss)} disabled={busy}>이대로 엔딩 보기</button>
                    )}
                    <button type="button" className="btn" onClick={() => setMiss(null)}>
                      돌아가기
                    </button>
                  </div>
                </>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
