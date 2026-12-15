import { useEffect, useRef, useState } from 'react'
import { npcName } from '../../data/characters'
import { PERSONAL_TYPES, type PersonalRelation, type PersonalRelationType } from '../../store/relationStore'
import styles from './Relations.module.css'

interface Props {
  initial: PersonalRelation
  existing: boolean
  availableEvidence: { id: string; label: string }[]
  onSave: (relation: PersonalRelation) => boolean
  onDelete: () => void
  onCancel: () => void
  onOpenEvidence: (id: string) => void
}

export default function PersonalRelationEditor({ initial, existing, availableEvidence, onSave, onDelete, onCancel, onOpenEvidence }: Props) {
  const [draft, setDraft] = useState(initial)
  const [error, setError] = useState('')
  const ref = useRef<HTMLElement>(null)
  useEffect(() => { ref.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }, [])
  const allowed = new Set(availableEvidence.map((item) => item.id))
  const selected = draft.evidenceIds.filter((id) => allowed.has(id))
  const toggleEvidence = (id: string) => {
    if (!allowed.has(id)) return
    setDraft((old) => ({ ...old, evidenceIds: selected.includes(id) ? selected.filter((item) => item !== id) : [...selected, id] }))
  }
  return <section ref={ref} className={styles.personalEditor} aria-label="개인 가설 편집">
    <h2>내 가설 · {existing ? '편집' : '새 연결'}</h2>
    <p className={styles.personalPair}>{npcName(draft.source)} ↔ {npcName(draft.target)}</p>
    <p className={styles.contextMuted}>개인 추리 기록입니다. 확인된 사실이나 게임 판정에 반영되지 않습니다.</p>
    <form onSubmit={(event) => {
      event.preventDefault()
      if (!onSave({ ...draft, evidenceIds: selected, memo: draft.memo.trim() })) setError('가설을 저장하지 못했습니다. 현재 수사 상태를 확인해 주세요.')
    }}>
      <label>관계 유형<select value={draft.type} onChange={(event) => setDraft((old) => ({ ...old, type: event.target.value as PersonalRelationType }))}>
        {PERSONAL_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
      </select></label>
      <label>추리 메모<textarea value={draft.memo} maxLength={1000} rows={4} placeholder="두 인물을 연결한 이유를 기록하세요." onChange={(event) => setDraft((old) => ({ ...old, memo: event.target.value }))} /></label>
      <fieldset className={styles.personalEvidence}>
        <legend>근거 증거 · {selected.length}개</legend>
        {availableEvidence.length ? availableEvidence.map(({ id, label }) => <div key={id} className={styles.personalEvidenceRow}>
          <label><input type="checkbox" checked={selected.includes(id)} onChange={() => toggleEvidence(id)} /><span>{id} · {label}</span></label>
          <button type="button" className={styles.evidenceLink} onClick={() => onOpenEvidence(id)}>원문</button>
        </div>) : <p className={styles.contextMuted}>아직 확보한 증거가 없습니다.</p>}
      </fieldset>
      {error && <p role="alert" className={styles.error}>{error}</p>}
      <div className={styles.personalActions}>
        <button type="submit" className="btn btn--primary">저장</button>
        <button type="button" className="btn" onClick={onCancel}>취소</button>
        {existing && <button type="button" className="btn" onClick={() => { if (window.confirm('이 가설 연결을 삭제할까요?')) onDelete() }}>삭제</button>}
      </div>
    </form>
  </section>
}
