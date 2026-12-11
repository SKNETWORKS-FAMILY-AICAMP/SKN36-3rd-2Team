import { lazy, Suspense, useEffect, useState } from 'react'
import { getTimeline } from '../../api/timelineApi'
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
  consent: '당사자 동의 및 안전 검증 후 확보',
}
export const routeLabel = (d: EvidenceDetail) => (d.acquiredBy ? ROUTE_LABEL[d.acquiredBy] : '획득 경로 기록 없음')

// 증거별 처음 확보한 챕터. 타임라인 항목(sourceIds·chapterId)에서 구한다.
// 세션·revision마다 한 번만 불러온다(상세·비교 칩이 함께 쓴다)
let foundCache: { key: string; map: Promise<Record<string, string>> } | null = null
function loadFoundChapters(sessionId: string, revision: number) {
  const key = `${sessionId}:${revision}`
  if (foundCache?.key !== key) {
    const map = getTimeline(sessionId)
      .then((t) => {
        const out: Record<string, string> = {}
        for (const it of t?.items ?? []) {
          if (!it.chapterId) continue
          for (const id of it.sourceIds ?? []) {
            // 더 이른 챕터를 남긴다
            if (!out[id] || it.chapterId < out[id]) out[id] = it.chapterId
          }
        }
        return out
      })
      .catch(() => ({} as Record<string, string>))
    foundCache = { key, map }
  }
  return foundCache.map
}

function useFoundChapter(id: string) {
  const sessionId = useGameStore((s) => s.session?.sessionId)
  const revision = useGameStore((s) => s.session?.revision ?? 0)
  const [ch, setCh] = useState<string>()
  useEffect(() => {
    if (!sessionId) return
    let alive = true
    void loadFoundChapters(sessionId, revision).then((m) => { if (alive) setCh(m[id]) })
    return () => { alive = false }
  }, [sessionId, revision, id])
  return ch
}

/** 획득 경로·확보 시점·보유 인물 요약 칩 (상세·비교 공용) */
export function EvidenceChips({ detail }: { detail: EvidenceDetail }) {
  const foundCh = useFoundChapter(detail.id)
  // 보유 인물이 아직 면담 해금 전이면 표시(서버가 준 해금 목록만 사용)
  const holderOpen = useGameStore((s) => s.session?.unlockedNpcs.includes(detail.holderId) ?? false)
  return (
    <p className={styles.chips} aria-label="증거 요약">
      <span>{routeLabel(detail)}</span>
      {foundCh && <span>확보 · {foundCh}</span>}
      <span>보유 · {npcName(detail.holderId)}{holderOpen ? '' : ' (아직 면담 불가)'}</span>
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

/** Plain text plus paired **bold** markers; React escapes every text node. */
export function EvidenceBody({
  body,
  evidenceId,
}: {
  body: string
  evidenceId?: string
}) {
  // E19 display only: preserve the server's spoiler redaction.
  // Never modify the stored evidence or grounding source.
  const displayBody: string = evidenceId === 'E19'
    ? body
        .split('[비공개 참조]과 같은 서식')
        .join('아직 확보하지 않은 다른 기록과 같은 서식')
    : body

  return <p className={styles.body}>{displayBody.split(/(\*\*[^*\r\n]+\*\*)/g).map((part, i) =>
    part.startsWith('**') && part.endsWith('**') && part.length > 4
      ? <strong key={i}>{part.slice(2, -2)}</strong>
      : part
  )}</p>
}

/** 나란히 보기: 증거 최대 3개를 화면 너비에 맞게 표시 */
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
                  <EvidenceBody body={doc.body} evidenceId={d.id} />
                </section>
              ))
            ) : (
              <EvidenceBody
                body={d.documents?.[0]?.body ?? d.body ?? '증거 원문은 아직 서버에서 제공되지 않았습니다.'}
                evidenceId={d.id}
              />
            )}
          </article>
        ) : (
          <p key={id} className={styles.empty}>{failed[id] ? `「${evidenceName(id, cache, session)}」의 상세 기록은 아직 불러올 수 없습니다.` : '불러오는 중…'}</p>
        )
      })}
    </div>
  )
}
