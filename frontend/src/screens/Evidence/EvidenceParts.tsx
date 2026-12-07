import { lazy, Suspense, useState } from 'react'
import type { EvidenceDetail } from '../../api/types'
import { evidencePhoto } from '../../data/evidenceImages'
import { npcName } from '../../data/characters'
import { evidenceName, useGameStore } from '../../store/gameStore'
import styles from './Evidence.module.css'


// 확대 뷰어는 사진을 눌렀을 때만 불러온다
const ImageViewer = lazy(() => import('../../components/ImageViewer'))

// 증거 상세·나란히 보기 공용 부품 (증거 화면, 면담 화면 증거 고르기 창에서 함께 쓴다)

const ROUTE_LABEL: Record<NonNullable<EvidenceDetail['acquiredBy']>, string> = {
  question: '질문으로 확보',
  present: '증거 제시로 확보',
  initial: '현장에서 확보',
}
export const routeLabel = (d: EvidenceDetail) => (d.acquiredBy ? ROUTE_LABEL[d.acquiredBy] : '획득 경로 기록 없음')

/** 획득 경로·보유 인물 요약 칩 (상세·비교 공용) */
export function EvidenceChips({ detail }: { detail: EvidenceDetail }) {
  return (
    <p className={styles.chips} aria-label="증거 요약">
      <span>{routeLabel(detail)}</span>
      <span>보유 · {npcName(detail.holderId)}</span>
    </p>
  )
}

/** 증거 사진 (상세·비교 공용). 이미지가 없거나 못 불러오면 숨긴다 */
export function EvidencePhotoFigure({ sessionId, id }: { sessionId?: string; id: string }) {
  const hasPrivatePhoto = useGameStore(
    (s) => s.session?.sessionId === sessionId
      ? s.evidence[id]?.hasPrivatePhoto
      : false,
  )
  const ph = evidencePhoto(sessionId, id, hasPrivatePhoto)
  const [failedSrc, setFailedSrc] = useState<string>()
  const [zoom, setZoom] = useState(false)
  if (!ph) return null
  if (failedSrc === ph.src) return <p className={styles.empty}>사진을 불러올 수 없습니다. 아래 증거 기록을 확인해 주세요.</p>
  return (
    <figure className={styles.prop}>
      <button type="button" className={styles.zoomable} onClick={() => setZoom(true)} aria-label="사진 크게 보기">
        <img src={ph.src} alt="" draggable={false} onError={() => setFailedSrc(ph.src)} />
      </button>
      <figcaption>{ph.caption} · 누르면 크게 봅니다</figcaption>
      {zoom && <Suspense fallback={null}><ImageViewer src={ph.src} onClose={() => setZoom(false)} /></Suspense>}
    </figure>
  )
}

/** 나란히 보기: 증거 최대 2개를 좌우로(좁으면 위아래로). 차이 강조·자동 메모 없음 */
export function EvidenceCompare({ ids }: { ids: string[] }) {
  const cache = useGameStore((s) => s.evidence)
  const failed = useGameStore((s) => s.evidenceFailed)
  const session = useGameStore((s) => s.session)
  const sessionId = session?.sessionId
  return (
    <div className={styles.compare}>
      {ids.map((id) => {
        const d = cache[id]
        return d ? (
          <article key={id} className={`${styles.paper} ${styles.paperCompact}`}>
            <span className={styles.stamp}>{d.id}</span>
            <h2 className="serif">{d.title}</h2>
            <EvidenceChips detail={d} />
            <EvidencePhotoFigure sessionId={sessionId} id={d.id} />
            {(d.documents ?? []).length > 1 ? (
              d.documents!.map((doc) => (
                <section key={doc.id} className={styles.docBlock}>
                  <h3>{doc.label} · {doc.title}</h3>
                  <p className={styles.body}>{doc.body}</p>
                </section>
              ))
            ) : (
              <p className={styles.body}>{d.documents?.[0]?.body ?? d.body ?? '증거 원문은 아직 서버에서 제공되지 않았습니다.'}</p>
            )}
          </article>
        ) : (
          <p key={id} className={styles.empty}>{failed[id] ? `「${evidenceName(id, cache, session)}」의 상세 기록은 아직 불러올 수 없습니다.` : '불러오는 중…'}</p>
        )
      })}
    </div>
  )
}
