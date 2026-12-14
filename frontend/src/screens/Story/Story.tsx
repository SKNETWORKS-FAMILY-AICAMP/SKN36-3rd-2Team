import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'

import TopNav from '../../components/TopNav'
import PosterScene from '../../components/PosterScene'
import PlaceScene from '../../components/PlaceScene'
import VisualNovelDialogue from '../../components/VisualNovelDialogue'
import LoadingStatus from '../../components/LoadingStatus'
import { api } from '../../api/client'
import { useGameStore } from '../../store/gameStore'
import styles from './Story.module.css'

// Issue #203 — 기존 프롤로그 연출 유지, 조사 화면 분리
const STORY_KEY = 'serin-story-beat-v2'

const OPENING = [
  {
    chapter: '2016년 · 마지막 기념사진',
    scene: null,
    lines: [
      '그때 우리는 모두 같은 사진 속에 있었다.',
      '어깨를 맞대고 선 사람들. 카메라를 바라보는 얼굴들.\n누군가는 웃었고, 누군가는 눈을 감았다.',
      '사진을 찍던 순간에는 아무도 생각하지 못했다.\n언젠가 이 평범한 사진을 다시 들여다보게 될 거라고는.',
    ],
  },
  {
    chapter: '2016년 · 사라진 이름',
    scene: null,
    lines: [
      '2016년 10월 17일.\n백서윤이 사라졌다.',
      '사람들은 자발적으로 떠난 것이라고 말했다.\n그 말은 이유를 묻는 질문에 대한 대답처럼 반복되었다.',
      '그러나 모든 사람이 그 말을 믿은 것은 아니었다.',
    ],
  },
  {
    chapter: '남겨진 질문',
    scene: null,
    lines: [
      '어디로 갔을까.\n왜 아무 말도 없었을까.',
      '대답을 듣지 못한 질문들이 남았다.\n시간이 흐르면서 그 질문을 입에 올리는 사람도 줄어들었다.',
      '그날 이후로도 계절은 바뀌었고, 우리는 학교를 떠났다.',
    ],
  },
  {
    chapter: '10년 후 · 세린국제학교',
    scene: null,
    lines: [
      '서로 다른 삶을 살던 사람들이 다시 한 장소로 돌아왔다.\n세린국제학교.',
      '오래된 교실과 복도는 그때의 모습을 간직하고 있었다.\n낯익은 공간에 서자, 잊고 지냈던 기억들이 조금씩 떠올랐다.',
    ],
  },
  {
    chapter: '2026년 10월 17일 · 밤',
    scene: 'lobby',
    lines: [
      '10주년 동창회를 위해 준비된 구 본관.',
      '오랜만에 만난 사람들은 서로의 얼굴과 이름을 확인했다.\n반가운 인사 뒤에는 지난 시간을 설명하는 짧은 이야기들이 이어졌다.',
      '십 년이라는 시간을 몇 마디로 채우기는 어려웠다.',
    ],
  },
  {
    chapter: '동창회 · 다시 만난 사람들',
    scene: 'lobby',
    lines: [
      '윤태식: 이렇게 다시 모이게 됐군요. 다들 오랜만입니다.',
      '장현우: 와, 이 건물 정말 그대로네요. 어제 졸업한 것 같은데요?',
      '익숙한 목소리였다.\n기억 속 얼굴과 지금의 얼굴이 잠시 겹쳐 보였다.',
    ],
  },
  {
    chapter: '동창회 · 오래된 기억',
    scene: 'lobby',
    lines: [
      '박도현: 10년이나 지났는데 여긴 거의 변한 게 없네요.',
      '사람들의 시선이 로비를 천천히 훑었다.',
      '같은 공간을 보고 있어도 떠올리는 기억까지 같지는 않을 것이다.\n누군가에게는 반가운 풍경이, 다른 누군가에게는 돌아오고 싶지 않았던 장소일 수도 있었다.',
    ],
  },
  {
    chapter: '동창회 · 불편한 공기',
    scene: 'lobby',
    lines: [
      '대화가 잠시 끊겼다.\n조금 전까지 자연스럽던 정적이 이번에는 길게 느껴졌다.',
      '정유라: 그런데 분위기가 조금 이상하지 않아요?',
      '무엇이 이상한지 묻기 전에, 사람들은 다시 주변을 둘러보았다.',
    ],
  },
  {
    chapter: '동창회 · 갑작스러운 소리',
    scene: 'lobby',
    lines: [
      '최민석: ……방금 무슨 소리 들으셨습니까?',
      '말소리가 멎었다.',
      '누군가 대답하기를 기다리는 짧은 순간.\n낯익었던 건물이 갑자기 낯설게 느껴졌다.',
    ],
  },
  {
    chapter: '사건 발생 · 내부 계단',
    scene: 'stairs',
    lines: [
      '그날 밤, 신기범이 본관 내부 계단 아래에서 발견되었다.',
      '조금 전까지 이어지던 동창회의 대화는 더 이상 중요하지 않았다.',
      '무슨 일이 있었던 걸까.\n이곳에서, 사람들이 다시 모인 바로 그날 밤에.',
    ],
  },
  {
    chapter: '현장에 남은 것',
    scene: 'stairs',
    lines: [
      '깨진 안경.\n흩어진 흔적.',
      '눈앞에 보이는 것만으로 그 순간을 설명할 수는 없었다.\n단순한 추락이었을까. 다른 일이 있었던 걸까.',
      '아직 어느 쪽도 단정할 수 없었다.\n먼저, 남아 있는 것을 하나씩 확인해야 했다.',
    ],
  },
  {
    chapter: '2층 기록실',
    scene: 'records',
    lines: [
      '기록실 문은 잠겨 있지 않았다.',
      '누군가 이곳을 드나들었을까.\n그랬다면 언제, 무엇을 위해서였을까.',
      '열린 문 하나만으로는 알 수 없었다.\n이 방에 남은 기록과 사람들의 이야기를 함께 살펴봐야 했다.',
    ],
  },
  {
    chapter: '신기범의 사무실',
    scene: 'office',
    lines: [
      '사무실 서랍에는 누군가 열어본 듯한 흔적이 남아 있었다.',
      '무엇을 찾으려 했던 걸까.\n무언가를 가져간 것일까.',
      '흔적은 있었지만, 그 의미는 아직 알 수 없었다.\n확인하지 않은 짐작을 사실처럼 받아들여서는 안 됐다.',
    ],
  },
  {
    chapter: '서로 다른 이야기',
    scene: 'lobby',
    lines: [
      '사건과 연결된 사람은 열 명.',
      '같은 밤을 보냈지만, 그들이 기억하는 순간은 서로 달랐다.\n자신이 직접 본 일도 있을 것이고, 다른 사람에게 전해 들은 일도 있을 것이다.',
      '어떤 말이 현장의 흔적과 맞아떨어지는지 확인해야 한다.',
    ],
  },
  {
    chapter: '두 개의 날짜',
    scene: null,
    lines: [
      '2016년 10월 17일, 백서윤이 사라졌다.\n2026년 10월 17일, 신기범이 계단 아래에서 발견되었다.',
      '십 년을 사이에 둔 두 사건.',
      '같은 날짜라는 이유만으로 연결할 수는 없다.\n그렇다고 떠오르는 질문을 외면할 수도 없었다.',
    ],
  },
  {
    chapter: 'CASE 001 · 조사 개시',
    scene: null,
    lines: [
      '이제 당신의 조사가 시작된다.',
      '현장을 살피고, 사람들의 말을 듣고, 확보한 증거와 대조하라.\n기억이 엇갈리는 부분은 기록해 두어야 한다.',
      '아직 설명되지 않은 일이 남아 있다.\n먼저, 현장을 살펴보자.',
    ],
  },
] as const

