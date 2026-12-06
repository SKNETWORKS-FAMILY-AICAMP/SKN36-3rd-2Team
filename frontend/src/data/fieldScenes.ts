// 공개 배경/확대 이미지와 화면 배치만 관리합니다.
// 이 ID는 프론트 화면용이며 서버 증거/해금 ID가 아닙니다.
export interface FieldAction {
  id: string
  label: string
}

export interface Hotspot {
  id: string
  label: string
  x: number
  y: number
  zoom?: string
  subview?: string
  placement?: 'navigation'
  labelSide?: 'left' | 'right' | 'center' | 'above' | 'before'
  actions?: FieldAction[]
}

export interface FieldScene {
  id: string
  name: string
  floor: string
  image: string
  hotspots: Hotspot[]
}

export const fieldPlaces: FieldScene[] = [
  { id: 'lobby', name: '1층 로비', floor: '1층', image: 'bg_lobby_optimized.webp', hotspots: [
    { id: 'sample-poster', label: '행사 포스터', x: 83, y: 48, labelSide: 'above', zoom: 'lobby_poster.webp', actions: [{ id: 'inspect-e24-a', label: '행사 촬영본 확인' }] },
    { id: 'sample-desk', label: '안내데스크', x: 72, y: 70, labelSide: 'center', subview: 'desk' },
    { id: 'sample-corridor', label: '복도 둘러보기', x: 48, y: 52, labelSide: 'center', subview: 'corridor' },
  ] },
  { id: 'stairs', name: '내부 계단', floor: '1층 ↔ 2층', image: 'bg_stairs.webp', hotspots: [
    { id: 'sample-rail', label: '계단 감지 센서', x: 88, y: 29, labelSide: 'before', zoom: 'stairs_rail.webp', actions: [{ id: 'inspect-sensor-record', label: '시설 센서 기록 조회' }] },
  ] },
  { id: 'records', name: '2층 기록실', floor: '2층', image: 'bg_records.webp', hotspots: [
    { id: 'sample-shelf', label: '문서 보관함', x: 23, y: 45, labelSide: 'center', zoom: 'records_shelf.webp', actions: [{ id: 'inspect-e13-a', label: '재단 기록 열람' }, { id: 'inspect-e27-a', label: '보관 문서 대조' }] },
    { id: 'sample-cabinet', label: '행정 자료 보관 구역', x: 72, y: 60, labelSide: 'center', subview: 'admin' },
  ] },
  { id: 'office', name: '신기범 사무실', floor: '2층', image: 'bg_office_optimized.webp', hotspots: [
    { id: 'sample-drawer', label: '책상 서랍', x: 72, y: 65, labelSide: 'right', zoom: 'office_drawer.webp' },
    { id: 'sample-pc', label: '컴퓨터 화면', x: 42, y: 30, labelSide: 'center', zoom: 'office_pc.webp', actions: [{ id: 'inspect-e20-a', label: '사무실 자료 조사' }, { id: 'inspect-e26-a', label: '파일 기록 조회' }, { id: 'inspect-e29-a', label: '보존 자료 확인' }] },
  ] },
  { id: 'security', name: '보안 통제실', floor: '1층', image: 'bg_security.webp', hotspots: [
    { id: 'sample-screen', label: '보안 기록 조회 단말', x: 81, y: 42, labelSide: 'center', zoom: 'security_monitor.webp', actions: [{ id: 'inspect-e21-a', label: '출입카드 기록 조사' }, { id: 'inspect-emergency-door-record', label: '비상문 기록 조회' }, { id: 'inspect-e25-b', label: '통합 관제 기록 조회' }] },
    { id: 'sample-exit', label: '2층 북측 비상계단으로 이동', x: 50, y: 86, subview: 'exit', placement: 'navigation' },
  ] },
  { id: 'album', name: '옛 교실·졸업앨범실', floor: '1층', image: 'bg_albumroom.webp', hotspots: [
    { id: 'sample-album', label: '앨범 보관함', x: 17, y: 35, labelSide: 'right', zoom: 'album_cabinet.webp', actions: [{ id: 'inspect-e11-a', label: '앨범 원본 조사' }] },
    { id: 'sample-student', label: '학생회 자료 구역', x: 75, y: 55, labelSide: 'center', subview: 'student' },
  ] },
  { id: 'counsel', name: '상담실', floor: '1층', image: 'bg_counsel.webp', hotspots: [] },
]

