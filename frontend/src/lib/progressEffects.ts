export interface ProgressSnapshot {
  sessionId: string
  currentChapter?: string
  revision?: number
  foundEvidence: readonly string[]
}
export function createProgressObserver(initial: ProgressSnapshot | null | undefined) {
  let sessionId = initial?.sessionId
  let chapter = initial?.currentChapter
  let revision = initial?.revision
  let seen = new Set(initial?.foundEvidence ?? [])
  return (next: ProgressSnapshot | null | undefined) => {
    if (!next || next.sessionId !== sessionId) {
      sessionId = next?.sessionId
      chapter = next?.currentChapter
      revision = next?.revision
      seen = new Set(next?.foundEvidence ?? [])
      return { evidence: false, chapter: undefined as string | undefined }
    }
    // 늦게 도착한 이전 revision의 응답으로 효과가 재생되지 않게 합니다.
    if (typeof revision === 'number' && typeof next.revision === 'number' && next.revision < revision) {
      return { evidence: false, chapter: undefined as string | undefined }
    }
    if (typeof next.revision === 'number') revision = next.revision
    const evidence = next.foundEvidence.some((id) => !seen.has(id))
    for (const id of next.foundEvidence) seen.add(id)
    const changedChapter = chapter && next.currentChapter && chapter !== next.currentChapter ? next.currentChapter : undefined
    chapter = next.currentChapter
    return { evidence, chapter: changedChapter }
  }
}
