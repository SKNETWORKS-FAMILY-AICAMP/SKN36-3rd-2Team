import { useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Settings } from 'lucide-react'
import { useGameSettings, type TextSpeed } from '../store/gameSettings'
import { activateAudio, playCue } from '../lib/gameAudio'
import styles from './GameSettingsButton.module.css'

export default function GameSettingsButton({ className = '', iconOnly = false }: { className?: string; iconOnly?: boolean }) {
  const [open, setOpen] = useState(false)
  return <>
    <button type="button" className={`btn btn--sm ${className}`} aria-label="환경 설정" aria-haspopup="dialog"
      aria-expanded={open} onClick={() => setOpen(true)}>
      <Settings size={16} aria-hidden="true" />{!iconOnly && <span>설정</span>}
    </button>
    {open && createPortal(<SettingsDialog onClose={() => setOpen(false)} />, document.body)}
  </>
}

function SettingsDialog({ onClose }: { onClose: () => void }) {
  const prefs = useGameSettings()
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const [preview, setPreview] = useState('')
  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
    return () => { if (dialog?.open) dialog.close() }
  }, [])
  const test = async () => {
    activateAudio()
    const played = await playCue('evidence')
    setPreview(played ? '효과음 재생' : '재생할 수 없습니다. 음소거 또는 브라우저 설정을 확인하세요.')
  }
  return <dialog ref={ref} className={styles.dialog} aria-labelledby={titleId}
    onCancel={(event) => { event.preventDefault(); onClose() }}
    onClick={(event) => { if (event.target === event.currentTarget) onClose() }}>
    <div className={styles.body}>
      <header className={styles.head}>
        <div><small>CASE 001 · 환경 설정</small><h2 id={titleId} className="serif">게임 설정</h2></div>
        <button className="btn btn--sm" type="button" onClick={onClose}>닫기</button>
      </header>
      <label className={styles.check}><input type="checkbox" checked={prefs.muted}
        onChange={(e) => prefs.update({ muted: e.target.checked })} /> 전체 음소거</label>
      <fieldset>
        <legend>배경 음악</legend>
        <label className={styles.check}><input type="checkbox" checked={prefs.musicEnabled}
          onChange={(e) => { prefs.update({ musicEnabled: e.target.checked }); activateAudio() }} /> BGM 사용</label>
        <label className={styles.range}>BGM 음량 <output>{prefs.musicVolume}%</output>
          <input type="range" min="0" max="100" value={prefs.musicVolume}
            onChange={(e) => prefs.update({ musicVolume: Number(e.target.value) })} />
        </label>
      </fieldset>
      <fieldset>
        <legend>효과음</legend>
        <label className={styles.check}><input type="checkbox" checked={prefs.effectsEnabled}
          onChange={(e) => prefs.update({ effectsEnabled: e.target.checked })} /> 효과음 사용</label>
        <label className={styles.range}>효과음 음량 <output>{prefs.effectsVolume}%</output>
          <input type="range" min="0" max="100" value={prefs.effectsVolume}
            onChange={(e) => prefs.update({ effectsVolume: Number(e.target.value) })} />
        </label>
        <button type="button" className="btn btn--sm" disabled={prefs.muted || !prefs.effectsEnabled || prefs.effectsVolume === 0}
          onClick={() => void test()}>효과음 미리 듣기</button>
        {preview && <p role="status" className={styles.help}>{preview}</p>}
      </fieldset>
      <fieldset>
        <legend>텍스트</legend>
        <label className={styles.select}>스토리·면담 대사 속도
          <select value={prefs.textSpeed} onChange={(e) => prefs.update({ textSpeed: e.target.value as TextSpeed })}>
            <option value="slow">느리게</option><option value="normal">보통</option>
            <option value="fast">빠르게</option><option value="instant">즉시 표시</option>
          </select>
        </label>
        <p className={styles.help}>대사를 클릭하면 전체 문장을 즉시 읽을 수 있습니다.</p>
      </fieldset>
      <footer className={styles.footer}>
        <span>이 기기에 자동 저장됩니다.</span>
        <button type="button" className="btn btn--sm" onClick={() => { prefs.reset(); setPreview('') }}>기본값 복원</button>
      </footer>
    </div>
  </dialog>
}
