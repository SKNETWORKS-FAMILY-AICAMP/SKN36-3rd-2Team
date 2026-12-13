import { useEffect, useState } from 'react'
import { getTimeline, type Timeline as TimelineData, type TimelineItem } from '../../api/timelineApi'
import { evidenceName, useGameStore } from '../../store/gameStore'
import { useNoteStore } from '../../store/noteStore'
import { EvidenceCompare } from '../Evidence/EvidenceParts'
import type { EmbedProps } from '../embed'
import styles from './Timeline.module.css'

type Order = 'found' | 'time'

const chapterDisplay: Record<string, string> = {
  CH00: '프롤로그', CH01: '초기 수사', CH02: '2016년 기록 조사',
  CH03: '2026년 사건 밤 조사', CH04: '최종 추리',
}

// 서버 원문에 섞인 마크다운 강조 기호(**, __, `)만 지우고 글은 그대로 보여 준다
const plain = (text?: string | null) => (text ?? '').replace(/\*\*|__|`/g, '')

const byTime = (a: TimelineItem, b: TimelineItem) => {
  const at = a.occurredAt ?? a.recordedAt
  const bt = b.occurredAt ?? b.recordedAt
  if (at && bt) return at.localeCompare(bt)
  if (at || bt) return at ? -1 : 1
  if (a.clockTime && b.clockTime) return a.clockTime.localeCompare(b.clockTime)
  return a.clockTime ? -1 : b.clockTime ? 1 : 0
}

/** 마지막으로 타임라인을 본 revision(세션별, 이 기기에만) */
const seenKey = (sessionId: string) => `serin-timeline-seen-${sessionId}`
function loadSeen(sessionId: string): number {
  try { return Number(localStorage.getItem(seenKey(sessionId))) || 0 } catch { return 0 }
}

/** 발견 순/시각 순 전환, 「새로 알게 됨」, 플레이어가 직접 하는 모순 표시 */
export function TimelineList({ items, seen, canMark }: { items: TimelineItem[]; seen: number; canMark: boolean }) {
  const [order, setOrder] = useState<Order>('found')
  const [query, setQuery] = useState('')
  const [onlyMarked, setOnlyMarked] = useState(false)
  // 챕터별 보기. 항목에 실제로 있는 챕터만 버튼으로 보여 준다
  const [chapter, setChapter] = useState('all')
  const chapters = [...new Set(items.map((i) => i.chapterId).filter((c): c is string => !!c))].sort()
  const marks = useNoteStore((s) => s.marks)
  const toggleMark = useNoteStore((s) => s.toggleMark)
  // 항목 아래에 펼친 근거 증거(한 번에 하나). 값은 「항목ID:증거ID」
  const [openEv, setOpenEv] = useState<string | null>(null)
  const session = useGameStore((s) => s.session)
  const cache = useGameStore((s) => s.evidence)
  const loadEvidence = useGameStore((s) => s.loadEvidence)
  const toggleEv = (key: string, evidenceId: string) => {
    if (openEv === key) { setOpenEv(null); return }
    void loadEvidence(evidenceId)
    setOpenEv(key)
  }
  const q = query.trim().toLowerCase()
  const filtered = items.filter((item) =>
    (chapter === 'all' || item.chapterId === chapter) &&
    (!onlyMarked || marks.includes(item.id)) &&
    (!q || [plain(item.title), plain(item.description), item.timeLabel].some((t) => t?.toLowerCase().includes(q))))
  const shown = order === 'time' ? [...filtered].sort(byTime) : filtered
  // 시각 순에서 같은 시각에 알게 된 사실이 여럿이면 첫 항목에 개수를 보여 준다(모순 판단은 하지 않는다)
  const sameTime = (label?: string | null) => (label ? shown.filter((i) => i.timeLabel === label).length : 0)

  return (
    <>
      <div className={styles.order} role="group" aria-label="정렬">
        {(['found', 'time'] as const).map((o) => (
          <button key={o} type="button" aria-pressed={order === o} onClick={() => setOrder(o)}>
            {o === 'found' ? '발견 순' : '시각 순'}
          </button>
        ))}
        {canMark && (
          <button type="button" aria-pressed={onlyMarked} onClick={() => setOnlyMarked(!onlyMarked)}>표시한 것만</button>
        )}
        {chapters.length > 1 && ['all', ...chapters].map((c) => (
          <button key={c} type="button" aria-pressed={chapter === c} onClick={() => setChapter(c)}>
            {c === 'all' ? '전체' : chapterDisplay[c] ?? c}
          </button>
        ))}
        <input
          type="search"
          className={styles.filterInput}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="제목·내용 검색"
          aria-label="타임라인 검색"
        />
      </div>
      {order === 'time' && <p className={styles.noMatch}>발생 기록과 문서의 예정·기재 시각은 구분됩니다. 날짜가 없는 시각은 날짜 확인 항목 뒤에 표시합니다.</p>}
      {shown.length === 0 && <p className={styles.noMatch} role="status">조건에 맞는 항목이 없습니다.</p>}
      <ol className={styles.list}>
        {shown.map((item, i) => {
          const marked = canMark && marks.includes(item.id)
          const group = order === 'time' ? sameTime(item.timeLabel) : 0
          const first = group > 1 && shown[i - 1]?.timeLabel !== item.timeLabel
          return (
            <li key={item.id} className={marked ? styles.marked : undefined}>
              <span className={styles.time}>
                {item.timeLabel || '시각 미상'}
                {first && <small className={styles.same}>같은 시각 {group}건</small>}
              </span>
              <p>
                {item.discoveredRevision > seen && <em className={styles.new}>새로 알게 됨</em>}
                <b>{plain(item.title)}</b>
                {item.description && <span className={styles.desc}>{plain(item.description)}</span>}
              </p>
              {canMark && (
                <button type="button" className={styles.mark} aria-pressed={marked} onClick={() => toggleMark(item.id)}>
                  {marked ? '모순 표시 해제' : '모순 표시'}
                </button>
              )}
              {item.sourceIds && item.sourceIds.length > 0 && (
                <span className={styles.sources}>
                  {item.sourceIds.map((eid) => {
                    const key = `${item.id}:${eid}`
                    const label = item.sourceIds!.length > 1 ? `증거 보기 · ${evidenceName(eid, cache, session)}` : '증거 보기'
                    return (
                      <button key={eid} type="button" className={styles.source} aria-expanded={openEv === key} onClick={() => toggleEv(key, eid)}>
                        {openEv === key ? '증거 닫기' : label}
                      </button>
                    )
                  })}
                </span>
              )}
              {openEv?.startsWith(`${item.id}:`) && (
                <div className={styles.sourceDetail}>
                  <EvidenceCompare ids={[openEv.slice(item.id.length + 1)]} />
                </div>
              )}
            </li>
          )
        })}
      </ol>
    </>
  )
}

export default function Timeline({ embedded = false, readOnly = false }: EmbedProps = {}) {
  const sessionId = useGameStore((s) => s.session?.sessionId)
  const revision = useGameStore((s) => s.session?.revision)
  const [data, setData] = useState<TimelineData | null>(null)
  const [failed, setFailed] = useState(false)
  // 첫 응답을 받기 전에는 「불러오는 중」, 받았는데 서버에 타임라인이 없으면(null) 「서버 준비 중」
  const [loaded, setLoaded] = useState(false)
  // 이번에 열었을 때의 기준. 화면을 닫기 전까지는 같은 항목에 「새로 알게 됨」이 남는다
  const [seen, setSeen] = useState(0)

  useEffect(() => { if (sessionId) setSeen(loadSeen(sessionId)) }, [sessionId])

  // 게임 상태가 바뀔 때마다 다시 받는다(서버가 미발견 항목을 거른다)
  useEffect(() => {
    if (!sessionId) return
    let alive = true
    getTimeline(sessionId)
      .then((t) => {
        if (!alive) return
        setData(t); setFailed(false); setLoaded(true)
        if (t) try { localStorage.setItem(seenKey(sessionId), String(t.revision)) } catch { /* ignore */ }
      })
      .catch(() => { if (alive) { setFailed(true); setLoaded(true) } })
    return () => { alive = false }
  }, [sessionId, revision])

  return (
    <section className={`${styles.page} ${embedded ? styles.embedded : ''}`} aria-label="타임라인">
      <h2 className={styles.title}>타임라인</h2>
      {failed ? <p className={styles.empty} role="status">타임라인을 불러오지 못했습니다. 잠시 후 다시 열어 주세요.</p>
        : !loaded ? <p className={styles.empty} role="status">불러오는 중입니다.</p>
: !data ? <p className={styles.empty} role="status">서버 준비 중입니다. 알게 된 사실이 생기면 여기에 순서대로 쌓입니다.</p>
        : data.items.length === 0 ? <p className={styles.empty} role="status">아직 알게 된 사실이 없습니다. 증거를 모으고 인물에게 질문해 보세요.</p>
        : <TimelineList items={data.items} seen={seen} canMark={data.contradictionMarkingAvailable && !readOnly} />}
    </section>
  )
}
