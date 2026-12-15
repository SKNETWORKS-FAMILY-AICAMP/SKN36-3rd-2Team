import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Lock, MessageCircle, Minus, Plus, RotateCcw, Search } from 'lucide-react'

import { api } from '../../api/client'
import type { RelationGraph } from '../../api/types'
import TopNav from '../../components/TopNav'
import Toasts from '../../components/Toasts'
import CharacterPortrait from '../../components/CharacterPortrait'
import { BOARD_POS, NPC_PUBLIC, npcName, type CharacterId } from '../../data/characters'
import { evidenceName, useGameStore } from '../../store/gameStore'
import styles from './Relations.module.css'
import type { EmbedProps } from '../embed'
import PersonalRelationEditor from './PersonalRelationEditor'
import { clampPosition, EMPTY_PERSONAL_BOARD, newPersonalRelation, personalRelationId, useRelationStore, type BoardPosition, type PersonalRelation } from '../../store/relationStore'

const VICTIM_ID = 'V01' as const
const VICTIM = { id: VICTIM_ID, name: '신기범', title: '사건 피해자' }
const EMPTY_GRAPH: RelationGraph = { nodes: [], edges: [] }
type SelectedId = CharacterId | typeof VICTIM_ID
type RelationEdge = RelationGraph['edges'][number]
type PublicStatus = NonNullable<RelationEdge['confirmationStatus']>

const STATUS_LABEL: Record<PublicStatus, string> = {
  VERIFIED_FACT: '확인된 사실', CHARACTER_CLAIM: 'NPC 진술', PLANNED_EVENT: '예정된 일정',
  CO_MENTION: '자료 공동 언급', VERIFIED_CONFLICT: '검증된 진술 불일치',
}
const TYPE_LABEL: Record<string, string> = {
  classmate: '동창', teacher_student: '교사·학생', work: '업무 관계', foundation: '재단 관계',
  family: '가족', meeting: '확인된 만남', planned_meeting: '예정된 만남', accompaniment: '진술상 동행',
  evidence: '증거 관련', co_mention: '자료 공동 언급', conflict: '진술 불일치', documented_relation: '공개 관계',
}
const hasBoardPosition = (id: string) => Object.prototype.hasOwnProperty.call(BOARD_POS, id)
const statusLabel = (status?: PublicStatus) => status ? STATUS_LABEL[status] : '확인 상태 미상'
const typeLabel = (type?: string) => (type && TYPE_LABEL[type]) || type || '공개 관계'

type RelationsProps = EmbedProps & { archiveView?: boolean }

export default function Relations(props: RelationsProps = {}) {
  const sid = useGameStore((state) => state.session?.sessionId)
  return <RelationsBoard key={sid ?? 'pending'} {...props} />
}

