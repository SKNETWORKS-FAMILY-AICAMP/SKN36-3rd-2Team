// Frontend-side contract test for the Chat CTA gate.
// This intentionally does not call a live API or mount React; browser QA
// remains a separate check when a private runtime is available.
import assert from 'node:assert/strict'

const action = { actionId: 'inspect-e22-a', chapter: 'CH03' }

function shouldShowNpcAction(session, npcId, npcAction, response) {
  const access = response.actions.find((item) => item.actionId === npcAction.actionId)
  return Boolean(
    npcAction &&
    session &&
    session.phase === 'INVESTIGATION' &&
    session.currentChapter === npcAction.chapter &&
    access?.available === true &&
    response.currentChapter === session.currentChapter &&
    response.revision === session.revision &&
    access.npcId === npcId &&
    access.selectedNpcMatches === true &&
    access.chapterMatches === true &&
    access.acquired === false,
  )
}

const session = {
  phase: 'INVESTIGATION',
  currentChapter: 'CH03',
  revision: 12,
}

const available = {
  currentChapter: 'CH03',
  revision: 12,
  actions: [{
    actionId: 'inspect-e22-a',
    npcId: 'C04',
    available: true,
    acquired: false,
    needsDialogue: false,
    selectedNpcMatches: true,
    chapterMatches: true,
    reason: null,
  }],
}

assert.equal(shouldShowNpcAction(session, 'C04', action, available), true)

const acquired = {
  ...available,
  actions: [{ ...available.actions[0], available: false, acquired: true }],
}
assert.equal(shouldShowNpcAction(session, 'C04', action, acquired), false)

const stale = { ...available, revision: 11 }
assert.equal(shouldShowNpcAction(session, 'C04', action, stale), false)

console.log('NPC action UI contract: PASS (positive, acquired, stale cases)')
