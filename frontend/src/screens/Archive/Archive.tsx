import { useEffect, useMemo, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'

import type { Message, ReconstructionSelections } from '../../api/types'
import { api } from '../../api/client'
import { ENDINGS, endingKeyOf } from '../../data/endings'
import { npcName } from '../../data/characters'
import { evidenceName, useGameStore } from '../../store/gameStore'
import { useNoteStore } from '../../store/noteStore'
import LoadingStatus from '../../components/LoadingStatus'
import StoryHistory from '../../components/StoryHistory'
import CharacterPortrait from '../../components/CharacterPortrait'
import Evidence from '../Evidence/Evidence'
import Relations from '../Relations/Relations'
import Timeline from '../Timeline/Timeline'
import styles from './Archive.module.css'

type ArchiveTab =
  | 'summary'
  | 'evidence'
  | 'conversations'
  | 'statements'
  | 'inferences'
  | 'relations'
  | 'timeline'
  | 'notes'
  | 'story'
  | 'reconstruction'

const TABS: { key: ArchiveTab; label: string }[] = [
  { key: 'summary', label: '종합 보고서' },
  { key: 'evidence', label: '증거 기록' },
  { key: 'conversations', label: 'NPC 면담 기록' },
  { key: 'statements', label: '저장 진술' },
  { key: 'inferences', label: '검증된 추론' },
  { key: 'relations', label: '인물 관계도' },
  { key: 'timeline', label: '사건 타임라인' },
  { key: 'notes', label: '수사 메모' },
  { key: 'story', label: '사건 기록 보관함' },
  { key: 'reconstruction', label: '최종 사건 재구성' },
]

function readLocalSessionId(): string | null {
  try {
    const id = localStorage.getItem('serin-session-id')
    return id && id.trim() ? id : null
  } catch {
    return null
  }
}

function displayEnding(session: ReturnType<typeof useGameStore.getState>['session'], final: ReturnType<typeof useGameStore.getState>['final']) {
  if (!final || !session || final.sessionId !== session.sessionId) return null
  const key = endingKeyOf(final.response)
  return {
    key,
    label: ENDINGS.find((ending) => ending.key === key)?.label ?? key,
    title: final.response.ending?.title ?? '엔딩 기록',
    explanation: final.response.ending?.text ?? '서버가 공개한 엔딩 설명이 없습니다.',
  }
}

const ARCHIVE_AXES = [
  { key: 'motive', label: '동기' },
  { key: 'access', label: '접근' },
  { key: 'timeline', label: '시간' },
  { key: 'coverup', label: '은폐' },
] as const

function readReconstruction(
  sessionId: string,
  found: string[],
): ReconstructionSelections {
  try {
    const raw = localStorage.getItem(
      `serin-reconstruction-draft:${sessionId}`
    )
    if (!raw) return {}

    const data = JSON.parse(raw)
    const safe: ReconstructionSelections = {}

    for (const { key } of ARCHIVE_AXES) {
      const ids = data?.recon?.[key]

      if (!Array.isArray(ids) || ids.length > 3) continue

      safe[key] = [...new Set(
        ids.filter((id: unknown): id is string =>
          typeof id === 'string' && found.includes(id)
        )
      )]
    }

    return safe
  } catch {
    return {}
  }
}

export default function Archive() {
  const navigate = useNavigate()
  const session = useGameStore((state) => state.session)
  const evidenceCache = useGameStore((state) => state.evidence)
  const final = useGameStore((state) => state.final)
  const evidence = useGameStore((state) => state.evidence)
  const ensureSession = useGameStore((state) => state.ensureSession)
  const startGame = useGameStore((state) => state.startGame)
  const notes = useNoteStore((state) => state.notes)
  const statements = useNoteStore((state) => state.statements)

  const [booted, setBooted] = useState(Boolean(session))
  const [bootError, setBootError] = useState<string | null>(null)
  const [tab, setTab] = useState<ArchiveTab>('summary')
  const [npcId, setNpcId] = useState<string>('')
  const [evidenceFocusId, setEvidenceFocusId] = useState<string | null>(null)
  const [histories, setHistories] = useState<Record<string, Message[]>>({})
  const [historyState, setHistoryState] = useState<'idle' | 'loading' | 'ready' | 'error'>('idle')
  const [conversationQuery, setConversationQuery] = useState('')
  const [newGameBusy, setNewGameBusy] = useState(false)

  // Archive entry is restore-only: do not create a new server session merely by opening /archive.
  useEffect(() => {
    if (session) {
      setBooted(true)
      return
    }
    if (!readLocalSessionId()) {
      setBooted(true)
      return
    }
    let alive = true
    void ensureSession().catch((error: unknown) => {
      if (alive) setBootError(error instanceof Error ? error.message : '종료된 수사 기록을 불러오지 못했습니다.')
    }).finally(() => {
      if (alive) setBooted(true)
    })
    return () => { alive = false }
  }, [ensureSession, session])

  const sessionId = session?.sessionId ?? ''
  const unlockedNpcIds = session?.unlockedNpcs ?? []
  const unlockedKey = unlockedNpcIds.join(',')
  const ending = displayEnding(session, final)

  useEffect(() => {
    if (!unlockedNpcIds.length) {
      setNpcId('')
      return
    }
    setNpcId((current) => unlockedNpcIds.includes(current) ? current : unlockedNpcIds[0])
  }, [unlockedKey])

  // One bounded GET per unlocked NPC. No selection, chat, or mutation request is made.
  useEffect(() => {
    if (!sessionId || session?.phase !== 'FINISHED') return
    let alive = true
    setHistoryState('loading')
    void Promise.all(unlockedNpcIds.map(async (id) => {
      try {
        return [id, await api.getMessages(sessionId, id)] as const
      } catch {
        return [id, []] as const
      }
    })).then((rows) => {
      if (!alive) return
      setHistories(Object.fromEntries(rows))
      setHistoryState('ready')
    }).catch(() => {
      if (alive) setHistoryState('error')
    })
    return () => { alive = false }
  }, [sessionId, session?.phase, unlockedKey])

  const interviewedIds = useMemo(
    () => unlockedNpcIds.filter((id) => (histories[id]?.length ?? 0) > 0),
    [histories, unlockedKey],
  )
  const score = session?.collection
  const scorePercent = score && score.total > 0 ? Math.round((score.score / score.total) * 100) : null
  const foundCount = session?.foundEvidence.length ?? 0
  const evidenceTotal = session?.evidenceTotal
  const conversationMessages = useMemo(() => {
    const query = conversationQuery.trim().toLowerCase()
    const messages = npcId ? histories[npcId] ?? [] : []
    return query ? messages.filter((message) => message.text.toLowerCase().includes(query)) : messages
  }, [conversationQuery, histories, npcId])
  const exchangeCount = (id: string) => (histories[id] ?? []).filter((message) => message.role === 'player').length

  const openNewGame = async () => {
    if (newGameBusy) return
    setNewGameBusy(true)
    try {
      await startGame()
      navigate('/story')
    } catch (error) {
      setBootError(error instanceof Error ? error.message : '새 수사를 시작하지 못했습니다.')
    } finally {
      setNewGameBusy(false)
    }
  }

  const openEvidence = (id: string) => {
    setEvidenceFocusId(id)
    setTab('evidence')
  }

  if (!booted) {
    return <main className={styles.page}><LoadingStatus message="종료된 수사 기록을 확인하는 중입니다." /></main>
  }

  if (bootError && !session) {
    return <main className={styles.page}><section className={styles.emptyState} role="alert"><h1>사건 아카이브를 열 수 없습니다.</h1><p>{bootError}</p><button type="button" className="btn" onClick={() => navigate('/')}>처음으로</button></section></main>
  }

  if (!session) {
    return <main className={styles.page}><section className={styles.emptyState}><h1>종료된 수사 기록이 없습니다.</h1><p>새 수사를 시작한 뒤 엔딩을 보면 이곳에서 기록을 다시 열람할 수 있습니다.</p><button type="button" className="btn" onClick={() => navigate('/')}>처음으로</button></section></main>
  }

  if (session.phase !== 'FINISHED') return <Navigate to="/final" replace />

  const renderContent = () => {
    switch (tab) {
      case 'summary':
        return <section className={styles.content} aria-label="종합 수사 보고서">
          <header className={styles.sectionHead}><p className={styles.kicker}>CASE 001 · READ-ONLY ARCHIVE</p><h1 className="serif">종합 수사 보고서</h1><p>서버에 실제로 저장되고 현재 세션에 공개된 기록만 표시합니다.</p></header>
          <div className={styles.summaryGrid}>
            <article><span>엔딩 유형</span><strong>{ending?.label ?? '확인 불가'}</strong><p>{ending?.title ?? '엔딩 응답을 불러오지 못했습니다.'}</p></article>
            <article><span>최종 수사 점수</span><strong>{score ? `${score.score} / ${score.total}` : '미기록'}</strong><p>{scorePercent === null ? '수집률을 계산할 기준이 없습니다.' : `점수 기준 수집률 ${scorePercent}%`}</p></article>
            <article><span>확보한 증거</span><strong>{evidenceTotal ? `${foundCount} / ${evidenceTotal}` : `${foundCount}개`}</strong><p>서버가 반환한 증거 슬롯 기준입니다. 승인 획득 가능 범위와 동일하다고 단정하지 않습니다.</p></article>
            <article><span>실제 면담 기록</span><strong>{historyState === 'loading' ? '확인 중…' : `${interviewedIds.length}명`}</strong><p>해금된 인물이 아니라 실제 저장 대화가 있는 인물만 셉니다.</p></article>
          </div>
          <section className={styles.explanation}><h2>승인된 엔딩 설명</h2><p>{ending?.explanation ?? '서버에 공개된 엔딩 설명이 없습니다.'}</p>{ending?.key === 'FULL' || ending?.key === 'DEEP' ? final?.response.truth && <dl><div><dt>범인</dt><dd>{npcName(final.response.truth.perpetratorId)}</dd></div><div><dt>동기</dt><dd>{final.response.truth.motive}</dd></div><div><dt>사망 원인</dt><dd>{final.response.truth.causeOfDeath}</dd></div><div><dt>범행 수법</dt><dd>{final.response.truth.crimeMethod}</dd></div></dl> : null}</section>
          <div className={styles.progressGrid}><article><h2>챕터 진행</h2><p>{session.unlockedChapters?.join(' · ') ?? '확인 불가'}</p><small>현재 챕터 {session.currentChapter ?? '확인 불가'} · 종료 상태</small></article><article><h2>검증된 추론</h2><p>{session.inferenceHistory?.length ?? 0}건</p><small>서버가 기록한 비교 결과만 포함합니다.</small></article><article><h2>사건 재구성</h2><p>{session.reconstructionCompleted ? '완료' : '미완료 또는 미기록'}</p><small>과거 제출 조합은 서버가 저장하지 않았으면 복원하지 않습니다.</small></article></div>
          <section className={styles.reportRelations}>
            <Relations
              embedded
              archiveView
              onNpcSelect={(id) => {
                setNpcId(id)
                setTab('conversations')
              }}
              onEvidenceSelect={openEvidence}
            />
          </section>
          <section className={styles.replayGuide}><h2>미완료 조사와 재플레이</h2><p>현재 엔딩에서 공개되지 않은 자료의 제목·보유자·획득 조건은 추정하지 않습니다. 다른 조사 방향은 새 세션에서 직접 확인할 수 있습니다.</p><button type="button" className="btn" onClick={() => void openNewGame()} disabled={newGameBusy}>{newGameBusy ? '준비 중…' : '새로운 수사 시작'}</button></section>
        </section>
      case 'evidence':
        return <Evidence embedded readOnly archiveOnly initialEvidenceId={evidenceFocusId} onNpcSelect={(id) => { setNpcId(id); setTab('conversations') }} onEvidenceSelect={openEvidence} onTimelineSelect={() => setTab('timeline')} />
      case 'conversations':
        return <section className={styles.content} aria-label="NPC 면담 기록"><header className={styles.sectionHead}><h1 className="serif">NPC 면담 기록</h1><p>실제로 저장된 질문과 답변만 읽습니다. 종료 세션에서는 새 질문·증거 제시·인물 선택 요청을 보내지 않습니다.</p></header><div className={styles.npcArchive}><nav className={styles.npcList} aria-label="면담 인물 선택">{unlockedNpcIds.map((id) => <button key={id} type="button" className={npcId === id ? styles.selected : ''} onClick={() => { setNpcId(id); setConversationQuery('') }}><span>{npcName(id)}</span><small>{exchangeCount(id)}회</small></button>)}</nav><div className={styles.chatArchive}>{historyState === 'loading' && <p role="status">면담 기록을 불러오는 중입니다.</p>}{historyState === 'error' && <p role="alert">일부 면담 기록을 불러오지 못했습니다.</p>}{npcId && <><header className={styles.chatHead}><CharacterPortrait id={npcId} alt="" className={styles.chatPortrait} /><div><h2>{npcName(npcId)}</h2><p>저장된 교환 {exchangeCount(npcId)}회 · 실제 면담 시각은 기록되지 않았습니다.</p></div></header><input type="search" className={styles.conversationSearch} value={conversationQuery} onChange={(event) => setConversationQuery(event.target.value)} placeholder="질문·답변 검색" aria-label="질문·답변 검색" />{conversationMessages.length ? <div className={styles.transcript}>{conversationMessages.map((message) => <article key={message.id} className={message.role === 'player' ? styles.playerMessage : styles.npcMessage}><span>{message.role === 'player' ? '수사관' : npcName(npcId)}</span>{message.presentedEvidenceIds?.length ? <small>첨부 증거: {message.presentedEvidenceIds.map((id) => evidenceName(id, evidence, session)).join(' · ')}</small> : null}<p>{message.text}</p></article>)}</div> : <p className={styles.emptyInline}>{conversationQuery ? '검색 결과가 없습니다.' : '이 인물과 저장된 대화가 없습니다.'}</p>}</>}</div></div></section>
      case 'statements':
        return <section className={styles.content}><header className={styles.sectionHead}><h1 className="serif">저장 진술</h1><p>이 기기에서 플레이어가 저장한 진술입니다. 서버가 새 진술을 생성하지 않습니다.</p></header>{statements.length ? <div className={styles.statementList}>{statements.map((statement) => <article key={statement.id}><h2>{npcName(statement.npcId)}</h2>{statement.question && <p className={styles.muted}>질문: {statement.question}</p>}<p>{statement.text}</p></article>)}</div> : <p className={styles.emptyInline}>저장한 진술이 없습니다.</p>}</section>
      case 'inferences':
        return <section className={styles.content}><header className={styles.sectionHead}><h1 className="serif">검증된 추론</h1><p>서버의 inferenceHistory에 실제로 기록된 검증 결과만 표시합니다.</p></header>{session.inferenceHistory?.length ? <div className={styles.inferenceList}>{session.inferenceHistory.map((item, index) => <article key={`${item.revision}-${index}`}><span>기록 v{item.revision}</span><h2>{item.meaning || '공개 설명 없음'}</h2>{item.evidenceIds.length ? <p>공개 근거: {item.evidenceIds.map((id) => evidenceName(id, evidence, session)).join(' · ')}</p> : <p className={styles.muted}>보호 자료가 포함되었거나 공개 가능한 증거 조합이 없습니다.</p>}</article>)}</div> : <p className={styles.emptyInline}>검증된 추론 기록이 없습니다. 기존 세션의 기록을 추정해 채우지 않습니다.</p>}</section>
      case 'relations':
        return <Relations embedded archiveView onNpcSelect={(id) => { setNpcId(id); setTab('conversations') }} onEvidenceSelect={openEvidence} />
      case 'timeline':
        return <Timeline embedded readOnly />
      case 'notes':
        return <section className={styles.content}><header className={styles.sectionHead}><h1 className="serif">수사 메모</h1><p>서버 판정과 무관한 이 기기의 플레이어 메모를 읽기 전용으로 보여 줍니다.</p></header>{notes.theory.trim() ? <article className={styles.notePaper}>{notes.theory}</article> : <p className={styles.emptyInline}>작성한 메모가 없습니다.</p>}</section>
      case 'story':
        return <section className={styles.content}><header className={styles.sectionHead}><h1 className="serif">사건 기록 보관함</h1><p>종료 세션의 스토리 기록을 읽기 전용으로 다시 봅니다.</p></header><StoryHistory sessionId={sessionId} revision={session.revision} readOnly label="사건 기록 열기" /></section>
      case 'reconstruction':
        return <section className={styles.content}><header className={styles.sectionHead}><h1 className="serif">최종 사건 재구성</h1><p>재구성을 다시 제출하지 않고 서버에 남은 완료 상태와 실제 최종 지목 기록만 확인합니다.</p></header><div className={styles.reconstruction}><article><span>동기</span><strong>{session.reconstructionCompleted ? '완료 상태에 포함' : '미기록'}</strong></article><article><span>접근</span><strong>{session.reconstructionCompleted ? '완료 상태에 포함' : '미기록'}</strong></article><article><span>시간</span><strong>{session.reconstructionCompleted ? '완료 상태에 포함' : '미기록'}</strong></article><article><span>은폐</span><strong>{session.reconstructionCompleted ? '완료 상태에 포함' : '미기록'}</strong></article></div>{final?.evidenceIds.length ? <p>최종 지목 시 실제로 제출된 증거: {final.evidenceIds.map((id) => evidenceName(id, evidence, session)).join(' · ')}</p> : <p className={styles.muted}>최종 지목 시 제출한 증거 조합은 로컬 기록에 없어 복원하지 않습니다.</p>}</section>
        return <section className={styles.content}><header className={styles.sectionHead}><h1 className="serif">사건 기록 보관함</h1><p>종료 세션의 스토리 기록을 읽기 전용으로 다시 봅니다.</p></header><StoryHistory sessionId={sessionId} revision={session.revision} readOnly inline /></section>
      case 'reconstruction': {
        const selections = readReconstruction(
          sessionId, session.foundEvidence
        )

        const finalIds =
          final?.sessionId === sessionId && !final.gaveUp
            ? final.evidenceIds.filter(id =>
                session.foundEvidence.includes(id))
            : []

        return (
          <section className={styles.content}>
            <header className={styles.sectionHead}>
              <h1 className="serif">최종 사건 재구성</h1>
              <p>
                서버 검증 상태:
                {' '}
                {session.reconstructionCompleted
                  ? '완료'
                  : '미완료 또는 미기록'}
              </p>
            </header>

            <p className={styles.muted}>
              항목별 증거는 이 기기에 저장된 선택 기록입니다.
              서버가 승인한 정확한 조합과 동일하다고
              단정하지 않습니다.
            </p>

            <div className={styles.reconstructionDetail}>
              {ARCHIVE_AXES.map(({ key, label }) => {
                const ids = selections[key] ?? []

                return (
                  <article key={key}>
                    <h2>{label}</h2>

                    {ids.length ? (
                      <ul className={styles.reconEvidence}>
                        {ids.map(id => (
                          <li key={id}>
                            <button type="button"
                              onClick={() => openEvidence(id)}>
                              <small>{id}</small>
                              <span>
                                {evidenceName(
                                  id, evidenceCache, session
                                )}
                              </span>
                            </button>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className={styles.muted}>
                        저장된 선택 기록 없음
                      </p>
                    )}
                  </article>
                )
              })}
            </div>

            <section className={styles.explanation}>
              <h2>최종 지목 증거 선택 기록</h2>

              {finalIds.length ? (
                <ul className={styles.reconEvidence}>
                  {finalIds.map(id => (
                    <li key={id}>
                      <button type="button"
                        onClick={() => openEvidence(id)}>
                        <small>{id}</small>
                        <span>
                          {evidenceName(
                            id, evidenceCache, session
                          )}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className={styles.muted}>
                  이 기기에 저장된 최종 지목 증거가 없습니다.
                </p>
              )}
            </section>
          </section>
        )
      }
    }
  }

  return <div className={styles.page}>
    <header className={styles.header}><div><p className={styles.kicker}>CASE 001 · READ-ONLY ARCHIVE</p><h1 className="serif">사건 기록 아카이브</h1></div><div className={styles.headerActions}><button type="button" className="btn" onClick={() => navigate('/final')}>최종 화면</button><button type="button" className="btn" disabled={newGameBusy} onClick={() => void openNewGame()}>{newGameBusy ? '준비 중…' : '새로운 수사 시작'}</button></div></header>
    <nav className={styles.tabs} aria-label="사건 아카이브 메뉴">{TABS.map((item) => <button key={item.key} type="button" className={tab === item.key ? styles.tabActive : ''} aria-current={tab === item.key ? 'page' : undefined} onClick={() => setTab(item.key)}>{item.label}</button>)}</nav>
    <main className={styles.main}>{renderContent()}</main>
  </div>
}
