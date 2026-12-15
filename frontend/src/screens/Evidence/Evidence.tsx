import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { FileText, Lock } from 'lucide-react'
import TopNav from '../../components/TopNav'
import Toasts from '../../components/Toasts'
import { evidencePhoto } from '../../data/evidenceImages'
import CharacterPortrait from '../../components/CharacterPortrait'
import { evidenceSlots } from '../../data/publicData'
import { npcName } from '../../data/characters'
import { SHOW_COLLECTION_PERCENT } from '../../config'
import { evidenceName, useGameStore } from '../../store/gameStore'
import { MAX_DRAFT, useChatStore } from '../../store/chatStore'
import styles from './Evidence.module.css'
import { EvidenceBody, EvidenceChips, EvidenceCompare, EvidencePhotoFigure, routeLabel, useFoundChapter } from './EvidenceParts'
import FundGapEntry from './FundGapPuzzle'
import { fundGapErrorText, getFundGapPuzzle, type FundGapPuzzle } from '../../api/puzzleApi'
import InferenceEntry from './InferenceEntry'
import InferenceHistory from './InferenceHistory'
import type { EmbedProps } from '../embed'
import type { EvidenceDetail } from '../../api/types'

/** 목록 칸 썸네일. 사진을 못 불러오면(서버에 사진 없음 등) 문서 아이콘으로 바꾼다 */
function EvidenceThumb({ src }: { src: string }) {
  const [failed, setFailed] = useState(false)
  if (failed) return <FileText size={28} />
  return <img className={styles.thumb} src={src} alt="" loading="lazy" draggable={false} onError={() => setFailed(true)} />
}

function EvidenceContext({
  detail,
  readOnly = false,
  onNpcSelect,
  onEvidenceSelect,
  onTimelineSelect,
}: {
  detail: EvidenceDetail | undefined
  readOnly?: boolean
  onNpcSelect?: (npcId: string) => void
  onEvidenceSelect?: (evidenceId: string) => void
  onTimelineSelect?: () => void
}) {
  const session = useGameStore((s) => s.session)
  const chapter = useFoundChapter(detail?.id ?? '')
  if (!detail) {
    return <aside className={styles.context} aria-label="증거 맥락"><p className={styles.contextEmpty}>증거를 선택하면 획득 정보와 공개된 연결을 확인할 수 있습니다.</p></aside>
  }

  const history = (session?.inferenceHistory ?? []).filter((item) => item.evidenceIds.includes(detail.id))
  const relatedEvidence = [...new Set(history.flatMap((item) => item.evidenceIds).filter((id) => id !== detail.id))]
  const holderUnlocked = session?.unlockedNpcs.includes(detail.holderId) ?? false
  const openNpc = () => {
    if (holderUnlocked) onNpcSelect?.(detail.holderId)
  }

  return (
    <aside className={styles.context} aria-label="증거 맥락">
      <section className={styles.contextSection}>
        <h2>자료의 의미</h2>
        <dl className={styles.contextList}>
          <div><dt>기록 내용</dt><dd>아래 공개 원문과 문서 탭에 표시된 기록만 사실 자료로 확인합니다.</dd></div>
          <div><dt>직접 확인 가능한 사실</dt><dd>{detail.body ? '서버가 공개한 원문에서 직접 확인할 수 있습니다.' : '공개된 직접 사실이 별도로 제공되지 않습니다.'}</dd></div>
          <div><dt>NPC의 주장</dt><dd>이 자료만으로 인물의 진술을 객관적 사실로 확정하지 않습니다.</dd></div>
          <div><dt>검증된 추론</dt><dd>{history.length ? `${history.length}건의 서버 검증 기록에 포함되어 있습니다.` : '이 자료가 포함된 검증 추론 기록이 없습니다.'}</dd></div>
          <div><dt>확정할 수 없는 사항</dt><dd>확보한 자료만으로 범인이나 사건의 전모를 단정하지 않습니다.</dd></div>
        </dl>
      </section>

      <section className={styles.contextSection}>
        <h2>획득 정보</h2>
        <dl className={styles.contextList}>
          <div><dt>실제 기록</dt><dd>{routeLabel(detail)}</dd></div>
          <div><dt>확보 챕터</dt><dd>{chapter ?? '서버에 확보 챕터 기록이 없습니다.'}</dd></div>
          <div><dt>확보 장소·시각</dt><dd>저장된 provenance가 없어 표시하지 않습니다.</dd></div>
          <div><dt>보유 인물</dt><dd><button type="button" className={styles.contextLink} disabled={!holderUnlocked} onClick={openNpc}>{npcName(detail.holderId)}{holderUnlocked ? ' 면담 열기' : ' · 아직 면담 불가'}</button></dd></div>
        </dl>
      </section>

      <section className={styles.contextSection}>
        <h2>공개된 관련 링크</h2>
        <div className={styles.contextLinks}>
          {relatedEvidence.length > 0 && <div><strong>관련 확보 증거</strong>{relatedEvidence.map((id) => <button key={id} type="button" className={styles.contextLink} onClick={() => onEvidenceSelect?.(id)}>{id} · 다른 검증 기록 자료</button>)}</div>}
          {detail.confirmedRelations.length > 0 && <div><strong>관련 인물 관계</strong>{detail.confirmedRelations.map((relation) => <button key={`${relation.id}:${relation.label}`} type="button" className={styles.contextLink} disabled={!session?.unlockedNpcs.includes(relation.id)} onClick={() => onNpcSelect?.(relation.id)}>{npcName(relation.id)} · {relation.label}</button>)}</div>}
          <button type="button" className={styles.contextLink} onClick={() => onTimelineSelect?.()}>관련 타임라인 열기</button>
          {!relatedEvidence.length && !detail.confirmedRelations.length && <p className={styles.contextMuted}>현재 공개된 관련 자료 연결이 없습니다.</p>}
        </div>
      </section>

      {!readOnly && <section className={styles.contextSection}>
        <h2>추가 조사 방향</h2>
        <p className={styles.contextMuted}>{holderUnlocked ? '관련 인물에게 자료를 제시하거나 원문에 적힌 사실을 후속 질문으로 확인하세요.' : '관련 인물이 아직 해금되지 않아 면담을 권장할 수 없습니다.'}</p>
      </section>}
    </aside>
  )
}
type RouteFilter = 'all' | 'initial' | 'question' | 'present' | 'consent'
const ROUTE_FILTERS: { key: RouteFilter; label: string }[] = [
  { key: 'all', label: '전체' },
  { key: 'initial', label: '현장' },
  { key: 'question', label: '질문' },
  { key: 'present', label: '제시' },
  { key: 'consent', label: '동의' },
]
const LOCKED_EVIDENCE_LABEL = '잠김 · 목표 또는 면담의 후속 행동 필요'

