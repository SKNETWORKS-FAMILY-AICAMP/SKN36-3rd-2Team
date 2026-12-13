import { useLayoutEffect, useRef, useState } from 'react'
import styles from './FieldTutorial.module.css'
import chatStyles from '../screens/Chat/Chat.module.css'

// 현장 조사 2단계와 B의 면담 화면 안내를 같은 컴포넌트에서 관리합니다.
const FIELD_STEPS = {
  inspect: {
    selector: '[data-tutorial="field-hotspot"]',
    title: '현장 조사',
    text: '강조된 금색 조사 버튼을 직접 클릭하세요. 확대 화면에서 내용을 살펴보고 조사 버튼이 활성화되어 있으면 자료를 조사할 수 있습니다. 확대 화면을 닫으면 다음 안내로 넘어갑니다.',
  },
  room: {
    selector: '[data-tutorial="field-interview"]',
    title: '면담실 이동',
    text: '왼쪽의 면담실 버튼을 직접 클릭하면 면담 안내로 이어집니다. 면담이 가능한 게임 상태에서 이동할 수 있습니다.',
  },
} as const

const INTERVIEW_STEPS = [
  { id: 'npc', selector: 'interview-npc-list', title: '면담 대상 선택', text: '왼쪽 면담 대상 목록에서 해금된 인물을 선택하세요. 목록을 아래로 스크롤하면 다른 인물도 확인할 수 있습니다.' },
  { id: 'profile', selector: 'interview-profile', title: '인물 정보 확인', text: '선택한 인물의 프로필을 확인하세요.' },
  { id: 'chat', selector: 'interview-chat', title: '대화 기록', text: '질문과 인물의 답변을 읽고 중요한 내용을 확인하세요.' },
  { id: 'input', selector: 'interview-input', title: '질문하기', text: '질문을 입력하고 Enter로 전송하세요. Shift+Enter는 줄바꿈입니다.' },
  { id: 'collect', selector: 'interview-collect', title: '증거 확보', text: '새로운 단서를 확보할 수 있을 때 나타나는 확보 버튼을 누르세요. 확보한 증거는 증거함에서 확인할 수 있습니다.' },
  { id: 'save', selector: 'interview-save-statement', title: '진술 저장', text: '인물의 답변 아래 「진술 저장」 버튼을 눌러 진술을 저장하세요. 저장한 질문과 답변은 오른쪽 진술 탭에서 확인할 수 있습니다. 다시 누르면 저장을 취소합니다.' },
  { id: 'present', selector: 'interview-present', title: '증거 제시', text: '증거 제시 버튼을 눌러 확보한 증거를 선택하세요. 선택 가능한 증거와 제시 조건은 현재 면담 화면의 안내를 확인하세요.' },
  { id: 'picked', selector: 'interview-picked', title: '선택한 증거 확인', text: '입력창 위에 붙은 증거를 확인하세요. 질문을 함께 작성하거나 그대로 제시할 수 있습니다.' },
  { id: 'notes', selector: 'interview-statements', title: '진술 · 노트', text: '오른쪽 진술 탭에서 저장한 질문과 답변을 확인하세요. 진술 대조로 2개를 비교할 수 있습니다. 노트 탭에서는 나만의 추리를 작성하며, 진술과 노트를 함께 열 수도 있습니다.' },
  { id: 'hint', selector: 'interview-hint', title: '동료 형사 · 힌트', text: '상단 동료 형사 패널에서 현재 목표와 다음 행동을 확인하세요. 수사 진행이 어렵다면 힌트 탭을 열고 힌트 확인 버튼을 누르세요.' },
] as const

type InterviewStep = (typeof INTERVIEW_STEPS)[number]['id']
export type FieldTutorialStep = keyof typeof FIELD_STEPS | InterviewStep

export function isInterviewTutorial(step: FieldTutorialStep | null): step is InterviewStep {
  return INTERVIEW_STEPS.some((item) => item.id === step)
}

export function nextInterviewTutorial(step: InterviewStep): InterviewStep | null {
  const index = INTERVIEW_STEPS.findIndex((item) => item.id === step)
  return INTERVIEW_STEPS[index + 1]?.id ?? null
}

export function previousInterviewTutorial(step: InterviewStep): InterviewStep | null {
  const index = INTERVIEW_STEPS.findIndex((item) => item.id === step)
  return INTERVIEW_STEPS[index - 1]?.id ?? null
}

type Rect = { left: number; top: number; right: number; bottom: number }
type Placement = { left: number; top: number }
const GAP = 16
const ANCHOR_GAP = 24

