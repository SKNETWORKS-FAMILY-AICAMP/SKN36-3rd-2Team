
export function hasFinalConsonant(value: string): boolean {
  const last = value.trim().slice(-1)
  if (!last) return false
  const code = last.charCodeAt(0)
  return code >= 0xac00 && code <= 0xd7a3 ? (code - 0xac00) % 28 !== 0 : false
}

export function withParticle(value: string, pair: '을(를)' | '이(가)' | '은(는)' | '으로(로)'): string {
  const [withConsonant, withoutConsonant] = pair.split('(')
  const open = withConsonant.endsWith('으로') ? '으로' : withConsonant
  const close = withoutConsonant?.replace(')', '') ?? ''
  if (pair === '으로(로)') {
    const last = value.trim().slice(-1)
    const code = last.charCodeAt(0)
    const rieul = last === 'ㄹ' || (code >= 0xac00 && code <= 0xd7a3 && (code - 0xac00) % 28 === 8)
    return `${value}${hasFinalConsonant(value) && !rieul ? '으로' : '로'}`
  }
  return `${value}${hasFinalConsonant(value) ? open : close}`
}