function RelationsBoard({ embedded = false, readOnly = false, onNpcSelect, onEvidenceSelect,
  archiveView = false }: RelationsProps) {
  const navigate = useNavigate()
  const session = useGameStore((s) => s.session)
  const evidence = useGameStore((s) => s.evidence)
  const ensure = useGameStore((s) => s.ensureSession)
  const [graph, setGraph] = useState<RelationGraph | null>(null)
  const [showAll, setShowAll] = useState(false)
  const [sel, setSel] = useState<SelectedId | null>(null)
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null)
  const [hoverEdge, setHoverEdge] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [personFilter, setPersonFilter] = useState('all')
  const [typeFilter, setTypeFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  const [yearFilter, setYearFilter] = useState('all')
  const [evidenceOnly, setEvidenceOnly] = useState(false)
  const [claimOnly, setClaimOnly] = useState(false)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const drag = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null)

  const sid = session?.sessionId
  const personalEnabled = !archiveView && !readOnly && session?.phase === 'INVESTIGATION' && Boolean(sid)
  const storedBoard = useRelationStore((state) => sid ? state.boards[sid] : undefined)
  const storageWarning = useRelationStore((state) => sid ? state.warnings[sid] : false)
  const personalBoard = personalEnabled ? storedBoard ?? EMPTY_PERSONAL_BOARD : EMPTY_PERSONAL_BOARD
  const personalReady = personalEnabled && Boolean(storedBoard)
  const [boardMode, setBoardMode] = useState<'view' | 'connect' | 'move'>('view')
  const [connectStart, setConnectStart] = useState<string | null>(null)
  const [personalDraft, setPersonalDraft] = useState<PersonalRelation | null>(null)
  const [showPersonal, setShowPersonal] = useState(true)
  const canvasRef = useRef<HTMLDivElement>(null)
  const pinDrag = useRef<{ id: string; pointerId: number; startX: number; startY: number; width: number; height: number; origin: BoardPosition; last: BoardPosition } | null>(null)
  const [moving, setMoving] = useState<{ id: string; pos: BoardPosition } | null>(null)

  useEffect(() => {
    if (personalEnabled && sid) useRelationStore.getState().hydrate(sid)
    else { setBoardMode('view'); setConnectStart(null); setPersonalDraft(null); pinDrag.current = null; setMoving(null) }
  }, [personalEnabled, sid])

  const revision = session?.revision ?? 0
  const stamp = [revision, session?.unlockedNpcs.join(',') ?? '', session?.foundEvidence.join(',') ?? '', session?.phase ?? '', session?.currentChapter ?? ''].join('|')
  const openEvidence = (evidenceId: string) => onEvidenceSelect ? onEvidenceSelect(evidenceId) : navigate(`/evidence?evidenceId=${encodeURIComponent(evidenceId)}`)
  const openNpc = (npcId: string) => onNpcSelect ? onNpcSelect(npcId) : navigate(`/chat/${encodeURIComponent(npcId)}`)

  useEffect(() => { void ensure().catch((err: unknown) => setError(err instanceof Error ? err.message : '게임 세션을 불러오지 못했습니다.')) }, [ensure])

  // Session and revision identify a request. An inactive response can never
  // replace the graph of a newer session or revision.
  useEffect(() => {
    if (!sid) { setGraph(null); return }
    let active = true
    setLoading(true); setError(null)
    void api.getRelations(sid).then((data) => { if (active) setGraph(data) }).catch((err: unknown) => {
      if (!active) return
      setGraph(EMPTY_GRAPH); setError(err instanceof Error ? err.message : '인물 관계도를 불러오지 못했습니다.')
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [sid, stamp])

  const isOpen = (id: string) => graph?.nodes.some((node) => node.id === id && node.unlocked) ?? false
  const picked = useMemo(() => !sel ? undefined : sel === VICTIM_ID ? VICTIM : NPC_PUBLIC.find((npc) => npc.id === sel), [sel])
  const publicEdges = useMemo(() => {
    if (!graph) return []
    const visible = new Set(graph.nodes.filter((node) => node.unlocked).map((node) => node.id))
    return graph.edges.filter((edge) => visible.has(edge.source) && visible.has(edge.target) && hasBoardPosition(edge.source) && hasBoardPosition(edge.target))
  }, [graph])
  const publicPeople = useMemo(() => {
    const ids = graph?.nodes.filter((node) => node.unlocked).map((node) => node.id) ?? []
    return [...new Set([...ids, VICTIM_ID])].filter(hasBoardPosition).sort()
  }, [graph])
  const relationTypes = useMemo(() => [...new Set(publicEdges.map((edge) => edge.relationType).filter(Boolean))].sort(), [publicEdges])
  const relationStatuses = useMemo(() => [...new Set(publicEdges.map((edge) => edge.confirmationStatus).filter(Boolean))].sort(), [publicEdges])
  const relationYears = useMemo(() => [...new Set(publicEdges.map((edge) => edge.temporalContext).filter((year): year is string => year === '2016' || year === '2026'))].sort(), [publicEdges])
  const edges = useMemo(() => publicEdges.filter((edge) => {
    const person = personFilter === 'all' || edge.source === personFilter || edge.target === personFilter
    const type = typeFilter === 'all' || edge.relationType === typeFilter
    const status = statusFilter === 'all' || edge.confirmationStatus === statusFilter
    const year = yearFilter === 'all' || edge.temporalContext === yearFilter
    const evidenceMatch = !evidenceOnly || (edge.evidenceIds?.length ?? 0) > 0
    const claimMatch = !claimOnly || edge.confirmationStatus === 'CHARACTER_CLAIM'
    return person && type && status && year && evidenceMatch && claimMatch
  }), [claimOnly, evidenceOnly, personFilter, publicEdges, statusFilter, typeFilter, yearFilter])
  const selectedEdge = useMemo(() => edges.find((edge) => edge.id === selectedEdgeId), [edges, selectedEdgeId])

  useEffect(() => {
    if (selectedEdgeId && !publicEdges.some((edge) => edge.id === selectedEdgeId)) setSelectedEdgeId(null)
    if (sel && !isOpen(sel)) setSel(null)
  }, [publicEdges, selectedEdgeId, sel])

  const center = (id: string) => {
    const original = BOARD_POS[id as keyof typeof BOARD_POS] ?? { x: 50, y: 50, tilt: 0 }
    const position = personalEnabled ? (moving?.id === id ? moving.pos : personalBoard.positions[id]) : undefined
    return position ? { ...original, ...position } : original
  }
  // A personal edge may reference only currently visible people and collected evidence.
  const canUsePerson = (id: string) => isOpen(id) && hasBoardPosition(id) &&
    (id === VICTIM_ID || Boolean(session?.unlockedNpcs.includes(id)))
  const personalEdges = personalBoard.relations.filter((item) => canUsePerson(item.source) && canUsePerson(item.target))
  const availableEvidence = (session?.foundEvidence ?? []).map((id) => ({ id, label: evidenceName(id, evidence, session) }))
  const selectPerson = (id: SelectedId) => {
    if (personalReady && boardMode === 'move') return
    if (personalReady && boardMode === 'connect') {
      if (!canUsePerson(id)) return
      if (!connectStart || !canUsePerson(connectStart)) { setConnectStart(id); return }
      if (connectStart === id) { setConnectStart(null); return }
      const existing = personalEdges.find((item) => item.id === personalRelationId(connectStart, id))
      setPersonalDraft(existing ?? newPersonalRelation(connectStart, id))
      setConnectStart(null); setBoardMode('view'); setShowPersonal(true)
      return
    }
    setShowAll(false); setSel(id); setSelectedEdgeId(null)
  }
  const changeMode = (mode: 'connect' | 'move') => {
    setBoardMode((old) => old === mode ? 'view' : mode)
    setConnectStart(null)
    pinDrag.current = null; setMoving(null)
  }
  const openPersonal = (item: PersonalRelation) => {
    setPersonalDraft(item); setConnectStart(null); setBoardMode('view'); setShowPersonal(true)
  }
  const savePersonal = (item: PersonalRelation) => {
    if (!personalReady || !sid || !canUsePerson(item.source) || !canUsePerson(item.target)) return false
    const ids = new Set(session?.foundEvidence ?? [])
    const ok = useRelationStore.getState().save(sid, { ...item, evidenceIds: item.evidenceIds.filter((id) => ids.has(id)) })
    if (ok) setPersonalDraft(null)
    return ok
  }
  const personalGeometry = (item: PersonalRelation) => {
    const a = center(item.source), b = center(item.target)
    const dx = b.x - a.x, dy = b.y - a.y
    const length = Math.max(1, Math.hypot(dx, dy))
    // Curve the personal thread so it remains distinguishable from a server edge.
    const direction = item.source < item.target ? 1 : -1
    const cx = (a.x + b.x) / 2 - dy / length * 8 * direction
    const cy = (a.y + b.y) / 2 + 4 + dx / length * 8 * direction
    return { path: `M ${a.x} ${a.y + 4} Q ${cx} ${cy} ${b.x} ${b.y + 4}`, x: (a.x + 2 * cx + b.x) / 4, y: (a.y + b.y + 8 + 2 * cy) / 4 }
  }
  const pinHandlers = (id: SelectedId) => ({
    onDragStart: (event: React.DragEvent<HTMLButtonElement>) => { if (boardMode === 'move') event.preventDefault() },
    onPointerDown: (event: React.PointerEvent<HTMLButtonElement>) => {
      if (!personalReady || boardMode !== 'move' || !canUsePerson(id) || event.button !== 0 || pinDrag.current) return
      const rect = canvasRef.current?.getBoundingClientRect()
      if (!rect || rect.width <= 0 || rect.height <= 0) return
      event.stopPropagation()
      const { x, y } = center(id)
      pinDrag.current = { id, pointerId: event.pointerId, startX: event.clientX, startY: event.clientY, width: rect.width, height: rect.height, origin: { x, y }, last: { x, y } }
      event.currentTarget.setPointerCapture(event.pointerId)
    },
    onPointerMove: (event: React.PointerEvent<HTMLButtonElement>) => {
      const active = pinDrag.current
      if (!active || active.id !== id || active.pointerId !== event.pointerId) return
      event.stopPropagation()
      const pos = clampPosition({ x: active.origin.x + (event.clientX - active.startX) / active.width * 100, y: active.origin.y + (event.clientY - active.startY) / active.height * 100 })
      active.last = pos; setMoving({ id, pos })
    },
    onPointerUp: (event: React.PointerEvent<HTMLButtonElement>) => {
      const active = pinDrag.current
      if (!active || active.id !== id || active.pointerId !== event.pointerId) return
      event.stopPropagation()
      pinDrag.current = null; setMoving(null)
      if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId)
      if (sid && personalReady && canUsePerson(id) && (active.last.x !== active.origin.x || active.last.y !== active.origin.y)) useRelationStore.getState().move(sid, id, active.last)
    },
    onPointerCancel: (event: React.PointerEvent<HTMLButtonElement>) => {
      if (pinDrag.current?.pointerId === event.pointerId) { event.stopPropagation(); pinDrag.current = null; setMoving(null) }
    },
    onLostPointerCapture: (event: React.PointerEvent<HTMLButtonElement>) => {
      if (pinDrag.current?.pointerId === event.pointerId) { pinDrag.current = null; setMoving(null) }
    },
    onKeyDown: (event: React.KeyboardEvent<HTMLButtonElement>) => {
      if (!personalReady || boardMode !== 'move' || !sid || !canUsePerson(id)) return
      const delta = ({ ArrowLeft: [-2, 0], ArrowRight: [2, 0], ArrowUp: [0, -2], ArrowDown: [0, 2] } as Record<string, number[]>)[event.key]
      if (!delta) return
      event.preventDefault(); event.stopPropagation()
      const pos = center(id)
      useRelationStore.getState().move(sid, id, { x: pos.x + delta[0], y: pos.y + delta[1] })
    },
  })
  const focusPerson = (id: string) => { const pos = center(id); setPan({ x: 50 - pos.x, y: 50 - pos.y }); setSel(id as SelectedId) }
  const resetView = () => { setZoom(1); setPan({ x: 0, y: 0 }) }
  const changeZoom = (delta: number) => setZoom((value) => Math.min(1.8, Math.max(0.75, Number((value + delta).toFixed(2)))))
  const onBoardPointerDown = (event: React.PointerEvent<HTMLDivElement>) => {
    if ((event.target as HTMLElement).closest('button')) return
    drag.current = { x: event.clientX, y: event.clientY, panX: pan.x, panY: pan.y }
    event.currentTarget.setPointerCapture(event.pointerId)
  }
  const onBoardPointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
    if (!drag.current) return
    const rect = event.currentTarget.getBoundingClientRect()
    setPan({ x: drag.current.panX + ((event.clientX - drag.current.x) / Math.max(1, rect.width)) * 100, y: drag.current.panY + ((event.clientY - drag.current.y) / Math.max(1, rect.height)) * 100 })
  }
  const stopDragging = (event: React.PointerEvent<HTMLDivElement>) => { drag.current = null; if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId) }

  return <div className={`${styles.page} ${embedded ? styles.embedded : ''} ${archiveView ? styles.archiveView : ''}`}>
    {!embedded && <><TopNav /><Toasts /></>}
    <main className={styles.main}>
      <section className={styles.boardWrap} aria-label="인물 관계도">
        <header className={`${styles.head} page-head`}>
          <div className={styles.headingRow}><div><h1 className="serif">인물 관계도</h1><p>플레이어가 실제로 확인한 공개 관계만 표시합니다. 주장·예정·공동 언급은 확인된 사실과 구분됩니다.</p></div><span className={styles.revision} aria-label={`현재 수사 기록 버전 ${revision}`}>기록 v{revision}</span></div>
          {loading && <p role="status">관계도를 불러오는 중입니다...</p>}
          {!loading && !error && graph && publicEdges.length === 0 && <p role="status">아직 연결할 공개 근거가 없습니다. 관련 증거를 확보하거나 면담을 진행해 주세요.</p>}
          {error && <p role="alert" className={styles.error}>{error}</p>}
        </header>
        <div className={styles.toolbar} aria-label="관계도 필터 및 보기 설정">
          <label>인물<select value={personFilter} onChange={(event) => setPersonFilter(event.target.value)}><option value="all">전체 공개 인물</option>{publicPeople.map((id) => <option key={id} value={id}>{npcName(id)}</option>)}</select></label>
          <label>관계 유형<select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}><option value="all">전체 유형</option>{relationTypes.map((type) => <option key={type} value={type}>{typeLabel(type)}</option>)}</select></label>
          <label>확인 상태<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">전체 상태</option>{relationStatuses.map((status) => <option key={status} value={status}>{statusLabel(status as PublicStatus)}</option>)}</select></label>
          <label>시점<select value={yearFilter} onChange={(event) => setYearFilter(event.target.value)}><option value="all">전체 시점</option>{relationYears.map((year) => <option key={year} value={year}>{year}년</option>)}</select></label>
          <label className={styles.check}><input type="checkbox" checked={evidenceOnly} onChange={(event) => setEvidenceOnly(event.target.checked)} /> 근거 있음</label>
          <label className={styles.check}><input type="checkbox" checked={claimOnly} onChange={(event) => setClaimOnly(event.target.checked)} /> 진술 기반</label>
          <button className="btn" type="button" aria-pressed={showAll} onClick={() => { setShowAll((old) => !old); setSelectedEdgeId(null) }}><Search size={15} /> 전체 공개 관계</button>
        </div>
        {archiveView && !loading && !error && graph && (
          <p className={styles.archiveCount}>
            확인된 관계 {publicEdges.length}개 · 표시 {edges.length}개
          </p>
        )}
        <div className={styles.legend} aria-label="관계 상태 범례">{(Object.keys(STATUS_LABEL) as PublicStatus[]).map((status) => <span key={status} className={styles.legendItem}><i className={`${styles.legendLine} ${styles[`status_${status}`]}`} aria-hidden="true" />{statusLabel(status)}</span>)}</div>
        {personalReady && <div className={styles.personalToolbar} aria-label="개인 수사 보드 도구">
          <button type="button" className="btn" aria-pressed={boardMode === 'connect'} onClick={() => changeMode('connect')}>{boardMode === 'connect' ? '연결 취소' : '+ 내 가설 연결'}</button>
          <button type="button" className="btn" aria-pressed={boardMode === 'move'} onClick={() => changeMode('move')}>{boardMode === 'move' ? '배치 완료' : '인물 배치 이동'}</button>
          <label><input type="checkbox" checked={showPersonal} onChange={(event) => setShowPersonal(event.target.checked)} /> 내 가설 표시</label>
          <button type="button" className="btn" onClick={() => {
            if (sid && window.confirm('내 가설과 인물 배치를 모두 초기화할까요? 서버의 공개 관계는 유지됩니다.')) {
              useRelationStore.getState().reset(sid); setPersonalDraft(null); setConnectStart(null); setBoardMode('view'); pinDrag.current = null; setMoving(null); resetView()
            }
          }}>내 기록 초기화</button>
          <span className={styles.legendItem}><i className={`${styles.legendLine} ${styles.personalLegend}`} aria-hidden="true" />내 가설(미검증)</span>
          <p role="status">{boardMode === 'connect' ? (connectStart ? `${npcName(connectStart)} 선택됨 · 연결할 다른 인물을 선택하세요.` : '첫 번째 인물을 선택하세요.') : boardMode === 'move' ? '인물 사진을 끌어 배치하세요. 키보드 방향키로도 이동할 수 있습니다.' : `내 가설 ${personalEdges.length}개 · 두 인물을 연결하고 확보한 증거와 메모를 남길 수 있습니다.`}</p>
          {storageWarning && <p role="alert">브라우저 저장소를 읽거나 쓰지 못했습니다. 현재 화면의 변경은 새로고침 후 유지되지 않을 수 있습니다.</p>}
        </div>}
        <div className={styles.boardTools} aria-label="관계도 화면 제어">
          <button type="button" onClick={() => changeZoom(0.1)} aria-label="확대"><Plus size={16} /></button><span aria-live="polite">{Math.round(zoom * 100)}%</span><button type="button" onClick={() => changeZoom(-0.1)} aria-label="축소"><Minus size={16} /></button>
          <button type="button" onClick={() => setPan((old) => ({ x: old.x - 8, y: old.y }))} aria-label="왼쪽으로 이동"><ChevronLeft size={16} /></button><button type="button" onClick={() => setPan((old) => ({ x: old.x + 8, y: old.y }))} aria-label="오른쪽으로 이동"><ChevronRight size={16} /></button><button type="button" onClick={() => setPan((old) => ({ x: old.x, y: old.y - 8 }))} aria-label="위로 이동"><ChevronUp size={16} /></button><button type="button" onClick={() => setPan((old) => ({ x: old.x, y: old.y + 8 }))} aria-label="아래로 이동"><ChevronDown size={16} /></button><button type="button" onClick={resetView} aria-label="화면 초기화"><RotateCcw size={16} /></button>
          {sel && <button type="button" onClick={() => focusPerson(sel)} aria-label="선택 인물 중심 보기">선택 인물 중심</button>}
        </div>
        <div className={`${styles.board} ${personalReady && boardMode === 'move' ? styles.moveMode : ''}`} onPointerDown={onBoardPointerDown} onPointerMove={onBoardPointerMove} onPointerUp={stopDragging} onPointerCancel={stopDragging} style={{ touchAction: 'none' }}>
          <div ref={canvasRef} className={styles.canvas} style={{ transform: `translate(${pan.x}%, ${pan.y}%) scale(${zoom})` }}>
            <svg className={styles.strings} viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">{edges.map((edge) => { const a = center(edge.source); const b = center(edge.target); const mine = !sel || edge.source === sel || edge.target === sel; return <line key={edge.id} x1={a.x} y1={a.y + 4} x2={b.x} y2={b.y + 4} className={`${mine || hoverEdge === edge.id ? styles.hot : styles.dimLine} ${styles[`status_${edge.confirmationStatus ?? 'VERIFIED_FACT'}`]} ${selectedEdgeId === edge.id ? styles.selectedLine : ''}`} /> })}</svg>
            {edges.map((edge, index) => { const a = center(edge.source); const b = center(edge.target); const mine = !sel || edge.source === sel || edge.target === sel; const show = edges.length <= 4 || (sel ? mine : false) || hoverEdge === edge.id || selectedEdgeId === edge.id; const t = 0.42 + ((index * 3) % 5) * 0.04; const x = a.x + (b.x - a.x) * t; const y = a.y + (b.y - a.y) * t + 4; return <button key={edge.id} type="button" className={[styles.tag, show ? '' : styles.dot, mine ? '' : styles.dimTag, selectedEdgeId === edge.id ? styles.selectedTag : ''].join(' ')} style={{ left: `${x}%`, top: `${y}%` }} onClick={() => { setSelectedEdgeId(edge.id); setSel(null) }} onMouseEnter={() => setHoverEdge(edge.id)} onMouseLeave={() => setHoverEdge(null)} onFocus={() => setHoverEdge(edge.id)} onBlur={() => setHoverEdge(null)} aria-pressed={selectedEdgeId === edge.id} aria-label={`${npcName(edge.source)}와 ${npcName(edge.target)}: ${edge.label} · ${statusLabel(edge.confirmationStatus)}`}>{show ? edge.label : ''}</button> })}
            {personalReady && showPersonal && <svg className={`${styles.strings} ${styles.personalLines}`} viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">{personalEdges.map((item) => <path key={item.id} d={personalGeometry(item).path} />)}</svg>}
            {personalReady && showPersonal && personalEdges.map((item) => {
              const point = personalGeometry(item)
              return <button key={`personal:${item.id}`} type="button" className={`${styles.tag} ${styles.personalTag}`} style={{ left: `${point.x}%`, top: `${point.y}%` }} onClick={() => openPersonal(item)} title={`${npcName(item.source)} ↔ ${npcName(item.target)} · ${item.type}`} aria-label={`내 가설: ${npcName(item.source)}와 ${npcName(item.target)}, ${item.type} 편집`}>{item.type}</button>
            })}
            {isOpen(VICTIM_ID) && <button type="button" className={[styles.pin, sel === VICTIM_ID ? styles.sel : '', personalReady && connectStart === VICTIM_ID ? styles.connectStart : ''].join(' ')} style={{ left: `${center(VICTIM_ID).x}%`, top: `${center(VICTIM_ID).y}%`, ['--tilt' as string]: '0deg' }} {...(personalReady ? pinHandlers(VICTIM_ID) : {})} onClick={() => selectPerson(VICTIM_ID)} aria-label="신기범"><i className={styles.nail} aria-hidden="true" /><span className={styles.photo}><CharacterPortrait id={VICTIM_ID} alt="신기범" /></span><span className={styles.name}>신기범</span></button>}
            {NPC_PUBLIC.map((npc) => { const pos = center(npc.id); const unlocked = isOpen(npc.id); return <button key={npc.id} type="button" disabled={!unlocked} className={[styles.pin, unlocked ? '' : styles.locked, sel === npc.id ? styles.sel : '', personalReady && connectStart === npc.id ? styles.connectStart : ''].join(' ')} style={{ left: `${pos.x}%`, top: `${pos.y}%`, ['--tilt' as string]: `${pos.tilt}deg` }} {...(personalReady && unlocked ? pinHandlers(npc.id) : {})} onClick={() => selectPerson(npc.id)} aria-label={unlocked ? npc.name : '아직 알 수 없는 인물'}><i className={styles.nail} aria-hidden="true" /><span className={styles.photo}>{unlocked ? <CharacterPortrait id={npc.id} alt="" /> : <Lock size={22} />}</span><span className={styles.name}>{unlocked ? npc.name : '???'}</span></button> })}
          </div>
        </div>
      </section>
      <aside className={`${styles.side} ${personalReady ? styles.personalSide : ''}`} aria-label="관계 상세">
        {personalReady && <section className={styles.personalList} aria-label="내 가설 목록">
          <h2>내 가설 · {personalEdges.length}개</h2>
          {personalEdges.length ? <ul>{personalEdges.map((item) => <li key={item.id}><button type="button" onClick={() => openPersonal(item)}>{npcName(item.source)} ↔ {npcName(item.target)} · {item.type}<small>근거 {item.evidenceIds.filter((id) => session?.foundEvidence.includes(id)).length}개{item.memo ? ' · 메모 있음' : ''}</small></button></li>)}</ul> : <p className={styles.contextMuted}>아직 직접 연결한 관계가 없습니다.</p>}
        </section>}
        {personalReady && personalDraft && canUsePerson(personalDraft.source) && canUsePerson(personalDraft.target) && <PersonalRelationEditor
          key={personalDraft.id} initial={personalDraft} existing={personalEdges.some((item) => item.id === personalDraft.id)} availableEvidence={availableEvidence}
          onSave={savePersonal} onCancel={() => setPersonalDraft(null)}
          onDelete={() => { if (sid) useRelationStore.getState().remove(sid, personalDraft.id); setPersonalDraft(null) }}
          onOpenEvidence={openEvidence} />}
        {selectedEdge ? <RelationDetail edge={selectedEdge} evidence={evidence} session={session} openEvidence={openEvidence} openNpc={openNpc} navigate={navigate} /> : (showAll || (archiveView && !picked)) ? <section className={styles.allRelations}><h2>확인된 전체 관계</h2><p className={styles.contextMuted}>{edges.length}개의 공개 관계 · 필터를 적용해 원하는 기록만 볼 수 있습니다.</p>{edges.length ? <ul>{edges.map((edge) => <li key={edge.id}><button type="button" className={styles.relLink} onClick={() => setSelectedEdgeId(edge.id)}>{npcName(edge.source)} · {npcName(edge.target)}</button><span> — {edge.label}</span></li>)}</ul> : <p>조건에 맞는 공개 관계가 없습니다.</p>}</section> : !picked ? <p className={styles.empty}>인물 또는 관계선을 선택하면 공개 근거와 연결된 기록이 표시됩니다.</p> : <PersonDetail picked={picked} edges={edges} session={session} evidence={evidence} setSel={setSel} setSelectedEdgeId={setSelectedEdgeId} openEvidence={openEvidence} openNpc={openNpc} />}</aside>
    </main>
  </div>
}