// 실제 화면에서 보이는 부분만 강조합니다.
function visibleRect(element: Element): Rect | null {
  const rect = element.getBoundingClientRect()
  let left = Math.max(0, rect.left), top = Math.max(0, rect.top)
  let right = Math.min(window.innerWidth, rect.right), bottom = Math.min(window.innerHeight, rect.bottom)
  for (let parent = element.parentElement; parent && parent !== document.body; parent = parent.parentElement) {
    const style = getComputedStyle(parent)
    const bounds = parent.getBoundingClientRect()
    if (/(auto|scroll|hidden|clip)/.test(style.overflowX)) {
      left = Math.max(left, bounds.left); right = Math.min(right, bounds.right)
    }
    if (/(auto|scroll|hidden|clip)/.test(style.overflowY)) {
      top = Math.max(top, bounds.top); bottom = Math.min(bottom, bounds.bottom)
    }
  }
  return right > left && bottom > top ? { left, top, right, bottom } : null
}

// 안내창은 항상 fixed로 표시합니다. 강조 대상과 입력창을 우선 보호하고,
// 다른 요소와의 간격을 고려해 가까운 위치를 선택합니다.
function overlapArea(a: Rect, b: Rect, gap = 0): number {
  return Math.max(0, Math.min(a.right, b.right + gap) - Math.max(a.left, b.left - gap))
    * Math.max(0, Math.min(a.bottom, b.bottom + gap) - Math.max(a.top, b.top - gap))
}

function findPlacement(width: number, height: number, blocked: Rect[], soft: Rect[], target: Rect | null): Placement {
  const vw = window.innerWidth, vh = window.innerHeight
  const clamp = (n: number, max: number) => Math.max(GAP, Math.min(n, Math.max(GAP, max - GAP)))
  const xs = [GAP, (vw - width) / 2, vw - width - GAP]
  const ys = [GAP, (vh - height) / 2, vh - height - GAP]
  for (const r of [...blocked, ...soft, ...(target ? [target] : [])]) {
    xs.push(r.left - width - ANCHOR_GAP, r.right + ANCHOR_GAP, r.left, r.right - width, (r.left + r.right - width) / 2)
    ys.push(r.top - height - ANCHOR_GAP, r.bottom + ANCHOR_GAP, r.top, r.bottom - height, (r.top + r.bottom - height) / 2)
  }
  let best: Placement = { left: GAP, top: GAP }, bestScore = Infinity
  const anchor = target ?? { left: vw / 2, right: vw / 2, top: vh / 2, bottom: vh / 2 }
  for (const x of new Set(xs.map((n) => clamp(n, vw - width)))) {
    for (const y of new Set(ys.map((n) => clamp(n, vh - height)))) {
      const box = { left: x, top: y, right: x + width, bottom: y + height }
      const dx = Math.max(anchor.left - box.right, box.left - anchor.right, 0)
      const dy = Math.max(anchor.top - box.bottom, box.top - anchor.bottom, 0)
      const centerDistance = Math.hypot(x + width / 2 - (anchor.left + anchor.right) / 2,
        y + height / 2 - (anchor.top + anchor.bottom) / 2)
      const protectedArea = blocked.reduce((sum, r) => sum + overlapArea(box, r, 4), 0)
      const focusArea = target ? overlapArea(box, target, ANCHOR_GAP) : 0
      const other = soft.reduce((sum, r) => sum + overlapArea(box, r, 2), 0)
      // 대상과 입력 영역을 가리지 않는 위치를 최우선으로 선택합니다.
      // 빈 공간이 없더라도 레이아웃을 밀어내는 방식으로 전환하지 않습니다.
      const score = focusArea * 200 + protectedArea * 120 + Math.hypot(dx, dy) * 5
        + centerDistance * .2 + other * .004
      if (score < bestScore) { best = { left: x, top: y }; bestScore = score }
    }
  }
  return best
}

function arrowPath(panel: Rect, target: Rect): string {
  if (overlapArea(panel, target, 4) > 0) return ''
  const px = (panel.left + panel.right) / 2, py = (panel.top + panel.bottom) / 2
  const tx = (target.left + target.right) / 2, ty = (target.top + target.bottom) / 2
  const dx = tx - px, dy = ty - py
  if (!dx && !dy) return ''
  const exit = Math.min(dx ? (panel.right - panel.left) / 2 / Math.abs(dx) : Infinity,
    dy ? (panel.bottom - panel.top) / 2 / Math.abs(dy) : Infinity)
  const enter = Math.min(dx ? (target.right - target.left) / 2 / Math.abs(dx) : Infinity,
    dy ? (target.bottom - target.top) / 2 / Math.abs(dy) : Infinity)
  const length = Math.hypot(dx, dy)
  const sx = px + dx * exit, sy = py + dy * exit
  const ex = tx - dx * (enter + 8 / length), ey = ty - dy * (enter + 8 / length)
  return (1 - exit - enter) * length > 18 ? `M${sx} ${sy}L${ex} ${ey}` : ''
}