// STEP 61: 프롤로그 장면별 컷신 이미지(OPENING과 같은 순서, 16장).
// 누구나 보는 프롤로그라 프론트 정적 리소스로 둔다. 전용 이미지가 준비되면 같은 자리의 경로만 바꾼다.
// (임시) 표시가 붙은 장면은 기존 배경을 다시 쓴 것이다.
const PROLOGUE_IMAGES: readonly string[] = [
  'assets/group/group2016.webp', // 01 마지막 기념사진
  'assets/backgrounds/bg_corridor.webp', // 02 사라진 이름
  'assets/backgrounds/bg_albumroom.webp', // 03 남겨진 질문
  'assets/backgrounds/bg_poster.webp', // 04 10년 후 세린국제학교
  'assets/backgrounds/bg_hall.webp', // 05 동창회 시작
  'assets/backgrounds/bg_desk.webp', // 06 다시 만난 사람들
  'assets/backgrounds/bg_lobby_optimized.webp', // 07 오래된 기억
  'assets/backgrounds/bg_meeting.webp', // 08 불편한 공기
  'assets/backgrounds/bg_hall.webp', // 09 갑작스러운 소리 (임시)
  'assets/backgrounds/bg_stairs.webp', // 10 사건 발생
  'assets/backgrounds/bg_stairs.webp', // 11 현장에 남은 것 (임시)
  'assets/backgrounds/bg_records.webp', // 12 기록실
  'assets/backgrounds/bg_office_optimized.webp', // 13 신기범의 사무실
  'assets/backgrounds/bg_lobby_optimized.webp', // 14 서로 다른 이야기 (임시)
  'assets/group/group2016.webp', // 15 두 개의 날짜 (임시)
  'assets/backgrounds/bg_poster.webp', // 16 조사 개시 (임시)
]
const prologueImage = (beat: number) => {
  const path = PROLOGUE_IMAGES[beat]
  return path ? `${import.meta.env.BASE_URL}${path}` : null
}

