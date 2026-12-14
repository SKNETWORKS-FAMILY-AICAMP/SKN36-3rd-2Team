
import { useEffect, useMemo, useRef, useState } from 'react'
import { BookOpen, ExternalLink, AlertTriangle } from 'lucide-react'
import { Navigate, useNavigate } from 'react-router-dom'
import {
  motion,
  useReducedMotion,
} from 'framer-motion'

import { defaultScene } from '../../data/endingScenes'
import { ENDINGS, endingKeyOf, recordEnding, saveEndingScene } from '../../data/endings'
import { evidenceSlots } from '../../data/publicData'
import CharacterPortrait from '../../components/CharacterPortrait'
import VisualNovelDialogue from '../../components/VisualNovelDialogue'
import LoadingStatus from '../../components/LoadingStatus'
import GameSettingsButton from '../../components/GameSettingsButton'
import StoryHistory from '../../components/StoryHistory'
import Relations from '../Relations/Relations'
import { npcName } from '../../data/characters'
import {
  useGameStore,
  type FinalRecord,
} from '../../store/gameStore'
import {
  NOTE_SECTIONS,
  useNoteStore,
} from '../../store/noteStore'
import { api } from '../../api/client'
import { ApiHttpError, endingImageUrl } from '../../api/httpApi'
import { isExpandedSession, type EvidenceDetail, type SessionState } from '../../api/types'
import styles from './Final.module.css'

// ============================================================
// Issue #59 — Cinematic Ending
// ============================================================

const ENDING_PROGRESS_KEY = 'serin-ending-progress-v1'

const WALKTHROUGH_URL =
  'https://docs.google.com/document/d/17ZmSHipxS7KxgFLaUiPFmyyd489zPWC0/edit?usp=sharing'

const RESULT_LABEL = {
  FULL: '사건 해결',
  ESTIMATED: '추정 성립',
  WRONG: '수사 실패',
  NOT_ENOUGH_EVIDENCE: '증거 부족',
} as const

interface EndingScene {
  chapter: string
  title: string
  lines: string[]
}

// ============================================================
// 진행 상태 저장
// ============================================================


function deepEndingBackground(chapter: string): string {
  const backgrounds = [
    ['FINAL CHAPTER', 'bg_office.webp'],
    ['RECORD 01', 'bg_records.webp'],
    ['RECORD 02', 'bg_counsel.webp'],
    ['RECORD 03', 'bg_corridor.webp'],
    ['FINAL', 'bg_meeting.webp'],
    ['VERDICT', 'bg_desk.webp'],
    ['THE TRUTH', 'bg_stairs.webp'],
    ['EPILOGUE', 'bg_albumroom.webp'],
  ] as const

  const filename =
    backgrounds.find(([prefix]) => chapter.startsWith(prefix))?.[1]
    ?? 'bg_corridor.webp'

  return `${import.meta.env.BASE_URL}assets/backgrounds/${filename}`
}

// FULL and ESTIMATED use public, scene-specific backgrounds.
// Protected ending assets remain controlled by the server.
function alternateEndingBackground(
  kind: 'FULL' | 'ESTIMATED',
  chapter: string,
): string {
  const full = [
    ['FINAL CHAPTER', 'bg_office_optimized.webp'],
    ['RECORD 01', 'bg_records.webp'],
    ['RECORD 02', 'bg_counsel.webp'],
    ['RECORD 03', 'bg_security.webp'],
    ['FINAL', 'bg_meeting.webp'],
    ['VERDICT', 'bg_desk.webp'],
    ['THE TRUTH', 'bg_stairs.webp'],
    ['EPILOGUE', 'bg_albumroom.webp'],
  ] as const

  const estimated = [
    ['FINAL CHAPTER', 'bg_meeting.webp'],
    ['RECORD 01', 'bg_records.webp'],
    ['RECORD 02', 'bg_admin.webp'],
    ['RECORD 03', 'bg_corridor.webp'],
    ['VERDICT', 'bg_desk.webp'],
    ['EPILOGUE', 'bg_albumroom.webp'],
    ['FINAL', 'bg_meeting.webp'],
  ] as const

  const backgrounds = kind === 'FULL' ? full : estimated

  const filename = chapter === 'EPILOGUE'
    ? kind === 'FULL'
      ? 'bg_lobby_optimized.webp'
      : 'bg_backdoor.webp'
    : backgrounds.find(([prefix]) =>
        chapter.startsWith(prefix)
      )?.[1] ?? 'bg_corridor.webp'

  return `${import.meta.env.BASE_URL}assets/backgrounds/${filename}`
}

