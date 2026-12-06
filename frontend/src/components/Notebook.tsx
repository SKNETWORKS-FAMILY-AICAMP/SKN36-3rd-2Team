import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { NOTE_SECTIONS, useNoteStore, type SavedStatement } from '../store/noteStore'
import { npcName } from '../data/characters'
import styles from './Notebook.module.css'

/** 저장한 진술 한 건: 인물, 수사관 질문, 인물 답변 */
function StatementBody({ s }: { s: SavedStatement }) {
  return (
    <>
      <b>{npcName(s.npcId)}</b>
      {s.question && <q className={styles.question}>{s.question}</q>}
      <span>{s.text}</span>
    </>
  )
}

/** 진술 2개를 좌우로 보는 팝업. 차이 강조·자동 판정 없음 */
function StatementCompare({ pair, onClose }: { pair: SavedStatement[]; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return createPortal(
    <div className={styles.backdrop} onClick={onClose}>
      <div className={styles.modal} role="dialog" aria-modal="true" aria-label="진술 대조" onClick={(e) => e.stopPropagation()}>
        <header>
          <h3 className="serif">진술 대조</h3>
          <button type="button" onClick={onClose} autoFocus>닫기</button>
        </header>
        <div className={styles.compare}>
          {pair.map((s) => <article key={s.id}><StatementBody s={s} /></article>)}
        </div>
      </div>
    </div>,
    document.body,
  )
}

// 직접 쓰는 빈 노트. 시스템이 내용을 채우지 않는다. 항목은 "나만의 추리" 하나뿐이다.
export default function Notebook({ compact = false, mode = 'all' }: { compact?: boolean; mode?: 'all' | 'statements' | 'notes' }) {
  const notes = useNoteStore((s) => s.notes)
  const setNote = useNoteStore((s) => s.setNote)
  const statements = useNoteStore((s) => s.statements)
  const toggleStatement = useNoteStore((s) => s.toggleStatement)
  const section = NOTE_SECTIONS[0]
  // 진술 대조: 2개를 고르고 「대조」를 누르면 팝업에서 좌우로 본다
  const [comparing, setComparing] = useState(false)
  const [picks, setPicks] = useState<string[]>([])
  const [open, setOpen] = useState(false)
  const pickedList = picks.map((id) => statements.find((s) => s.id === id)).filter((s) => s !== undefined)
  // 인물 칩: 누른 인물의 진술만 보여 준다. 그 인물 진술을 다 지우면 전체로 돌아간다
  const [who, setWho] = useState<string | null>(null)
  const npcIds = [...new Set(statements.map((s) => s.npcId))]
  const active = who && npcIds.includes(who) ? who : null
  const shown = active ? statements.filter((s) => s.npcId === active) : statements
  const toggleCompare = () => { setComparing((on) => !on); setPicks([]) }
  const togglePick = (id: string) => setPicks((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : cur.length < 2 ? [...cur, id] : cur))

  return (
    <div className={`${styles.book} ${compact ? styles.compact : ''} ${mode !== 'all' ? styles.separated : ''}`}>
      <div className={styles.page}>
        {mode !== 'notes' && <>
        <div className={styles.head}>
          <h3 className="serif">저장한 진술</h3>
          <button type="button" className={styles.cmpBtn} aria-pressed={comparing} disabled={!comparing && statements.length < 2} title={statements.length < 2 ? '진술을 2개 이상 저장하면 대조할 수 있습니다.' : undefined} onClick={toggleCompare}>
            {comparing ? '대조 끝내기' : '진술 대조'}
          </button>
        </div>
        {statements.length === 1 && <p className={styles.cmpHint}>진술을 1개 더 저장하면 「진술 대조」로 두 진술을 나란히 볼 수 있습니다.</p>}
        {npcIds.length > 1 && (
          <div className={styles.people} role="group" aria-label="인물별 진술 보기">
            <button type="button" aria-pressed={!active} onClick={() => setWho(null)}>전체 {statements.length}</button>
            {npcIds.map((id) => (
              <button key={id} type="button" aria-pressed={active === id} onClick={() => setWho(id)}>
                {npcName(id)} {statements.filter((s) => s.npcId === id).length}
              </button>
            ))}
          </div>
        )}
        {comparing && (
          <div className={styles.pickBar} aria-live="polite">
            <span>{picks.length < 2 ? `대조할 진술을 ${2 - picks.length}개 더 고르세요` : '「대조」를 누르면 나란히 봅니다'} · {picks.length} / 2</span>
            <button type="button" className={styles.cmpBtn} disabled={pickedList.length < 2} onClick={() => setOpen(true)}>대조</button>
          </div>
        )}
        {statements.length === 0 ? (
          <p className={styles.empty}>면담 중 인물 답변 아래 「진술 저장」을 누르면 질문과 함께 여기에 모입니다. 2개 이상 모이면 「진술 대조」로 나란히 볼 수 있습니다.</p>
        ) : (
          <ul className={styles.statements}>
            {shown.map((s) => (
              <li key={s.id}>
                {comparing && (
                  <button type="button" className={styles.pick} aria-pressed={picks.includes(s.id)} disabled={!picks.includes(s.id) && picks.length >= 2} onClick={() => togglePick(s.id)} aria-label={`${npcName(s.npcId)} 진술 대조에 ${picks.includes(s.id) ? '빼기' : '넣기'}`}>
                    {picks.includes(s.id) ? picks.indexOf(s.id) + 1 : ''}
                  </button>
                )}
                <div className={styles.entry}><StatementBody s={s} /></div>
                {!comparing && <button type="button" onClick={() => toggleStatement(s)} aria-label={`${npcName(s.npcId)} 진술 삭제`}>삭제</button>}
              </li>
            ))}
          </ul>
        )}
        {open && pickedList.length === 2 && <StatementCompare pair={pickedList} onClose={() => setOpen(false)} />}
        </>}
        {mode !== 'statements' && <>
        <h3 className="serif">{section.title}</h3>
        <textarea
          value={notes.theory}
          placeholder={section.hint}
          onChange={(e) => setNote('theory', e.target.value)}
          spellCheck={false}
          aria-label={section.title}
        />
        <p className={styles.saved}>자동 저장 · 이 기기에만 보관되며 서버로 보내지 않습니다</p>
        </>}
      </div>
    </div>
  )
}