function RelationDetail({ edge, evidence, session, openEvidence, openNpc, navigate }: { edge: RelationEdge; evidence: ReturnType<typeof useGameStore.getState>['evidence']; session: ReturnType<typeof useGameStore.getState>['session']; openEvidence: (id: string) => void; openNpc: (id: string) => void; navigate: ReturnType<typeof useNavigate> }) {
  const relatedPeople = [...new Set([edge.source, edge.target, ...(edge.statementCharacterIds ?? [])])]
  return <section className={styles.card}><div className={styles.detailKicker}><span className={`${styles.statusBadge} ${styles[`status_${edge.confirmationStatus ?? 'VERIFIED_FACT'}`]}`}>{statusLabel(edge.confirmationStatus)}</span><span>{typeLabel(edge.relationType)}</span></div><h2 className="serif">{npcName(edge.source)} · {npcName(edge.target)}</h2><p className={styles.relationDescription}>{edge.label}</p><dl className={styles.meta}><div><dt>확인 상태</dt><dd>{statusLabel(edge.confirmationStatus)}</dd></div><div><dt>시점</dt><dd>{edge.temporalContext && edge.temporalContext !== 'UNKNOWN' ? `${edge.temporalContext}년` : '명시된 시점 없음'}</dd></div></dl><h3>공개 근거</h3>{(edge.evidenceIds?.length ?? 0) > 0 ? <ul className={styles.linkList}>{edge.evidenceIds?.map((id) => <li key={id}><button type="button" className={styles.evidenceLink} onClick={() => openEvidence(id)}>{evidenceName(id, evidence, session)} · 증거 상세</button></li>)}</ul> : <p className={styles.contextMuted}>현재 연결된 공개 증거가 없습니다.</p>}{(edge.statementCharacterIds?.length ?? 0) > 0 && <><h3>관련 면담</h3><ul className={styles.linkList}>{edge.statementCharacterIds?.map((id) => <li key={id}><button type="button" className={styles.evidenceLink} onClick={() => openNpc(id)}>{npcName(id)} 면담 기록 열기</button></li>)}</ul></>}{(edge.inferenceRefs?.length ?? 0) > 0 && <><h3>검증된 추론</h3><ul className={styles.linkList}>{edge.inferenceRefs?.map((ref) => <li key={ref}><button type="button" className={styles.evidenceLink} onClick={() => navigate('/accuse')}>{ref} · 추론 화면</button></li>)}</ul></>}{edge.incidentYear && <button type="button" className={styles.contextLink} onClick={() => navigate('/play?tool=timeline')}>타임라인에서 시점 확인</button>} {session?.phase === 'INVESTIGATION' && <button type="button" className={styles.contextLink} onClick={() => navigate('/play')}>동료 형사와 상담</button>}{relatedPeople.some((id) => id !== VICTIM_ID && session?.unlockedNpcs.includes(id)) && <div className={styles.detailActions}>{relatedPeople.filter((id) => id !== VICTIM_ID && session?.unlockedNpcs.includes(id)).map((id) => <button type="button" className={styles.talk} key={id} onClick={() => openNpc(id)}><MessageCircle size={16} />{npcName(id)}와 추가 면담</button>)}</div>}</section>
}

