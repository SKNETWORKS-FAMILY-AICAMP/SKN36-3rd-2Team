import { evidenceName, useGameStore } from '../../store/gameStore'
import styles from './Evidence.module.css'

/** 서버가 실제로 기록한 추론만 다시 보여 주는 읽기 전용 목록. */
export default function InferenceHistory() {
  const session = useGameStore((s) => s.session)
  const evidence = useGameStore((s) => s.evidence)
  const records = session?.inferenceHistory ?? []

  return (
    <section className={styles.historyPanel} aria-label="검증된 추론 기록">
      <h2>검증된 추론 기록</h2>
      {records.length === 0 ? (
        <p className={styles.contextMuted}>아직 서버가 검증해 기록한 추론이 없습니다.</p>
      ) : (
        <ol className={styles.historyList}>
          {records.map((record) => (
            <li key={`${record.revision}:${record.meaning}`}>
              <strong>{record.meaning}</strong>
              {record.evidenceIds.length > 0 ? (
                <span>사용한 공개 자료 · {record.evidenceIds.map((id) => `${id} ${evidenceName(id, evidence, session)}`).join(' · ')}</span>
              ) : (
                <span>보호 자료가 포함되어 실제 조합은 표시하지 않습니다.</span>
              )}
              <small>기록 revision {record.revision}</small>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