function loadEndingStep(
  sessionId: string,
  max: number,
): number {
  if (!sessionId) return 0

  try {
    const raw = localStorage.getItem(ENDING_PROGRESS_KEY)
    if (!raw) return 0

    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return 0

    const value = parsed as {
      sessionId?: unknown
      step?: unknown
    }

    if (
      value.sessionId !== sessionId ||
      typeof value.step !== 'number' ||
      !Number.isFinite(value.step)
    ) {
      return 0
    }

    return Math.max(
      0,
      Math.min(Math.trunc(value.step), max),
    )
  } catch {
    return 0
  }
}

function saveEndingStep(
  sessionId: string,
  step: number,
): void {
  if (!sessionId) return

  try {
    localStorage.setItem(
      ENDING_PROGRESS_KEY,
      JSON.stringify({ sessionId, step }),
    )
  } catch {
    // 저장 실패 시에도 화면 진행은 유지합니다.
  }
}

// ============================================================
// 엔딩 스토리 구성
// ============================================================

function buildEndingScenes(
  final: FinalRecord,
  evidence: Record<string, EvidenceDetail>,
): EndingScene[] {
  const { response, suspectId, evidenceIds } = final
  const serverDialogue = response.scene?.filter((line) => line.text.trim())
  if (serverDialogue?.length) {
    return [{
      chapter: 'FINAL · 사건 종료',
      title: response.ending?.title ?? ENDINGS.find((item) => item.key === endingKeyOf(response))?.label ?? '최종 기록',
      lines: serverDialogue.map((line) => line.speaker === 'narration' ? line.text : `${npcName(line.speaker)}: ${line.text}`),
    }]
  }

  const suspectName = suspectId
    ? npcName(suspectId)
    : '지목 기록이 남아 있지 않은 인물'

  // 실제 플레이어가 지목할 때 기록한 증거만 사용합니다.
  const evidenceNames = evidenceIds.map(
    (id) =>
      final.evidenceTitles?.[id] ??
      evidence[id]?.title ??
      id,
  )

  const firstEvidence = evidenceNames.slice(0, 3)
  const remainingEvidence = evidenceNames.slice(3)

  if (response.result === 'NOT_ENOUGH_EVIDENCE') {
    return [{ chapter: 'FINAL · 수사 종료', title: '남겨진 단서', lines: defaultScene('NO_EVIDENCE', suspectId).map(line => line.text) }]
  }
  const scenes: EndingScene[] = [
    {
      chapter: 'FINAL CHAPTER · 마지막 지목',
      title: '그 이름을 입 밖으로 꺼냈다',
      lines: [
        '긴 조사가 끝을 향해 가고 있었다.',
        '서로 다른 진술, 설명되지 않은 흔적, 그리고 수차례 되짚어 본 그날 밤의 기록.',
        `당신이 마지막으로 지목한 사람은 ${suspectName}.`,
        '이제 남은 것은 그 선택에 대한 대답이었다.',
      ],
    },
    {
      chapter: 'RECORD 01 · 남겨진 것들',
      title: '기록은 사라지지 않는다',
      lines: [
        '처음에는 모든 것이 서로 관계없는 조각처럼 보였다.',
        '그러나 조사를 이어갈수록 작은 단서들이 하나씩 기록에 남았다.',
        firstEvidence.length > 0
          ? firstEvidence.join(' · ')
          : '확보한 단서들은 사건 기록에 남아 있다.',
        '각각의 기록은 그날 밤을 다시 바라보게 만들었다.',
      ],
    },
    {
      chapter: 'RECORD 02 · 서로 다른 진술',
      title: '같은 밤, 다른 이야기',
      lines: [
        '같은 장소에 있었던 사람들도 서로 다른 말을 했다.',
        '어떤 진술은 기록과 맞아떨어졌고, 어떤 진술은 새로운 질문을 남겼다.',
        remainingEvidence.length > 0
          ? `당신이 함께 검토한 나머지 기록: ${remainingEvidence.join(' · ')}.`
          : '당신은 확보한 기록과 관계자들의 진술을 다시 떠올렸다.',
        '이제 그 이야기들을 하나의 결론으로 연결해야 했다.',
      ],
    },
    {
      chapter: 'RECORD 03 · 침묵',
      title: '마지막 질문',
      lines: [
        '당신의 지목이 끝나자 잠시 침묵이 흘렀다.',
        '오래된 학교의 복도에는 아무런 대답도 돌아오지 않았다.',
        '결정적인 것은 가장 큰 목소리가 아니었다.',
        '끝까지 확인할 수 있었던 사실들이었다.',
      ],
    },
  ]

  // 실제 판정은 서버가 제공한 결과만 사용합니다.
  if (response.result === 'FULL') {
    scenes.push({
      chapter: 'FINAL · 진실 앞에서',
      title: '마지막 대화',
      lines: [
        '박도현: 기록을 다시 확인했습니다. 이제 결론을 내릴 때가 됐군요.',
        '정유라: 모두가 같은 이야기를 한 건 아니었죠.',
        `${suspectName}: ……`,
        '윤태식: 더는 미룰 수 없습니다. 사실대로 기록해야 합니다.',
        '그 말을 끝으로, 사람들은 한동안 침묵했다.',
      ],
    })

    scenes.push({
      chapter: 'VERDICT · 사건 해결',
      title: '하나의 결론에 도달했다',
      lines: [
        '당신의 지목은 확인된 사건 기록과 일치했다.',
        '오래도록 엇갈렸던 이야기들은 마침내 하나의 결론으로 이어졌다.',
        '이제 사건의 진실을 기록할 차례였다.',
      ],
    })

    // 성공 판정 + 서버가 제공한 진실만 공개합니다.
    if (response.truth) {
      scenes.push({
        chapter: 'THE TRUTH · 사건의 진실',
        title: '그날 밤에 일어난 일',
        lines: [
          `범인으로 확인된 인물은 ${npcName(response.truth.perpetratorId)}.`,
          `범행 동기: ${response.truth.motive}`,
          `사망 원인: ${response.truth.causeOfDeath}`,
          `범행 수법: ${response.truth.crimeMethod}`,
        ],
      })
    } else {
      scenes.push({
        chapter: 'THE TRUTH · 최종 기록',
        title: '확인된 결론',
        lines: [
          '사건 해결은 확인되었다.',
          '세부 사건 기록은 서버에서 제공된 최종 결과를 기준으로 확인할 수 있다.',
        ],
      })
    }

    scenes.push({
      chapter: 'EPILOGUE · 마지막 기록',
      title: '끝나지 않을 것 같던 밤',
      lines: [
        '사건의 진실에 도달했다고 해서, 그날의 시간이 되돌아오는 것은 아니다.',
        '누군가의 마지막 순간은 이제 하나의 사건 기록으로 남게 되었다.',
        response.endingKind === 'DEEP'
          ? '당신은 표면에 드러난 사실을 넘어, 사건의 더 깊은 기록까지 확인했다.'
          : '당신이 확인한 사실들은 더 이상 추측만으로 남아 있지 않았다.',
        '사건 파일을 덮기 전, 마지막 기록을 확인하자.',
      ],
    })
  } else if (response.result === 'ESTIMATED') {
    scenes.push(
      {
        chapter: 'VERDICT · 추정 성립',
        title: '가능성은 남아 있었다',
        lines: [
          '당신의 추리는 하나의 가능성을 보여주었다.',
          '그러나 모든 의문에 답할 만큼 충분한 결론에 이르지는 못했다.',
          '확인된 사실과 아직 확인되지 않은 가설은 구분해야 했다.',
        ],
      },
      {
        chapter: 'EPILOGUE · 남겨진 질문',
        title: '확인되지 않은 진실',
        lines: [
          '기록은 남아 있지만 모든 문장이 해답이 되는 것은 아니었다.',
          '당신의 추리는 사건의 일부를 설명했으나, 남겨진 질문까지 지우지는 못했다.',
          '이번 조사의 마지막 기록을 확인하자.',
        ],
      },
    )
  } else {
    scenes.push({
      chapter: 'FINAL · 미해결',
      title: '대답하지 못한 밤',
      lines: [
        '장현우: 그러면 사건은 어떻게 되는 겁니까?',
        '정유라: 아직 설명할 수 없는 일이 너무 많아요.',
        '윤태식: 기록은 그대로 남겨 두겠습니다.',
        '누구도 마지막 질문에 대답하지 못했다.',
      ],
    })

    scenes.push(
      {
        chapter: 'VERDICT · 지목 실패',
        title: '대답은 돌아오지 않았다',
        lines: [
          '당신이 내린 결론은 사건을 해결하기에 충분하지 않았다.',
          '기록된 사실과 마지막 지목 사이에는 여전히 설명되지 않은 부분이 남아 있었다.',
          '그날 밤의 진실은 이번 조사에서 완전히 밝혀지지 않았다.',
        ],
      },
      {
        chapter: 'EPILOGUE · 미해결 기록',
        title: '기록은 이곳에 남는다',
        lines: [
          '끝까지 답하지 못한 질문들이 있었다.',
          '하지만 당신이 확인한 기록이 사라지는 것은 아니다.',
          '사건은 미해결 기록으로 남았고, 마지막 조사 결과가 정리되었다.',
        ],
      },
    )
  }

  const dialogue = defaultScene(endingKeyOf(response), suspectId || '관계자').filter(line => !line.card)
  if (dialogue?.length) {
    scenes.push({ chapter: 'EPILOGUE', title: '마지막 증언', lines: dialogue.map(line =>
      line.speaker === 'narration' ? line.text : (npcName(line.speaker) || line.speaker) + ': ' + line.text) })
  }
  return scenes
}