function PersonDetail({ picked, edges, session, evidence, setSel, setSelectedEdgeId, openEvidence, openNpc }: { picked: { id: string; name: string; title: string }; edges: RelationEdge[]; session: ReturnType<typeof useGameStore.getState>['session']; evidence: ReturnType<typeof useGameStore.getState>['evidence']; setSel: (id: SelectedId | null) => void; setSelectedEdgeId: (id: string | null) => void; openEvidence: (id: string) => void; openNpc: (id: string) => void }) {
  const related = edges.filter((edge) => edge.source === picked.id || edge.target === picked.id)
  return <div className={styles.card}><CharacterPortrait id={picked.id} alt={`${picked.name}의 사진`} className={styles.big} /><h2 className="serif">{picked.name}</h2><p className={styles.role}>{picked.title}</p><h3>공개된 관계 <span className={styles.count}>{related.length}</span></h3><ul className={styles.list}>{related.length ? related.map((edge) => <li key={edge.id}><button type="button" className={styles.relLink} onClick={() => setSelectedEdgeId(edge.id)}>{npcName(edge.source === picked.id ? edge.target : edge.source)}</button> · {edge.label}<small className={styles.subLabel}>{statusLabel(edge.confirmationStatus)}{edge.temporalContext && edge.temporalContext !== 'UNKNOWN' ? ` · ${edge.temporalContext}년` : ''}</small>{edge.evidenceIds?.length ? <span className={styles.edgeEvidence}>근거 {edge.evidenceIds.map((id) => <button key={id} type="button" className={styles.evidenceLink} onClick={() => openEvidence(id)}>{evidenceName(id, evidence, session)}</button>)}</span> : null}</li>) : <li className={styles.none}>아직 확인된 관계가 없습니다.</li>}</ul>{picked.id !== VICTIM_ID && session?.phase === 'INVESTIGATION' && <button type="button" className={styles.talk} onClick={() => openNpc(picked.id)}><MessageCircle size={16} />{picked.name}와 대화하기</button>}{picked.id !== VICTIM_ID && (session?.phase === 'ACCUSATION' || session?.phase === 'FINISHED') && <p className={styles.talkClosed}>조사가 끝나 더 이상 대화할 수 없습니다.</p>}<button type="button" className={styles.contextLink} onClick={() => { setSel(null); setSelectedEdgeId(null) }}>선택 해제</button></div>
}
