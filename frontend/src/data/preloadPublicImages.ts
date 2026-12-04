import {
  fieldPlaces,
  fieldSubviews,
  floorMaps,
  backgroundUrl,
  zoomUrl,
} from './fieldScenes'

const scenes = [
  ...fieldPlaces,
  ...Object.values(fieldSubviews),
]

const asset = (path: string) =>
  `${import.meta.env.BASE_URL}assets/${path}`

const npcIds = Array.from(
  { length: 10 },
  (_, i) => `C${String(i + 1).padStart(2, '0')}`,
)

const urls = [...new Set([
  ...fieldPlaces.map(scene => backgroundUrl(scene.image)),

  ...npcIds.map(id => asset(`album/${id}.webp`)),
  ...npcIds.map(id => asset(`characters/${id}_calm.webp`)),

  asset('album/V01.webp'),
  asset('album/M01.webp'),
  asset('characters/V01_calm.webp'),

  ...scenes.map(scene => backgroundUrl(scene.image)),

  ...floorMaps.flatMap(floor =>
    floor.rooms.map(room => backgroundUrl(room.image))
  ),

  ...scenes.flatMap(scene =>
    scene.hotspots.flatMap(hotspot =>
      hotspot.zoom ? [zoomUrl(hotspot.zoom)] : []
    )
  ),
])]

let started = false

function preload(url: string): Promise<void> {
  return new Promise(resolve => {
    const image = new Image()

    image.decoding = 'async'
    image.fetchPriority = 'low'

    const finish = () => {
      clearTimeout(timer)
      image.onload = null
      image.onerror = null
      resolve()
    }

    const timer = window.setTimeout(finish, 15000)

    image.onload = finish
    image.onerror = finish
    image.src = url
  })
}

async function runQueue(): Promise<void> {
  let cursor = 0

  async function worker() {
    while (cursor < urls.length) {
      const url = urls[cursor++]
      await preload(url)
    }
  }

  await Promise.all(
    Array.from({ length: 3 }, () => worker())
  )
}

export function preloadPublicImages(): void {
  if (started) return
  started = true

  const run = () => {
    void runQueue()
  }

  if (typeof window.requestIdleCallback === 'function') {
    window.requestIdleCallback(run, { timeout: 1500 })
  } else {
    globalThis.setTimeout(run, 300)
  }
}
