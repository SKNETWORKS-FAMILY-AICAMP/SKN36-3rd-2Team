import { useState } from 'react'
import styles from './StoryEventOverlay.module.css'

interface Props {
  src: string
}

export default function StorySceneImage({ src }: Props) {
  const [failed, setFailed] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [attempt, setAttempt] = useState(0)

  const retry = () => {
    setFailed(false)
    setLoaded(false)
    setAttempt((value) => value + 1)
  }

  return (
    <figure className={styles.storyFigure}>
      {failed ? (
        <div className={styles.imageError} role="alert">
          <p>스토리 이미지를 불러오지 못했습니다.</p>
          <button
            type="button"
            className={styles.secondary}
            onClick={retry}
          >
            이미지 다시 불러오기
          </button>
        </div>
      ) : (
        <>
          {!loaded && (
            <p className={styles.imageLoading} role="status">
              사건 장면을 불러오는 중입니다.
            </p>
          )}

          <button
            type="button"
            className={styles.imageButton}
            aria-label={expanded ? '장면 이미지 축소' : '장면 이미지 확대'}
            aria-pressed={expanded}
            disabled={!loaded}
            onClick={() => setExpanded((value) => !value)}
          >
            <img
              key={attempt}
              src={src}
              alt="사건 기록의 장면 이미지"
              className={`${styles.storyImage} ${expanded ? styles.storyImageExpanded : ''}`}
              decoding="async"
              loading="eager"
              draggable={false}
              onLoad={() => setLoaded(true)}
              onError={() => {
                setLoaded(false)
                setFailed(true)
              }}
            />
          </button>

          {loaded && (
            <figcaption className={styles.imageCaption}>
              {expanded
                ? '이미지를 클릭하면 축소됩니다.'
                : '이미지를 클릭하면 확대됩니다.'}
            </figcaption>
          )}
        </>
      )}
    </figure>
  )
}
