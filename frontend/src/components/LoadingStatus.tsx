import styles from './LoadingStatus.module.css'

export default function LoadingStatus({ message }: { message: string }) {
  return <div className={styles.loading} role="status" aria-live="polite">
    <span className={styles.mark} aria-hidden="true" />
    <span className={styles.text}><small>CASE 001 · 사건 기록</small><span>{message}</span></span>
  </div>
}