// 서버 초기 지목 기회(3회)와 종료 응답의 남은 기회를 사용합니다.
// 알 수 없는 값은 추정하지 않습니다.
function usedAttempts(left: number): number | null {
  return Number.isInteger(left) && left >= 0 && left <= 3 ? 3 - left : null
}

function getReportStats(state: SessionState | null, remainingAttempts: number) {
  const foundIds = state ? [...new Set(state.foundEvidence)] : null
  const total = state?.evidenceTotal
  const knownTotal = typeof total === 'number' && Number.isInteger(total) && total > 0 && total <= 99 ? total : null
  const collection = state?.collection
  const percent = collection && Number.isFinite(collection.score) && Number.isFinite(collection.total) && collection.total > 0
    ? Math.round(collection.score / collection.total * 100) : null
  const missedIds = foundIds && knownTotal ? evidenceSlots(knownTotal).filter((id) => !foundIds.includes(id)) : null
  const attempts = usedAttempts(state?.attemptsLeft ?? remainingAttempts)

  return { foundIds, knownTotal, collection, percent, missedIds, attempts }
}

// ============================================================
// Final
// ============================================================

export default function Final() {
  const navigate = useNavigate()
  const walkthroughDialogRef = useRef<HTMLDialogElement>(null)
  const reduceMotion = useReducedMotion()

  const final = useGameStore((s) => s.final)
  const session = useGameStore((s) => s.session)
  const starting = useGameStore((s) => s.starting)
  const ensure = useGameStore((s) => s.ensureSession)
  const recoverEnding = useGameStore((s) => s.recoverEnding)
  const refresh = useGameStore((s) => s.refresh)
  const endingError = useGameStore((s) => s.endingError)
  const evidence = useGameStore((s) => s.evidence)
  const reset = useGameStore((s) => s.resetGame)

  const notes = useNoteStore((s) => s.notes)

  const [loadError, setLoadError] = useState<string | null>(null)
  const [reportRefreshing, setReportRefreshing] = useState(false)
  const [reportError, setReportError] = useState(false)
  const [step, setStep] = useState(0)
  const [restoredSession, setRestoredSession] = useState<string | null>(null)
  // 서버에서 제공하는 엔딩 이미지와 개별 로딩 상태를 관리합니다.
  const [gallery, setGallery] = useState<{ sessionId: string; urls: string[]; status: 'loading' | 'ready' | 'error' } | null>(null)
  const [imageIdx, setImageIdx] = useState(0)
  const [imageRetry, setImageRetry] = useState(0)
  const [failedImages, setFailedImages] = useState<string[]>([])
  const [sceneImageStatus, setSceneImageStatus] = useState<'idle' | 'loading' | 'ready' | 'error'>('idle')

  useEffect(() => {
    void ensure().catch((error: unknown) => {
      setLoadError(
        error instanceof Error
          ? error.message
          : '세션 조회에 실패했습니다.',
      )
    })
  }, [ensure])

  const scenes = useMemo(
    () => (final ? buildEndingScenes(final, evidence) : []),
    [final, evidence],
  )

  const sessionId =
    final?.sessionId ?? session?.sessionId ?? ''

  const finishedSession = session && session.sessionId === sessionId && session.phase === 'FINISHED' ? session : null
  const protectedMedia = Boolean(finishedSession && isExpandedSession(finishedSession))
  // Only finished, expanded sessions request server-owned ending media.
  const sceneKind = final ? endingKeyOf(final.response) : null
  const isDeepStory = sceneKind === 'DEEP'
  const currentChapter = scenes[step]?.chapter ?? ''

  const useProtectedDeepScene = isDeepStory && (
    scenes.length === 1 ||
    (step === scenes.length - 1 &&
      currentChapter.startsWith('EPILOGUE'))
  )

  const protectedSceneUrl = !protectedMedia ? ''
    : sceneKind === 'NO_EVIDENCE'
      ? endingImageUrl(sessionId, 'scene')
    : sceneKind === 'UNSOLVED' || useProtectedDeepScene
      ? endingImageUrl(sessionId, 'images/1')
    : ''

  const sceneFallbackUrl =
    `${import.meta.env.BASE_URL}assets/backgrounds/bg_corridor.webp`

  const mappedBackground = isDeepStory
    ? deepEndingBackground(currentChapter)
    : sceneKind === 'FULL' || sceneKind === 'ESTIMATED'
      ? alternateEndingBackground(sceneKind, currentChapter)
      : sceneFallbackUrl

  const sceneUrl = !protectedMedia || !final ? ''
    : [
        protectedSceneUrl,
        mappedBackground,
        sceneFallbackUrl,
      ].find(url => url && !failedImages.includes(url)) ?? ''

  const protectedSceneUnavailable = Boolean(protectedSceneUrl && failedImages.includes(protectedSceneUrl))

  useEffect(() => {
    setSceneImageStatus(sceneUrl ? 'loading' : 'idle')
  }, [sceneUrl])

  // 같은 세션은 엔딩 진행 위치를 복원합니다.
  useEffect(() => {
    if (!final) return

    setStep(loadEndingStep(sessionId, scenes.length))
    setRestoredSession(sessionId)
  }, [final?.sessionId, sessionId, scenes.length])

  // 보호된 이미지 URL은 종료된 세션에서만 요청합니다.
  const onResult = !!final && (!finishedSession || !!final.response.ending) && restoredSession === sessionId && step >= scenes.length
  const canLoadGallery = onResult && protectedMedia
  useEffect(() => {
    if (!canLoadGallery) return
    let alive = true
    setGallery({ sessionId, urls: [], status: 'loading' })
    setImageIdx(0)
    setFailedImages([])
    api.getEndingImages(sessionId).then(
      (urls) => { if (alive) setGallery({ sessionId, urls, status: 'ready' }) },
      // 404 = 이 엔딩은 장면 이미지가 없음. 오류가 아니라 빈 목록으로 본다(다시 불러와도 같은 답)
      (error) => { if (alive) setGallery({ sessionId, urls: [], status: error instanceof ApiHttpError && error.status === 404 ? 'ready' : 'error' }) },
    )
    return () => { alive = false }
  }, [canLoadGallery, sessionId, imageRetry])

  const endingImages = gallery?.sessionId === sessionId ? gallery.urls : []
  const currentImage = endingImages[imageIdx]

  useEffect(() => {
    if (!final || (finishedSession && !final.response.ending) || restoredSession !== sessionId || step < scenes.length) return
    const key = endingKeyOf(final.response)
    const fallback = defaultScene(key, final.suspectId || '관계자', protectedMedia ? sessionId : undefined)
    const dialogue = final.response.scene?.filter((line) => line.text.trim())
    saveEndingScene(key, dialogue?.length
      ? [...dialogue.map(({ speaker, text }) => ({ speaker, text })), ...fallback.filter((line) => line.card)]
      : fallback)
    recordEnding(key)
  }, [final, restoredSession, sessionId, step, scenes, protectedMedia, finishedSession])

  const updateStep = (value: number) => {
    const next = Math.max(
      0,
      Math.min(value, scenes.length),
    )

    setStep(next)
    saveEndingStep(sessionId, next)
  }

  const replayStory = () => {
    try {
      scenes.forEach((_, index) => localStorage.removeItem(`serin-novel-ending-${sessionId}-${index}`))
    } catch {
      // 저장소를 사용할 수 없어도 재생합니다.
    }
    updateStep(0)
  }

  const goHome = () => {
    try {
      localStorage.removeItem(ENDING_PROGRESS_KEY)
      scenes.forEach((_, index) => localStorage.removeItem(`serin-novel-ending-${sessionId}-${index}`))
    } catch {
      // 초기화는 계속 진행합니다.
    }

    reset()
    navigate('/')
  }

  // ==========================================================
  // 서버 엔딩 복구
  // ==========================================================

  if (!final || (finishedSession && !final.response.ending)) {
    if (session?.phase === 'FINISHED') {
      return (
        <div className={styles.page}>
          <main className={styles.wrap}>
            <p className={styles.kicker}>
              CASE 001 · 사건 종료
            </p>
            <h1 className="serif">엔딩 확인</h1>
            {endingError ? <p className={styles.ending} role="alert">{endingError}</p>
              : <LoadingStatus message="서버에서 엔딩 정보를 불러오는 중입니다." />}
            <button
              type="button"
              className="btn"
              onClick={() => void recoverEnding(session)}
            >
              엔딩 다시 불러오기
            </button>
          </main>
        </div>
      )
    }

    if (!session || starting || loadError) {
      return (
        <div className={styles.page}>
          <main className={styles.wrap}>
            {loadError ? <p className={styles.ending} role="alert">{loadError}</p>
              : <LoadingStatus message="게임 기록을 확인하는 중입니다." />}

            {loadError && (
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setLoadError(null)

                  void ensure().catch((error: unknown) => {
                    setLoadError(
                      error instanceof Error
                        ? error.message
                        : '세션 조회 실패',
                    )
                  })
                }}
              >
                다시 시도
              </button>
            )}
          </main>
        </div>
      )
    }

    return <Navigate to="/accuse" replace />
  }

  // 진행 위치 복원 전 결과를 표시하지 않습니다.
  if (restoredSession !== sessionId) {
    return (
      <div className={styles.page}>
        <main className={styles.wrap}>
          <LoadingStatus message="마지막 기록을 준비하고 있습니다." />
        </main>
      </div>
    )
  }

  const { response, suspectId, evidenceIds } = final
  const finishedStory = step >= scenes.length
  const key = endingKeyOf(response)
  const endingLabel = ENDINGS.find((item) => item.key === key)?.label ?? RESULT_LABEL[response.result]
  const { foundIds, knownTotal, collection, percent, missedIds, attempts } =
    getReportStats(finishedSession, response.attemptsLeft)

  const ending = response.ending ?? {
    title: endingLabel,
    text: ENDINGS.find((item) => item.key === key)?.summary ?? '수사가 마무리되었습니다.',
  }

  // ==========================================================
  // 엔딩 스토리
  // ==========================================================

  if (!finishedStory) {
    const scene = scenes[step]

    return (
      <div className={[
          styles.page,
          styles.cinematicPage,
          isDeepStory ? styles.deepStory : '',
        ].filter(Boolean).join(' ')}>
        <div className={styles.cinematicBackdrop} aria-hidden="true" />
        {sceneUrl && !failedImages.includes(sceneUrl) && (
          <img key={sceneUrl} className={styles.cinematicImage} src={sceneUrl} alt="" onLoad={() => setSceneImageStatus('ready')} onError={() => { setSceneImageStatus('error'); setFailedImages((old) => [...old, sceneUrl]) }} />
        )}
        {sceneImageStatus === 'loading' && <p className={styles.cinematicMediaNotice} role="status">엔딩 장면을 불러오는 중입니다.</p>}
        {protectedSceneUnavailable && <p className={styles.cinematicMediaNotice} role="status">
          승인된 엔딩 장면을 불러오지 못해 공개 배경으로 표시합니다.
          <button type="button" className="btn" onClick={() => {
            setFailedImages((old) => old.filter((url) => url !== protectedSceneUrl))
            setSceneImageStatus('loading')
          }}>이미지 다시 시도</button>
        </p>}

        <GameSettingsButton className={styles.cinematicSettings} />
        <main className={styles.cinematicMain}>
          <VisualNovelDialogue
            key={`ending-novel-${sessionId}-${step}`}
            cinematic
            endingLayout
            storageKey={`serin-novel-ending-${sessionId}-${step}`}
            chapter={scene.chapter}
            title={scene.title}
            lines={scene.lines}
            progress={`${String(step + 1).padStart(2, '0')} / ${String(scenes.length).padStart(2, '0')}`}
            onNext={() => updateStep(step + 1)}
            onSkip={() => updateStep(scenes.length)}
            nextLabel={
              step === scenes.length - 1
                ? '최종 기록 확인'
                : '다음 장면'
            }
          />
        </main>
      </div>
    )
  }

  // ==========================================================
  // 기존 최종 결과 화면
  // ==========================================================

  // Render the protected gallery once; DEEP shows it before the report.
  // Unified result hero. Prefer server-authorized gallery images.
  const resultBackgroundName =
    key === 'DEEP' ? 'bg_desk.webp'
    : response.result === 'FULL' ? 'bg_albumroom.webp'
    : response.result === 'ESTIMATED' ? 'bg_records.webp'
    : 'bg_corridor.webp'

  const resultFallbackUrl =
    `${import.meta.env.BASE_URL}assets/backgrounds/${resultBackgroundName}`

  const authorizedScene =
    protectedMedia && (key === 'NO_EVIDENCE' || key === 'UNSOLVED')
      ? protectedSceneUrl
      : ''

  const resultHeroUrl = [
    currentImage,
    authorizedScene,
    resultFallbackUrl,
    sceneFallbackUrl,
  ].find(url => url && !failedImages.includes(url)) ?? ''

  const resultGallery = (
    <>
      <figure className={`${styles.endingArt} ${styles.deepHero}`}>
        {resultHeroUrl ? (
          <img
            key={resultHeroUrl}
            src={resultHeroUrl}
            alt="최종 엔딩 장면"
            onError={() => setFailedImages(old =>
              old.includes(resultHeroUrl)
                ? old
                : [...old, resultHeroUrl]
            )}
          />
        ) : (
          <div
            className={styles.endingHeroPlaceholder}
            aria-hidden="true"
          />
        )}

        {endingImages.length > 1 && (
          <figcaption className={styles.galleryControls}>
            <button
              type="button"
              className="btn"
              disabled={imageIdx === 0}
              onClick={() => setImageIdx(i => Math.max(0, i - 1))}
            >
              이전 장면
            </button>

            <span>{imageIdx + 1} / {endingImages.length}</span>

            <button
              type="button"
              className="btn"
              disabled={imageIdx >= endingImages.length - 1}
              onClick={() => setImageIdx(i =>
                Math.min(endingImages.length - 1, i + 1)
              )}
            >
              다음 장면
            </button>
          </figcaption>
        )}
      </figure>

      {gallery?.sessionId === sessionId &&
        gallery.status === 'loading' && (
          <p role="status" className={styles.endingGalleryNotice}>
            엔딩 이미지를 불러오는 중입니다.
          </p>
      )}

      {gallery?.sessionId === sessionId &&
        gallery.status === 'error' && (
          <p role="status" className={styles.endingGalleryNotice}>
            엔딩 이미지를 불러오지 못했습니다.
            <button
              type="button"
              className="btn"
              onClick={() => setImageRetry(n => n + 1)}
            >
              다시 불러오기
            </button>
          </p>
      )}

      {((currentImage && failedImages.includes(currentImage)) ||
        (authorizedScene && failedImages.includes(authorizedScene)) ||
        !resultHeroUrl) && (
          <p role="status" className={styles.endingGalleryNotice}>
            엔딩 장면을 불러오지 못했습니다.
            <button
              type="button"
              className="btn"
              onClick={() => setFailedImages([])}
            >
              다시 불러오기
            </button>
          </p>
      )}
    </>
  )

  const resultHeading = (
    <>
      <div className={styles.reportTop}>
          <p className={styles.kicker}>CASE 001 · 마지막 기록: 졸업하지 못한 밤</p>
          <GameSettingsButton />
        </div>

        <header className={styles.resultHeader}>
          {/* 같은 이름이 판정·제목·본문에 반복되지 않게 한 번만 */}
          <p className={styles.verdict}>{ending.title === endingLabel ? '판정' : `판정 · ${endingLabel}`}</p>
          <h1 className="serif">{ending.title}</h1>
          {ending.text && ending.text !== ending.title && <p className={styles.ending}>{ending.text}</p>}
        </header>
    </>
  )

  return (
    <div
      className={[
        styles.page,
        styles[response.result] ?? '',
        key === 'DEEP' ? styles.DEEP : '',
        styles.endingResult,
      ].join(' ')}
    >
      <div className={`${styles.deepGallery} ${styles.deepGalleryWithImage}`}>
        <div className={styles.deepHeading}>
          {resultHeading}
        </div>
        {resultGallery}
      </div>
      <motion.main
        className={styles.wrap}
        initial={reduceMotion ? false : { opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: reduceMotion ? 0 : 0.8 }}
      >


        <section className={styles.caseReport} aria-label="최종 사건 보고서">
          <header>
            <p className={styles.reportKicker}>CASE 001 · FINAL REPORT</p>
            <h2 className="serif">최종 사건 보고서</h2>
            <p>종료된 수사의 결과와 실제 확보한 자료를 정리합니다.</p>
          </header>
          <dl className={styles.reportStats}>
            <div><dt>수사 결과</dt><dd>{endingLabel}</dd></div>
            <div><dt>증거 확보 개수</dt><dd>{foundIds ? `${foundIds.length}개${knownTotal ? ` / ${knownTotal}개` : ''}` : '확인할 수 없음'}</dd></div>
            <div><dt>점수 기반 수집률</dt><dd>{percent !== null && collection ? `${percent}% (${collection.score}/${collection.total}점)` : '확인할 수 없음'}</dd></div>
            <div><dt>지목 횟수</dt><dd>{attempts !== null ? `${attempts}회` : '확인할 수 없음'}</dd></div>
          </dl>
          {!finishedSession && <div className={styles.reportNote}>
            <p>{reportError ? '수사 기록을 다시 확인하지 못했습니다.' : '종료된 서버 수사 기록을 아직 확인하지 못했습니다.'}</p>
            <button type="button" className="btn" disabled={reportRefreshing} onClick={async () => {
              setReportRefreshing(true); setReportError(false)
              try { await refresh() } catch { setReportError(true) } finally { setReportRefreshing(false) }
            }}>{reportRefreshing ? '확인 중…' : '수사 기록 다시 확인'}</button>
          </div>}
          <div className={styles.reportEvidence}>
            <h3>확보한 증거</h3>
            {foundIds === null ? <p>확보 목록을 확인할 수 없습니다.</p>
              : foundIds.length ? <ul>{foundIds.map((id) => <li key={id}><span>{id}</span> {finishedSession?.evidenceNames?.[id] ?? evidence[id]?.title ?? final.evidenceTitles?.[id] ?? '제목 미확인'}</li>)}</ul>
                : <p>확보한 증거가 없습니다.</p>}
            <h3>놓친 단서</h3>
            {/* 어떤 단서인지는 보여 주지 않고 개수만 */}
            <p>{missedIds === null ? '전체 증거 목록을 확인할 수 없습니다.' : missedIds.length ? `${missedIds.length}개` : '모든 단서를 확보했습니다.'}</p>
          </div>
        </section>



        {endingError && session?.phase === 'FINISHED' && (
          <div role="alert">
            <p>{endingError}</p>

            <button
              type="button"
              className="btn"
              onClick={() => void recoverEnding(session)}
            >
              엔딩 상세 다시 불러오기
            </button>
          </div>
        )}

        {/* 성공 판정 + 서버 승인 데이터일 때만 진실 공개 */}
        {response.result === 'FULL' && response.truth && (
          <section
            className={styles.truth}
            aria-label="사건의 진실"
          >
            <h2 className="serif">사건의 진실</h2>

            <dl>
              <div>
                <dt>범인</dt>
                <dd>
                  {npcName(response.truth.perpetratorId)}
                </dd>
              </div>

              <div>
                <dt>동기</dt>
                <dd>{response.truth.motive}</dd>
              </div>

              <div>
                <dt>사망 원인</dt>
                <dd>{response.truth.causeOfDeath}</dd>
              </div>

              <div>
                <dt>범행 수법</dt>
                <dd>{response.truth.crimeMethod}</dd>
              </div>
            </dl>
          </section>
        )}

        {finishedSession && (
          <section className={styles.reportRelations}
            aria-label="최종 인물 관계도">
            <Relations
              embedded
              archiveView
              onNpcSelect={() => navigate('/archive')}
              onEvidenceSelect={() => navigate('/archive')}
            />
          </section>
        )}

        <section className={styles.cols}>
          <div className={styles.accused}>
            <h2>나의 지목</h2>

            {suspectId && key !== 'NO_EVIDENCE' && (
              <CharacterPortrait
                id={suspectId}
                alt=""
                className={styles.face}
              />
            )}

            <b className="serif">
              {key === 'NO_EVIDENCE'
                ? '수사 포기로 종료되었습니다.'
                : suspectId ? npcName(suspectId) : '지목 기록을 복구하지 못했습니다.'}
            </b>

            {evidenceIds.length > 0 && key !== 'NO_EVIDENCE' && <ul aria-label="지목 시 기록한 증거">
              {evidenceIds.map((id) => (
                <li key={id}>
                  <span>{id}</span>{' '}
                  {final.evidenceTitles?.[id] ??
                    evidence[id]?.title ??
                    ''}
                </li>
              ))}
            </ul>}
          </div>

          <div className={styles.record}>
            <h2>나의 최종 추리 기록</h2>

            <p className={styles.sub}>
              직접 쓴 노트가 그대로 표시됩니다.
              판정과는 관계없습니다.
            </p>

            {NOTE_SECTIONS.map((section, index) => (
              <article key={section.key}>
                <h3>
                  <b>{index + 1}</b> {section.title}
                </h3>

                <p>
                  {notes[section.key].trim() ||
                    '작성하지 않았습니다.'}
                </p>
              </article>
            ))}
          </div>
        </section>

        <div className={styles.finalActions}>
          {sessionId && (
            <StoryHistory
              sessionId={sessionId}
              revision={finishedSession?.revision}
              readOnly
              label="사건 기록 다시 보기"
            />
          )}
          <button
            type="button"
            className="btn"
            onClick={() => navigate('/archive')}
          >
            종합 사건 아카이브
          </button>
          <button
            type="button"
            className="btn"
            onClick={replayStory}
          >
            엔딩 스토리 다시 보기
          </button>

          {finishedSession && onResult && (
            <button
              type="button"
              className={`btn ${styles.walkthroughButton}`}
              aria-haspopup="dialog"
              onClick={() => walkthroughDialogRef.current?.showModal()}
            >
              <BookOpen size={16} aria-hidden="true" />
              공략집 보기
            </button>
          )}

          <button
            type="button"
            className="btn"
            onClick={goHome}
          >
            처음으로 · 다시 플레이
          </button>
        </div>

        {finishedSession && onResult && (
          <dialog
            ref={walkthroughDialogRef}
            className={styles.walkthroughDialog}
            aria-labelledby="walkthrough-warning-title"
            aria-describedby="walkthrough-warning-description"
          >
            <header className={styles.walkthroughHeader}>
              <AlertTriangle size={26} aria-hidden="true" />
              <h2 id="walkthrough-warning-title">
                스포일러 주의
              </h2>
            </header>

            <div id="walkthrough-warning-description">
              <p>
                공략집에는 사건의 진실과 주요 증거,
                다른 엔딩의 달성 조건 등 아직 확인하지 않은
                내용이 포함될 수 있습니다.
              </p>

              <p>
                직접 추리하는 재미가 줄어들 수 있습니다.
                그래도 공략집을 열람하시겠습니까?
              </p>
            </div>

            <div className={styles.walkthroughActions}>
              <button
                type="button"
                className="btn"
                autoFocus
                onClick={() => walkthroughDialogRef.current?.close()}
              >
                취소
              </button>

              <a
                className="btn btn--primary"
                href={WALKTHROUGH_URL}
                target="_blank"
                rel="noopener noreferrer"
                referrerPolicy="no-referrer"
                onClick={() => walkthroughDialogRef.current?.close()}
              >
                공략집 열기
                <ExternalLink size={15} aria-hidden="true" />
              </a>
            </div>
          </dialog>
        )}
      </motion.main>
    </div>
  )
}
