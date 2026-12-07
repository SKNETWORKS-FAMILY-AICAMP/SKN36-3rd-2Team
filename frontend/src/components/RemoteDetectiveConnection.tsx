import { useEffect, useState } from 'react'
import { Copy, Link2, Unplug } from 'lucide-react'

import {
  createDetectivePairing,
  getDetectiveRemoteStatus,
  revokeDetectivePairing,
  type DetectivePairing,
} from '../api/httpApi'

import styles from './DetectivePartner.module.css'

interface Props {
  sessionId: string
}

export default function RemoteDetectiveConnection({
  sessionId,
}: Props) {
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [consent, setConsent] = useState(false)
  const [pairing, setPairing] = useState<DetectivePairing | null>(null)
  const [expiresAt, setExpiresAt] = useState(0)
  const [remaining, setRemaining] = useState(0)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    getDetectiveRemoteStatus(sessionId)
      .then((result) => {
        if (active) setEnabled(result.enabled)
      })
      .catch(() => {
        if (active) {
          setEnabled(false)
          setError('MCP 연결 상태를 확인하지 못했습니다.')
        }
      })

    return () => {
      active = false
    }
  }, [sessionId])

  useEffect(() => {
    if (!pairing) return

    const tick = () => {
      const seconds = Math.max(
        0,
        Math.ceil((expiresAt - Date.now()) / 1000),
      )

      setRemaining(seconds)

      if (seconds === 0) {
        setPairing(null)
        setMessage('연결 코드가 만료되었습니다.')
      }
    }

    tick()

    const timer = window.setInterval(tick, 1000)

    return () => window.clearInterval(timer)
  }, [pairing, expiresAt])

  const generate = async () => {
    if (!enabled || !consent || busy) return

    setBusy(true)
    setError('')
    setMessage('')
    setPairing(null)

    try {
      const result = await createDetectivePairing(sessionId)

      setExpiresAt(Date.now() + result.expiresIn * 1000)
      setRemaining(result.expiresIn)
      setPairing(result)

      setMessage('ChatGPT 인증 화면에 연결 코드를 입력하세요.')
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : '연결 코드를 생성하지 못했습니다.',
      )
    } finally {
      setBusy(false)
    }
  }

  const revoke = async () => {
    if (busy) return

    setBusy(true)
    setError('')
    setMessage('')

    try {
      const result = await revokeDetectivePairing(sessionId)

      if (!result.revoked) {
        throw new Error('연결 해제를 확인하지 못했습니다.')
      }

      setPairing(null)
      setConsent(false)
      setRemaining(0)
      setMessage('이 게임 세션의 MCP 연결을 해제했습니다.')
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : '연결 해제에 실패했습니다.',
      )
    } finally {
      setBusy(false)
    }
  }

  const copy = async (value: string, label: string) => {
    try {
      await navigator.clipboard.writeText(value)
      setMessage(`${label} 복사 완료`)
    } catch {
      setMessage('자동 복사에 실패했습니다. 직접 복사해 주세요.')
    }
  }

  const timerText = [
    Math.floor(remaining / 60),
    remaining % 60,
  ].map((value) => String(value).padStart(2, '0')).join(':')

  return (
    <section
      className={styles.remote}
      aria-label="실시간 MCP 연결"
    >
      <h3>
        <Link2 size={18} />
        실시간 MCP 연결
      </h3>

      {enabled === null && (
        <small>연결 가능 여부를 확인하고 있습니다.</small>
      )}

      {enabled === false && (
        <p className={styles.notice}>
          현재 실시간 연결을 이용할 수 없습니다.
          위의 수사 기록 복사 기능을 사용해 주세요.
        </p>
      )}

      {enabled === true && (
        <>
          <p className={styles.description}>
            지원되는 ChatGPT 계정에서 MCP 서버를 등록하면
            현재 게임의 증거를 직접 조회할 수 있습니다.
          </p>

          <label className={styles.consent}>
            <input
              type="checkbox"
              checked={consent}
              disabled={busy}
              onChange={(e) => setConsent(e.target.checked)}
            />
            공개된 수사 증거를 외부 AI에 공유하는 데 동의합니다.
          </label>

          <button
            type="button"
            className="btn"
            disabled={!consent || busy}
            onClick={() => void generate()}
          >
            {busy ? '처리 중...' : '일회용 연결 코드 생성'}
          </button>

          {pairing && (
            <div className={styles.connection}>
              <label htmlFor="detective-mcp-url">
                MCP 서버 주소
              </label>

              <input
                id="detective-mcp-url"
                value={pairing.mcpUrl}
                readOnly
                onFocus={(e) => e.currentTarget.select()}
              />

              <button
                type="button"
                className="btn btn--sm"
                onClick={() => void copy(
                  pairing.mcpUrl, '서버 주소'
                )}
              >
                <Copy size={14} /> 주소 복사
              </button>

              <label htmlFor="detective-pairing-code">
                일회용 연결 코드 · {timerText}
              </label>

              <input
                id="detective-pairing-code"
                value={pairing.pairingCode}
                readOnly
                autoComplete="off"
                spellCheck={false}
                onFocus={(e) => e.currentTarget.select()}
              />

              <button
                type="button"
                className="btn btn--sm"
                onClick={() => void copy(
                  pairing.pairingCode, '연결 코드'
                )}
              >
                <Copy size={14} /> 연결 코드 복사
              </button>

              <a
                href="https://chatgpt.com/"
                target="_blank"
                rel="noopener noreferrer"
                referrerPolicy="no-referrer"
                className={styles.external}
              >
                ChatGPT 열기
              </a>

              <small>
                연결 코드는 채팅 메시지가 아닌
                MCP 인증 화면에만 입력하세요.
              </small>
            </div>
          )}

          <button
            type="button"
            className="btn btn--sm"
            onClick={() => void revoke()}
            disabled={busy}
          >
            <Unplug size={16} /> 연결 해제
          </button>
        </>
      )}

      {message && (
        <p className={styles.status} role="status">
          {message}
        </p>
      )}

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