// onClose: 통합 화면 팝업을 닫는 함수(「이 증거로 질문」 뒤에 부른다)
export interface FundGapGoalRequest {
  sessionId: string
  revision: number
}

export default function Evidence({ embedded = false, readOnly = false, onNpcSelect, onEvidenceSelect, onTimelineSelect, initialEvidenceId, onClose, archiveOnly = false, fundGapRequest, onFundGapHandled }: EmbedProps & {
  onClose?: () => void
  archiveOnly?: boolean
  fundGapRequest?: FundGapGoalRequest | null
  onFundGapHandled?: (request: FundGapGoalRequest) => void
} = {}) {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const session = useGameStore((s) => s.session)
  const ensure = useGameStore((s) => s.ensureSession)
  const cache = useGameStore((s) => s.evidence)
  const failed = useGameStore((s) => s.evidenceFailed)
  const loadEvidence = useGameStore((s) => s.loadEvidence)
  const [selected, setSelected] = useState<string | null>(null)
  // 「이 증거로 질문」: 면담 입력창 위 칩(최대 2개)에 붙인다
  const draft = useChatStore((s) => s.draft)
  const addDraft = useChatStore((s) => s.addDraft)
  const clearDraft = useChatStore((s) => s.clearDraft)
  const askWho = session?.activeCharacterId ? npcName(session.activeCharacterId) : null
  const goAsk = () => { if (embedded) onClose?.(); else navigate('/chat') }
  const askWithPicks = () => { clearDraft(); picks.forEach((id) => addDraft(id)); goAsk() }
  const [docIdx, setDocIdx] = useState(0)
  // 증거 비교: 최대 3개. NPC 제시와 퍼즐은 기존 2개 제한을 유지한다.
  const [compareMode, setCompareMode] = useState(false)
  const [picks, setPicks] = useState<string[]>([])
  const [fundGapSeed, setFundGapSeed] = useState<{ sessionId: string; puzzle: FundGapPuzzle } | null>(null)
  const [fundGapNotice, setFundGapNotice] = useState('')

  // Never carry an automatic launch across a session or chapter transition.
  useEffect(() => {
    setFundGapSeed(null)
    setFundGapNotice('')
  }, [session?.sessionId, session?.currentChapter, session?.phase])

  useEffect(() => {
    if (!fundGapRequest) return
    const launch = fundGapRequest
    let active = true
    setFundGapSeed(null)
    setFundGapNotice('분석 자료를 확인하고 있습니다.')

    const openApprovedPuzzle = async () => {
      try {
        const current = useGameStore.getState().session
        if (readOnly || archiveOnly || !current || current.sessionId !== launch.sessionId ||
            current.revision !== launch.revision || current.currentChapter !== 'CH02' ||
            current.phase !== 'INVESTIGATION') {
          throw new Error('수사 상태가 변경되었습니다. 목표를 다시 확인해 주세요.')
        }
        const puzzle = await getFundGapPuzzle(launch.sessionId)
        if (!active) return
        const latest = useGameStore.getState().session
        if (!latest || latest.sessionId !== launch.sessionId || latest.revision !== puzzle.revision ||
            latest.currentChapter !== 'CH02' || latest.phase !== 'INVESTIGATION') {
          throw new Error('수사 상태가 변경되었습니다. 목표를 다시 확인해 주세요.')
        }
        // Select only the two acquired evidence IDs returned by the authorized API.
        const ids = puzzle.requiredEvidenceIds
        if (!Array.isArray(ids) || ids.length !== 2 || new Set(ids).size !== 2 ||
            !ids.every(id => typeof id === 'string' && latest.foundEvidence.includes(id))) {
          throw new Error('분석에 필요한 자료를 확인하지 못했습니다. 수사 목표를 다시 확인해 주세요.')
        }
        setCompareMode(true)
        setPicks([...ids])
        setFundGapSeed({ sessionId: launch.sessionId, puzzle })
        setFundGapNotice('')
      } catch (error) {
        if (active) setFundGapNotice(fundGapErrorText(error))
      } finally {
        if (active) onFundGapHandled?.(launch)
      }
    }
    void openApprovedPuzzle()
    return () => { active = false }
  }, [fundGapRequest, readOnly, archiveOnly, onFundGapHandled])

  const clearFundGapLaunch = () => {
    setFundGapSeed(null)
    setFundGapNotice('')
    if (fundGapRequest) onFundGapHandled?.(fundGapRequest)
  }
  // 좁은 패널에서는 상세·비교 영역이 목록 아래에 있어서, 고르면 그쪽으로 스크롤한다(이미 보이면 그대로)
  const viewerRef = useRef<HTMLElement>(null)
  useEffect(() => {
    if (compareMode ? picks.length < 2 : !selected) return
    viewerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [selected, picks.length, compareMode])
  // 목록 거르기: 이름·번호 검색과 획득 경로. 거르는 중에는 확보한 증거만 보인다
  const [query, setQuery] = useState('')
  const [route, setRoute] = useState<RouteFilter>('all')
  // 안 열어 본 증거에 「새로」 표시. 열어 본 증거는 브라우저에 세션별로 기억한다
  const seenKey = `serin-evidence-seen:${session?.sessionId ?? ''}`
  const [seen, setSeen] = useState<string[]>([])
  useEffect(() => {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(seenKey) ?? '[]')
      setSeen(Array.isArray(saved) ? saved.filter((id): id is string => typeof id === 'string') : [])
    } catch { setSeen([]) }
  }, [seenKey])
  const markSeen = (id: string) => setSeen((cur) => {
    if (cur.includes(id)) return cur
    const next = [...cur, id]
    try { localStorage.setItem(seenKey, JSON.stringify(next)) } catch { /* 저장소 사용 불가 */ }
    return next
  })

  useEffect(() => { void ensure() }, [ensure])

  const found = session?.foundEvidence ?? []
  const slots = evidenceSlots(session?.evidenceTotal)
  const foundKey = found.join(',')
  const requestedEvidenceId = initialEvidenceId ?? searchParams.get('evidenceId')
  useEffect(() => {
    if (!requestedEvidenceId || !found.includes(requestedEvidenceId)) return
    markSeen(requestedEvidenceId)
    setSelected(requestedEvidenceId)
    setDocIdx(0)
  }, [requestedEvidenceId, foundKey])

  useEffect(() => {
    found.forEach((id) => void loadEvidence(id))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [foundKey, session?.sessionId])

  const detail = selected ? cache[selected] : undefined
  const canCompare = found.length >= 2

  const toggleCompare = () => {
    clearFundGapLaunch()
    setCompareMode((on) => !on)
    // 비교를 시작할 때 이미 보고 있던 증거를 첫 번째로 넣어 준다
    setPicks(!compareMode && selected ? [selected] : [])
  }

  const pickItem = (id: string) => {
    clearFundGapLaunch()
    markSeen(id)
    if (!compareMode) { setSelected(id); setDocIdx(0); return }
    setPicks((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : cur.length < 3 ? [...cur, id] : cur))
  }
  const q = query.trim().toLowerCase()
  const filtering = q !== '' || route !== 'all'
  const visible = slots
    .map((id, i) => ({ id, i }))
    .filter(({ id }) => {
      if (archiveOnly && !found.includes(id)) return false
      if (!filtering) return true
      if (!found.includes(id)) return false
      if (route !== 'all' && cache[id]?.acquiredBy !== route) return false
      return !q || id.toLowerCase().includes(q) || evidenceName(id, cache, session).toLowerCase().includes(q)
    })
  const coll = session?.collection
  const pct = coll && coll.total > 0 ? Math.round((coll.score / coll.total) * 100) : 0

  return (
    <div className={`${styles.page} ${embedded ? styles.embedded : ''} ${archiveOnly ? styles.archiveOnly : ''}`}>
      {!embedded && <><TopNav /><Toasts /></>}
      <main className={`${styles.main} ${compareMode && picks.length === 2 ? styles.comparing : ""}`}>
        <section className={styles.desk} aria-label="증거 목록">
          <header className={`${styles.head} page-head`}>
            <div>
              <h1 className="serif">증거 보관함</h1>
              <p>수사 중 확보한 자료가 책상 위에 놓입니다.</p>
            </div>
            {SHOW_COLLECTION_PERCENT && coll && coll.total > 0 ? (
              <div className={styles.meter} aria-label={`수집률 ${pct}퍼센트`}>
                <span className={styles.pct}>{pct}<small>%</small></span>
                <span className={styles.bar}><i style={{ width: `${pct}%` }} /></span>
                <span className={styles.lbl}>수집률 · 점수 {coll.score} / {coll.total}</span>
                <span className={styles.lbl}>확보한 증거 {found.length} / {slots.length}</span>
              </div>
            ) : (
              <div className={styles.meter} aria-label={`확보 ${found.length}개`}>
                <span className={styles.pct}>{found.length}<small> / {slots.length}</small></span>
                <span className={styles.bar}><i style={{ width: `${(found.length / slots.length) * 100}%` }} /></span>
                <span className={styles.lbl}>확보한 증거</span>
              </div>
            )}
            {!archiveOnly && <div className={styles.compareBar}>
              <button
                type="button"
                className={`btn ${compareMode ? 'btn--primary' : ''}`}
                onClick={toggleCompare}
                disabled={!canCompare && !compareMode}
                aria-pressed={compareMode}
                title={canCompare ? undefined : '증거를 2개 이상 확보하면 비교할 수 있습니다.'}
              >
                {compareMode ? '비교 끝내기' : '증거 비교'}
              </button>
              {compareMode && (
                <span className={styles.compareHint} aria-live="polite">비교할 증거를 3개까지 고르세요 · {picks.length} / 3</span>
              )}
            </div>}
            {!archiveOnly && <nav className={styles.recordNav} aria-label="수사 기록 메뉴">
              <Link to="/evidence" aria-current="page">증거함</Link>
              <Link to="/relations">인물 관계도</Link>
              <Link to="/chat">저장 진술</Link>
              <Link to="/play?tool=timeline">타임라인</Link>
              <Link to="/notes">메모</Link>
            </nav>}
          </header>

          <div className={styles.filterBar} role="search">
            <input
              type="search"
              className={styles.filterInput}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="증거 이름·번호 검색"
              aria-label="증거 검색"
            />
            <span className={styles.filterGroup} role="group" aria-label="획득 경로">
              {ROUTE_FILTERS.map((f) => (
                <button key={f.key} type="button" className={styles.filterBtn} aria-pressed={route === f.key} onClick={() => setRoute(f.key)}>{f.label}</button>
              ))}
            </span>
          </div>

          <ul className={styles.grid}>
            {visible.map(({ id, i }) => {
              const has = found.includes(id)
              const d = cache[id]
              const photo = has && d
                ? evidencePhoto(session?.sessionId, id, d.hasPrivatePhoto)
                : undefined
              return (
                <li key={id} style={{ ['--tilt' as string]: `${((i * 37) % 7) - 3}deg` }}>
                  <button
                    type="button"
                    disabled={!has}
                    className={`${styles.item} ${has ? styles.have : styles.lost} ${(compareMode ? picks.includes(id) : selected === id) ? styles.sel : ''}`}
                    onClick={() => pickItem(id)}
                    aria-pressed={compareMode ? picks.includes(id) : undefined}
                    aria-label={has ? `${evidenceName(id, cache, session)}${seen.includes(id) ? '' : ' · 새로'}` : LOCKED_EVIDENCE_LABEL}
                  >
                    <span className={styles.no}>{id}</span>
                    {compareMode && picks.includes(id) && <i className={styles.pickNo}>{picks.indexOf(id) + 1}</i>}
                    {!archiveOnly && has && !seen.includes(id) && <i className={styles.newTag} aria-hidden="true">새로</i>}
                    {photo ? (
                      <EvidenceThumb key={photo.thumb} src={photo.thumb} />
                    ) : has ? <FileText size={28} /> : <Lock size={24} />}
                    <span className={styles.name}>{has ? (d?.title ?? session?.evidenceNames?.[id] ?? (failed[id] ? id : '불러오는 중…')) : LOCKED_EVIDENCE_LABEL}</span>
                  </button>
                </li>
              )
            })}
          </ul>
          {(filtering || archiveOnly) && visible.length === 0 && <p className={styles.empty}>조건에 맞는 증거가 없습니다.</p>}
        </section>

        {(!archiveOnly || selected) && <aside ref={viewerRef} className={styles.viewer} aria-label={compareMode ? '증거 비교' : '증거 상세'}>
          {fundGapNotice && <p className={styles.empty} role="status">{fundGapNotice}</p>}
          {compareMode ? (
            picks.length === 0 ? (
              <p className={styles.empty}>왼쪽에서 비교할 증거를 3개까지 고르세요.</p>
            ) : (
              <div className={styles.compareWrap}>
                {/* 동작 버튼을 비교 내용 위에 둔다(스크롤 없이 바로 보이게) */}
                <div className={styles.compareActions}>
                  {/* 퍼즐을 열지는 서버가 정한다(CH02 수사 중일 때만 조회) */}
                  {!readOnly && <FundGapEntry picks={picks} enabled={picks.length === 2 && session?.currentChapter === 'CH02' && session.phase === 'INVESTIGATION'}
                    launchPuzzle={fundGapSeed && fundGapSeed.sessionId === session?.sessionId &&
                      fundGapSeed.puzzle.requiredEvidenceIds?.length === picks.length &&
                      fundGapSeed.puzzle.requiredEvidenceIds.every(id => picks.includes(id))
                      ? fundGapSeed.puzzle : undefined} />}
                  {/* 수사 중에 증거 2~3개를 고르면 보인다. 맞는 조합인지는 서버가 정한다 */}
                  {!readOnly && <InferenceEntry picks={picks} />}
                  {!readOnly && picks.length === 2 && (
                    <button type="button" className={`btn btn--sm ${styles.askBtn}`} onClick={askWithPicks}>
                      {askWho ? `${askWho}에게 두 증거로 질문` : '두 증거로 질문'}
                    </button>
                  )}
                </div>
                <EvidenceCompare ids={picks} />
                <InferenceHistory />
              </div>
            )
          ) : !detail ? (
            <div className={styles.cover}>
              <span className={styles.coverTab}>CASE 001</span>
              <h2 className="serif">사건 기록철</h2>
              <p className={styles.coverSub}>세린국제학교 구 본관 · 신기범 사건</p>
              <span className={styles.coverSeal}>조사 중</span>
              <p className={styles.coverHint}>
                {found.length === 0
                  ? '아직 확보한 증거가 없습니다. 인물들에게 질문하며 단서를 찾아보세요.'
                  : selected
                    ? failed[selected] ? `「${evidenceName(selected, cache, session)}」의 상세 기록은 아직 불러올 수 없습니다.` : '불러오는 중…'
                    : '왼쪽에서 증거를 선택하면 문서를 펼쳐 볼 수 있습니다.'}
              </p>
            </div>
          ) : (
            <article className={styles.paper}>
              {(() => {
                const docs = detail.documents ?? []
                const multi = docs.length > 1
                const cur = multi ? docs[Math.min(docIdx, docs.length - 1)] : null
                return (
                  <>
                    {multi && (
                      <div className={styles.docTabs} role="tablist" aria-label="문서 선택">
                        {docs.map((d, i) => (
                          <button
                            key={d.id}
                            type="button"
                            role="tab"
                            aria-selected={i === docIdx}
                            className={`${styles.docTab} ${i === docIdx ? styles.docTabOn : ''}`}
                            onClick={() => setDocIdx(i)}
                          >
                            {d.label}
                          </button>
                        ))}
                      </div>
                    )}
                    <h2 className="serif">{cur ? cur.title : detail.title}</h2>
                    <EvidenceChips detail={detail} />
                    <EvidencePhotoFigure key={detail.id} sessionId={session?.sessionId} id={detail.id} />
                    <EvidenceBody
                      body={(cur ? cur.body : detail.body) ?? "증거 원문은 아직 서버에서 제공되지 않았습니다."}
                    />
                    {!readOnly && <button
                      type="button"
                      className={`btn btn--sm ${styles.askBtn}`}
                      disabled={draft.includes(detail.id) || draft.length >= MAX_DRAFT}
                      onClick={() => { if (addDraft(detail.id)) goAsk() }}
                    >
                      {draft.includes(detail.id) ? '질문 칸에 붙음 ✓' : draft.length >= MAX_DRAFT ? `최대 ${MAX_DRAFT}개까지 붙일 수 있음` : askWho ? `${askWho}에게 이 증거로 질문` : '이 증거로 질문'}
                    </button>}
                  </>
                )
              })()}
              <dl>
                <div>
                  <dt>보유 인물</dt>
                  <dd>
                    <button
                      type="button"
                      className={styles.who}
                      disabled={!session?.unlockedNpcs.includes(detail.holderId)}
                      title={session?.unlockedNpcs.includes(detail.holderId) ? undefined : '아직 면담할 수 없는 인물입니다'}
                      onClick={() => (onNpcSelect ? onNpcSelect(detail.holderId) : navigate(`/chat/${detail.holderId}`))}
                    >
                      <CharacterPortrait id={detail.holderId} alt="" className={styles.mini} />
                      {npcName(detail.holderId)}
                      {!session?.unlockedNpcs.includes(detail.holderId) && <small> (아직 면담 불가)</small>}
                    </button>
                  </dd>
                </div>
                <div><dt>획득 경로</dt><dd>{routeLabel(detail)}</dd></div>
                <div>
                  <dt>확인된 관계</dt>
                  <dd>
                    {detail.confirmedRelations.length === 0 ? '아직 확인된 관계가 없습니다.' : (
                      <ul className={styles.rel}>
                        {detail.confirmedRelations.map((r) => (
                          <li key={r.id + r.label}>{npcName(r.id)} · {r.label}</li>
                        ))}
                      </ul>
                    )}
                  </dd>
                </div>
              </dl>
            </article>
          )}
        </aside>}
        {!archiveOnly && <EvidenceContext
          detail={detail}
          readOnly={readOnly}
          onNpcSelect={onNpcSelect}
          onEvidenceSelect={onEvidenceSelect ?? ((id) => navigate(`/evidence?evidenceId=${encodeURIComponent(id)}`))}
          onTimelineSelect={onTimelineSelect ?? (() => navigate('/play'))}
        />}
      </main>
    </div>
  )
}
