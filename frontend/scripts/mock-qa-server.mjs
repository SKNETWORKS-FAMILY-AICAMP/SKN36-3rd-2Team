import http from 'node:http'

const port = Number(process.env.MOCK_QA_PORT || 8787)
const sessionId = 'mock-qa-session'
const evidence = [
  { evidenceId: 'E01', name: '현장 신고 기록', score: 2, stage: 'found' },
  { evidenceId: 'E02', name: '출입 기록 사본', score: 2, stage: 'found' },
  { evidenceId: 'E03', name: '상담 기록', score: 2, stage: 'found' },
  { evidenceId: 'E04', name: '사진 기록', score: 2, stage: 'found' },
]
const details = Object.fromEntries(evidence.map(({ evidenceId, name }) => [evidenceId, {
  id: evidenceId,
  title: name,
  body: `${name}에 공개된 기록 내용입니다. 이 문장은 mock QA용 synthetic 자료입니다.`,
  holderId: evidenceId === 'E03' ? 'C05' : 'C01',
  acquiredBy: evidenceId === 'E04' ? 'present' : 'initial',
  confirmedRelations: evidenceId === 'E01' ? [{ id: 'C01', label: '자료 공동 언급' }] : [],
  documents: [{ id: `DOC-${evidenceId}`, label: '문서 1', title: name, body: `${name}의 공개 원문입니다.` }],
}]))

let reconstructionCompleted = false
const game = () => ({
  sessionId,
  phase: 'INVESTIGATION',
  activeCharacterId: 'C01',
  unlockedCharacters: ['C01', 'C05'],
  collection: { score: 8, total: 21 },
  canAccuse: true,
  attemptsLeft: 3,
  outcome: null,
  revision: reconstructionCompleted ? 2 : 1,
  currentChapter: 'CH04',
  unlockedChapters: ['CH00', 'CH01', 'CH02', 'CH03', 'CH04'],
  advanceableChapters: [],
  chapterBlockers: {},
  reconstructionCompleted,
  inferenceHistory: [{ status: 'verified', meaning: '서버가 승인한 증거 관계가 수사 기록에 남아 있습니다.', evidenceIds: ['E01', 'E02'], revision: 1 }],
  e30ConsentAvailable: false,
  e30ConsentGranted: false,
  events: [],
})

const send = (res, status, body, headers = {}) => {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...headers })
  res.end(JSON.stringify(body))
}

const readJson = (req) => new Promise((resolve) => {
  let raw = ''
  req.on('data', (chunk) => { raw += chunk })
  req.on('end', () => { try { resolve(raw ? JSON.parse(raw) : {}) } catch { resolve({}) } })
})

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://127.0.0.1:${port}`)
  const parts = url.pathname.split('/').filter(Boolean)
  if (req.method === 'POST' && url.pathname === '/api/games') return send(res, 201, game())
  if (parts[0] !== 'api' || parts[1] !== 'games' || parts[2] !== sessionId) return send(res, 404, { detail: 'Not found' })

  if (parts.length === 3 && req.method === 'GET') return send(res, 200, game())
  if (parts[3] === 'evidence' && parts.length === 4 && req.method === 'GET') return send(res, 200, { items: evidence, collectedCount: evidence.length, totalCount: evidence.length })
  if (parts[3] === 'evidence' && parts.length === 5 && req.method === 'GET') {
    const detail = details[parts[4]]
    return detail ? send(res, 200, detail) : send(res, 404, { detail: 'Not found' })
  }
  if (parts[3] === 'evidence' && parts.length === 6 && parts[5] === 'photo') return send(res, 404, { detail: 'No mock photo' })
  if (parts[3] === 'timeline' && req.method === 'GET') return send(res, 200, { revision: game().revision, contradictionMarkingAvailable: false, items: evidence.map((item, i) => ({ id: `tl-${item.evidenceId}`, title: item.name, description: '공개된 synthetic 타임라인 기록', chapterId: 'CH04', sourceIds: [item.evidenceId], discoveryOrder: i + 1, discoveredRevision: 1, timeKind: 'RECORDED', timeLabel: `기록 ${i + 1}` })) })
  if (parts[3] === 'relations' && req.method === 'GET') return send(res, 200, { nodes: [{ id: 'C01', label: 'C01' }, { id: 'V01', label: 'V01' }], edges: [{ id: 'mock-edge', sourceId: 'C01', targetId: 'V01', relation: '자료 공동 언급', evidenceIds: ['E01'] }] })
  if (parts[3] === 'objectives' && req.method === 'GET') return send(res, 200, { items: [
    { objectiveId: 'OBJ_SYNTHETIC_CURRENT', status: 'ACTIVE', chapter: 'CH04', title: '공개 기록 교차 검토', description: '확보한 공개 자료를 비교하고 다음 조사 행동을 확인하세요.' },
    { objectiveId: 'OBJ_SYNTHETIC_DONE', status: 'COMPLETED', chapter: 'CH04', title: '자료 목록 확인', description: '확보한 자료 목록을 확인했습니다.' },
  ] })
  if (parts[3] === 'detective' && parts[4] === 'conversation' && req.method === 'GET') return send(res, 200, { enabled: true, turns: [], hypotheses: [], job: null })
  if (parts[3] === 'detective' && parts[4] === 'guidance' && req.method === 'POST') {
    await readJson(req)
    return send(res, 200, {
      answer: '현재 목표: 공개 기록 교차 검토\n\n다음 행동: 확보한 공개 자료를 비교 화면에서 검토하세요.',
      evidenceIds: ['E01', 'E02'], model: 'rules', nextToolId: 'evidence', nextActionLabel: '증거 비교',
      targetChapter: 'CH04', chapterReady: false, chapterBlockers: ['추가 공개 자료 검토'], revisitChapter: null,
    })
  }
  if (parts[3] === 'detective' && parts[4] === 'jobs' && req.method === 'POST') {
    const body = await readJson(req)
    return send(res, 200, { id: 'mock-job', question: body?.question ?? '', status: 'succeeded', error: null })
  }
  if (parts[3] === 'inferences' && req.method === 'POST') { await readJson(req); return send(res, 200, { accepted: true, created: false, inferenceIds: [], revision: game().revision, status: 'already_known', meaning: '이 자료 관계는 이미 수사 기록에 반영되어 있습니다.', chapterReady: false, chapterBlockers: [] }) }
  if (parts[3] === 'reconstruction' && req.method === 'POST') {
    const body = await readJson(req)
    const selections = body?.selections ?? {}
    const accepted = ['motive', 'access', 'timeline', 'coverup'].every((axis) => Array.isArray(selections[axis]) && selections[axis].length >= 2 && selections[axis].length <= 3)
    if (accepted) reconstructionCompleted = true
    return send(res, 200, { accepted, created: accepted, revision: game().revision, status: accepted ? 'accepted' : 'needs_review', meaning: accepted ? '사건 재구성이 수사 기록에 반영되었습니다.' : '전체 근거의 연결성을 다시 확인해 주세요.' })
  }
  if (parts[3] === 'characters' && parts[5] === 'select' && req.method === 'POST') return send(res, 200, game())
  if (parts[3] === 'chats' && req.method === 'GET') return send(res, 200, { sessionId, characterId: parts[4], messages: [] })
  if (parts[3] === 'ending' && req.method === 'GET') return send(res, 409, { detail: 'Ending unavailable' })
  return send(res, 200, game())
})

server.listen(port, '127.0.0.1', () => console.log(`mock-qa-server listening on http://127.0.0.1:${port}`))