export const fieldSubviews: Record<string, FieldScene> = {
  desk: { id: 'desk', name: '안내데스크', floor: '1층', image: 'bg_desk.webp', hotspots: [
    { id: 'sample-ledger', label: '접수 장부', x: 62, y: 69, labelSide: 'center', zoom: 'desk_ledger.webp', actions: [{ id: 'inspect-e19-a', label: '접수 기록 조사' }] },
  ] },
  corridor: { id: 'corridor', name: '1층 복도', floor: '1층', image: 'bg_corridor.webp', hotspots: [] },
  admin: { id: 'admin', name: '행정 자료 보관 구역', floor: '2층', image: 'bg_admin.webp', hotspots: [
    { id: 'sample-admin-box', label: '문서함', x: 54, y: 60, labelSide: 'center', zoom: 'admin_box.webp', actions: [{ id: 'inspect-e14-a', label: '학적 관련 기록 조사' }, { id: 'inspect-e18-a', label: '우편 접수 기록 조사' }] },
  ] },
  student: { id: 'student', name: '학생회 자료 구역', floor: '1층', image: 'bg_council.webp', hotspots: [
    { id: 'sample-student-box', label: '보관함', x: 46, y: 61, labelSide: 'center', zoom: 'council_box.webp', actions: [{ id: 'inspect-e12-a', label: '학생회 회람 자료 조사' }] },
  ] },
  exit: { id: 'exit', name: '북측 비상계단', floor: '2층', image: 'bg_emergency.webp', hotspots: [] },
}

export interface MapRoom {
  name: string
  image: string
  place?: string
  description?: string
  rect: [number, number, number, number]
}
export const floorMaps: { name: string; rooms: MapRoom[] }[] = [
  { name: '1층', rooms: [
    { name: '행사장', image: 'bg_hall.webp', description: '동창회 장소 · 구조 안내', rect: [3, 9, 73, 28] },
    { name: '옛 교실·졸업앨범실', image: 'bg_albumroom.webp', place: 'album', rect: [3, 39, 35, 15] },
    { name: '상담실', image: 'bg_counsel.webp', place: 'counsel', rect: [41, 39, 35, 15] },
    { name: '계단', image: 'bg_stairs.webp', place: 'stairs', rect: [79, 9, 18, 43] },
    { name: '엘리베이터', image: 'bg_elevator.webp', description: '층간 이동 시설', rect: [79, 54, 18, 14] },
    { name: '로비', image: 'bg_lobby_optimized.webp', place: 'lobby', rect: [3, 56, 73, 22] },
    { name: '보안 통제실', image: 'bg_security.webp', place: 'security', rect: [3, 80, 21, 16] },
    { name: '안내데스크', image: 'bg_desk.webp', description: '로비에서 살펴볼 수 있는 세부 공간', rect: [26, 80, 20, 16] },
    { name: '후문', image: 'bg_backdoor.webp', description: '구조 안내', rect: [79, 80, 18, 16] },
  ] },
  { name: '2층', rooms: [
    { name: '신기범 사무실', image: 'bg_office_optimized.webp', place: 'office', rect: [3, 9, 32, 40] },
    { name: '기록실', image: 'bg_records.webp', place: 'records', rect: [37, 9, 35, 26] },
    { name: '계단', image: 'bg_stairs.webp', place: 'stairs', rect: [75, 9, 22, 41] },
    { name: '면담실', image: 'bg_meeting.webp', place: 'interview', rect: [37, 38, 35, 26] },
    { name: '비품실', image: 'bg_supply.webp', description: '구조 안내', rect: [3, 52, 32, 20] },
    { name: '엘리베이터', image: 'bg_elevator.webp', description: '층간 이동 시설', rect: [75, 53, 22, 17] },
    { name: '비상계단', image: 'bg_emergency.webp', description: '2층 북측 비상계단 · 층간 이동 시설', rect: [3, 75, 32, 21] },
    { name: '화장실', image: 'bg_restroom.webp', description: '구조 안내', rect: [37, 67, 35, 29] },
  ] },
  { name: '지하층', rooms: [
    { name: '창고', image: 'bg_storage.webp', description: '일반 출입 불가 · 구조 안내', rect: [6, 12, 88, 48] },
    { name: '설비실', image: 'bg_utility.webp', description: '일반 출입 불가 · 구조 안내', rect: [6, 63, 88, 33] },
  ] },
]

export const backgroundUrl = (file: string) => `${import.meta.env.BASE_URL}assets/backgrounds/${file}`
export const zoomUrl = (file: string) => `${import.meta.env.BASE_URL}assets/zoom/${file}`