function loadStoryBeat(): number {
  try {
    const raw = localStorage.getItem(STORY_KEY) ?? '0'
    const saved: unknown = JSON.parse(raw)
    // 기존 15장면의 저장 위치를 확장판의 같은 장면으로 옮깁니다.
    const legacyBeats = [0, 1, 3, 4, 5, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16]
    const value = typeof saved === 'number'
      ? legacyBeats[Math.max(0, Math.min(Math.trunc(saved), 15))]
      : saved && typeof saved === 'object' && 'version' in saved && saved.version === 3 && 'beat' in saved
        ? saved.beat
        : 0

    if (typeof value !== 'number' || !Number.isFinite(value)) return 0

    return Math.max(
      0,
      Math.min(Math.trunc(value), OPENING.length),
    )
  } catch {
    return 0
  }
}

function saveStoryBeat(beat: number): void {
  try {
    localStorage.setItem(STORY_KEY, JSON.stringify({ version: 3, beat }))
  } catch {
    // 저장소 오류가 발생해도 게임 진행은 유지합니다.
  }
}

export default function Story() {
  const navigate = useNavigate()
  const session = useGameStore((state) => state.session)
  const ensure = useGameStore((state) => state.ensureSession)
  const refresh = useGameStore((state) => state.refresh)
  const [beat, setBeat] = useState(loadStoryBeat)
  const [sessionReady, setSessionReady] = useState(false)
  const [sessionError, setSessionError] = useState<string | null>(null)
  const [photoMissing, setPhotoMissing] = useState(false)
  // 못 불러온 컷신 이미지. 실패하면 기존 그린 배경으로 대신하고 진행은 막지 않는다
  const [failedImages, setFailedImages] = useState<string[]>([])
  const [loadedImages, setLoadedImages] = useState<string[]>([])
  const [completing, setCompleting] = useState(false)
  const [completeError, setCompleteError] = useState<string | null>(null)
  const completingRef = useRef(false)

  useEffect(() => {
    let active = true
    void ensure()
      .then(() => {
        if (!active) return
        const current = useGameStore.getState().session
        if (!current) throw new Error('게임 세션을 불러오지 못했습니다.')

        // 이미 프롤로그를 완료한 서버 세션은 다시 완료하지 않습니다.
        if (current.phase === 'INVESTIGATION') {
          saveStoryBeat(OPENING.length)
          navigate('/play', { replace: true })
          return
        }
        if (current.phase === 'FINISHED') {
          navigate('/final', { replace: true })
          return
        }
        if (current.phase === 'ACCUSATION') {
          navigate('/accuse', { replace: true })
          return
        }

        setBeat(loadStoryBeat())
        setSessionError(null)
        setSessionReady(true)
      })
      .catch((error: unknown) => {
        if (!active) return
        setSessionReady(false)
        setSessionError(error instanceof Error ? error.message : '서버 연결에 실패했습니다.')
      })
    return () => { active = false }
  }, [ensure, navigate])

  // 마지막 장면과 건너뛰기 모두 동일한 서버 완료 절차를 사용합니다.
  const finishPrologue = async () => {
    if (!sessionReady || !session || completingRef.current) return
    completingRef.current = true
    setCompleting(true)
    setCompleteError(null)
    try {
      await api.completePrologue(session.sessionId)
      await refresh()
      const current = useGameStore.getState().session
      if (current?.sessionId !== session.sessionId || current.phase !== 'INVESTIGATION') {
        throw new Error('조사 단계 전환을 확인하지 못했습니다.')
      }
      // 프롤로그가 끝나면 CH01로 자동 진입. 실패해도 수사 화면의 「다음 챕터」로 다시 시도할 수 있다
      if (current.currentChapter === 'CH00' && current.revision !== undefined) {
        await api.advanceChapter(current.sessionId, current.revision).then(refresh, () => undefined)
      }
      saveStoryBeat(OPENING.length)
      navigate('/play', { replace: true })
    } catch (error: unknown) {
      setCompleteError(error instanceof Error ? error.message : '조사 시작에 실패했습니다.')
    } finally {
      completingRef.current = false
      setCompleting(false)
    }
  }

  const next = () => {
    if (completingRef.current) return
    if (beat >= OPENING.length - 1) {
      void finishPrologue()
      return
    }
    const nextBeat = beat + 1
    setBeat(nextBeat)
    saveStoryBeat(nextBeat)
  }

  const skipIntro = () => { void finishPrologue() }
  const intro = beat < OPENING.length
  const backgroundScene = intro ? OPENING[beat].scene : null
  const sceneImage = intro ? prologueImage(beat) : null
  const showImage = !!sceneImage && !failedImages.includes(sceneImage)

  // 다음 장면 이미지 하나만 미리 불러온다(전체 일괄 다운로드 안 함)
  useEffect(() => {
    const nextSrc = prologueImage(beat + 1)
    if (!nextSrc) return
    const img = new Image()
    img.src = nextSrc
  }, [beat])

  if (!sessionReady) {
    return (
      <div className={styles.page}>
        <TopNav />
        <main className={styles.main}>
          <section className={styles.box} role={sessionError ? 'alert' : undefined}>
            {sessionError ? <p className={styles.line}>{sessionError}</p> : <LoadingStatus message="사건 기록을 불러오는 중입니다." />}
            {sessionError && (
              <button type="button" className={styles.go} onClick={() => navigate('/')}>
                메인 화면으로
              </button>
            )}
          </section>
        </main>
      </div>
    )
  }

  return (
    <div className={styles.page}>
      <AnimatePresence mode="sync">
        <motion.div
          key={showImage ? sceneImage : backgroundScene ?? 'outside'}
          className={styles.bg}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.8 }}
        >
          {/* 이미지가 뜨기 전·실패 시에는 기존 그린 배경을 보여 준다 */}
          {(!showImage || !loadedImages.includes(sceneImage)) && (backgroundScene ? (
            <PlaceScene place={backgroundScene} />
          ) : (
            <PosterScene />
          ))}
          {showImage && (
            <img
              className={styles.bgImage}
              src={sceneImage}
              alt=""
              draggable={false}
              data-loaded={loadedImages.includes(sceneImage) || undefined}
              onLoad={() => setLoadedImages((list) => list.includes(sceneImage) ? list : [...list, sceneImage])}
              onError={() => setFailedImages((list) => list.includes(sceneImage) ? list : [...list, sceneImage])}
            />
          )}
        </motion.div>
      </AnimatePresence>

      <div className={styles.dim} />

      {/* 상단 내비게이션 */}
      <TopNav />

      {/* ======================================================
          계단 장면 사건 현장 사진
          ====================================================== */}

      <AnimatePresence>
        {backgroundScene === 'stairs' &&
          !photoMissing && (
            <motion.figure
              key="scene-photo"
              className={styles.scenePhoto}
              initial={{
                opacity: 0,
                y: 10,
                rotate: 4,
              }}
              animate={{
                opacity: 1,
                y: 0,
                rotate: 2,
              }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.5 }}
            >
              <img
                src={`${import.meta.env.BASE_URL}assets/scene/victim_stairs.webp`}
                alt="사건 현장 사진 — 내부 계단 아래"
                draggable={false}
                onError={() => setPhotoMissing(true)}
              />

              <figcaption>
                사건 현장
              </figcaption>
            </motion.figure>
          )}
      </AnimatePresence>

      <main className={styles.main}>
        <AnimatePresence mode="wait">
          <motion.section
            key={intro ? `story-${beat}` : 'complete'}
            className={`${styles.box} ${styles.cinematicBox}`}
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.45 }}
            aria-label="사건 프롤로그"
            aria-busy={completing}
          >
            {intro ? (
              <VisualNovelDialogue
                cinematic
                speakerSideLayout
                key={`opening-novel-${beat}`}
                chapter={OPENING[beat].chapter}
                lines={OPENING[beat].lines}
                progress={`${String(beat + 1).padStart(2, '0')} / ${String(OPENING.length).padStart(2, '0')}`}
                onNext={next}
                onSkip={skipIntro}
                nextLabel={beat === OPENING.length - 1 ? '현장 조사 시작' : '다음 장면'}
              />
            ) : (
              <button type="button" className={styles.go} disabled={completing} onClick={skipIntro}>
                현장 조사 시작
              </button>
            )}
            {completing && <LoadingStatus message="조사 단계로 전환하는 중입니다." />}
            {completeError && (
              <div role="alert">
                <p className={styles.line}>{completeError}</p>
                <button type="button" className={styles.go} disabled={completing} onClick={skipIntro}>
                  다시 시도
                </button>
              </div>
            )}
          </motion.section>
        </AnimatePresence>
      </main>
    </div>
  )
}