export default function FieldTutorial({ step, onSkip, onNext, onPrevious }: {
  step: FieldTutorialStep
  onSkip: () => void
  onNext: () => void
  onPrevious: () => void
}) {
  const interview = isInterviewTutorial(step)
  const index = interview ? INTERVIEW_STEPS.findIndex((item) => item.id === step) : step === 'inspect' ? 0 : 1
  const guide = interview ? INTERVIEW_STEPS[index] : FIELD_STEPS[step]
  const selector = interview ? `[data-tutorial="${guide.selector}"]` : guide.selector
  const [available, setAvailable] = useState(false)
  const [hole, setHole] = useState<Rect | null>(null)
  const [placement, setPlacement] = useState<Placement | null>(null)
  const [paused, setPaused] = useState(false)
  const [targetLabel, setTargetLabel] = useState('')
  const [panelSize, setPanelSize] = useState({ width: 0, height: 0 })
  const guideRef = useRef<HTMLElement>(null)
  const nextRef = useRef(onNext)
  nextRef.current = onNext

  useLayoutEffect(() => {
    let target: Element | null = null
    let frame = 0
    const sync = () => {
      // B의 증거 선택·진술 대조 팝업이 열려 있을 때 안내를 잠시 숨깁니다.
      const dialog = Array.from(document.querySelectorAll('[role="dialog"][aria-label="증거 제시"], [role="dialog"][aria-label="진술 대조"]'))
        .some((el) => el.getClientRects().length > 0)
      setPaused(dialog)
      if (dialog) {
        target?.classList.remove(styles.highlight)
        target = null
        setHole(null)
        return
      }
      const candidates = Array.from(document.querySelectorAll(selector)).filter((el) => el.getClientRects().length > 0)
      const next = (step === 'save' ? candidates[candidates.length - 1]
        : step === 'notes' ? document.querySelector('[data-tutorial="interview-statements-panel"]') ?? candidates[0]
        : candidates[0]) ?? null
      const focus = step === 'input' ? next?.parentElement ?? next
        : step === 'chat' ? next?.querySelector(`.${chatStyles.list}`) ?? next : next
      // 선택 증거가 아직 없는 경우 실제 증거 제시 버튼을 위치 기준으로만 사용합니다.
      const fallbackAnchor = step === 'picked' ? document.querySelector('[data-tutorial="interview-present"]')
        : step === 'save' || step === 'collect' ? document.querySelector('[data-tutorial="interview-chat"]')
        : null
      setAvailable(Boolean(next && !next.matches(':disabled')))
      setTargetLabel(step === 'inspect' ? next?.getAttribute('aria-label') ?? '' : '')
      if (focus !== target) {
        target?.classList.remove(styles.highlight)
        target = focus
        target?.classList.add(styles.highlight)
        if (target) {
          // 긴 인물 목록 전체를 스크롤하지 않고 첫 선택지부터 확인할 수 있게 합니다.
          const scrollTarget = step === 'npc' ? target.querySelector('button[aria-pressed="true"]') ?? target.querySelector('button') ?? target : target
          const rect = scrollTarget.getBoundingClientRect()
          const visible = visibleRect(scrollTarget)
          if (!visible || (rect.height < window.innerHeight - 100 && (rect.top < visible.top - 2 || rect.bottom > visible.bottom + 2 || rect.top < 60 || rect.bottom > window.innerHeight - 8))) {
            scrollTarget.scrollIntoView({ block: 'nearest', inline: 'nearest' })
          }
        }
      }
      const rect = target ? visibleRect(target) : null
      setHole((old) => old?.left === rect?.left && old?.right === rect?.right && old?.top === rect?.top && old?.bottom === rect?.bottom ? old : rect)
      const panel = guideRef.current
      if (!panel) return
      const page = panel.parentElement
      const input = document.querySelector('[data-tutorial="interview-input"]')
      // 입력창과 전송 버튼은 한 영역으로 보호하고, 상단 메뉴도 가급적 피합니다.
      const controls = [page?.querySelector(':scope > header'), input?.parentElement,
        ...Array.from(page?.querySelectorAll('[data-tutorial="interview-present"], [data-tutorial="interview-notes-panel"] textarea') ?? [])]
        .filter((el): el is Element => Boolean(el))
      const softElements = Array.from(page?.querySelectorAll(
        '[data-tutorial="field-place-list"] button, [data-tutorial="field-scene"] button, :scope > div > nav button, [data-tutorial="interview-chat"] button, [data-tutorial="interview-profile"], [data-tutorial="interview-notes-panel"], [data-tutorial="interview-statements-panel"]',
      ) ?? [])
      const blocked = controls.map(visibleRect).filter((item): item is Rect => item !== null)
      const soft = softElements.map(visibleRect).filter((item): item is Rect => item !== null)
      const size = panel.getBoundingClientRect()
      if (size.height === 0) return
      setPanelSize((old) => old.width === size.width && old.height === size.height ? old : { width: size.width, height: size.height })
      const anchor = rect ?? (fallbackAnchor ? visibleRect(fallbackAnchor) : null)
      const position = findPlacement(size.width, size.height, blocked, soft, anchor)
      setPlacement((old) => old?.left === position.left && old?.top === position.top ? old : position)
    }
    const schedule = () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; sync() }) }
    // 실제 NPC 선택 동작만 자동 진행합니다. 서버 응답이 필요한 단계는 수동 진행합니다.
    const handleClick = (event: MouseEvent) => {
      if (step !== 'npc' || !(event.target instanceof Element)) return
      const button = event.target.closest('button')
      if (button && !button.disabled && button.closest(selector)) nextRef.current()
    }
    setPlacement(null)
    sync()
    const observer = new MutationObserver(schedule)
    observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled', 'hidden'] })
    const resize = new ResizeObserver(schedule)
    if (guideRef.current) resize.observe(guideRef.current)
    resize.observe(document.documentElement)
    const page = guideRef.current?.parentElement
    page?.querySelectorAll(':scope > div > main, :scope > div > aside, :scope > div > nav, [data-tutorial="interview-notes-panel"], [data-tutorial="interview-statements-panel"]').forEach((element) => resize.observe(element))
    window.addEventListener('resize', schedule)
    window.addEventListener('scroll', schedule, true)
    document.addEventListener('click', handleClick)
    return () => {
      observer.disconnect(); resize.disconnect()
      window.removeEventListener('resize', schedule)
      window.removeEventListener('scroll', schedule, true)
      document.removeEventListener('click', handleClick)
      cancelAnimationFrame(frame)
      target?.classList.remove(styles.highlight)
    }
  }, [selector, step])

  const last = interview ? index === INTERVIEW_STEPS.length - 1 : step === 'room'
  const arrow = hole && placement
    ? arrowPath({ ...placement, right: placement.left + panelSize.width, bottom: placement.top + panelSize.height }, hole) : ''
  const mask = hole ? `M0 0H${window.innerWidth}V${window.innerHeight}H0Z M${Math.max(0, hole.left - 5)} ${Math.max(0, hole.top - 5)}H${Math.min(window.innerWidth, hole.right + 5)}V${Math.min(window.innerHeight, hole.bottom + 5)}H${Math.max(0, hole.left - 5)}Z` : ''
  return (
    <>
      {!paused && hole && <svg className={styles.spotlight} aria-hidden="true"><path d={mask} fillRule="evenodd" /></svg>}
      {!paused && arrow && <svg className={styles.arrow} aria-hidden="true">
        <defs><marker id="field-guide-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8Z" fill="#f5d491" /></marker></defs>
        <path d={arrow} stroke="#f5d491" strokeWidth="2.5" strokeDasharray="5 4" fill="none" markerEnd="url(#field-guide-arrow)" />
      </svg>}
      <aside ref={guideRef} hidden={paused} className={styles.guide} style={placement ?? { visibility: 'hidden' }} aria-label={interview ? '면담 튜토리얼' : '현장 수사 튜토리얼'} aria-live="polite">
        <small>{interview ? '면담' : '현장'} 튜토리얼 · {index + 1} / {interview ? INTERVIEW_STEPS.length : 2}</small>
        <h3>{guide.title}</h3>
        <p>{guide.text}{targetLabel && <strong className={styles.targetLabel}>조사 대상 · {targetLabel}</strong>}</p>
        {!available && <p className={styles.waiting}>{step === 'room' ? '면담 가능한 게임 상태에서 이동할 수 있습니다.' : step === 'picked' ? '아직 선택한 증거가 없습니다. 증거 제시 버튼에서 증거를 선택하면 입력창 위에 표시됩니다.' : step === 'save' ? '인물에게 질문하고 답변을 받으면 진술을 저장할 수 있습니다.' : step === 'collect' ? '현재 확보할 수 있는 증거가 없습니다. 다음 안내로 진행할 수 있습니다.' : '현재 사용할 수 없는 기능입니다. 다음 안내로 진행할 수 있습니다.'}</p>}
        <div className={styles.controls}>
          <button type="button" disabled={index === 0} onClick={onPrevious}>← 이전</button>
          <button type="button" className={styles.primary} onClick={onNext}>{last ? '안내 종료' : '다음 →'}</button>
          <button type="button" className={styles.skip} onClick={onSkip}>건너뛰기</button>
        </div>
      </aside>
    </>
  )
}
