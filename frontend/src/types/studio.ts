// Contratos do Studio IA (espelham backend/app/services/studio).

export interface Option {
  value: string
  label: string
}

export interface StudioOptions {
  objectives: Option[]
  tones: Option[]
  styles: (Option & { available: boolean })[]
  durations: number[]
  aspect_ratios: string[]
  layouts: Option[]
  characters: (Option & { world: string | null })[]
  props: (Option & { world: string | null })[]
  world_casts: Record<string, { characters: string[]; props: string[] }>
  transitions: string[]
  script_provider: string
  gemini_configured: boolean
  paid_generation_enabled: boolean
  require_script_approval: boolean
  max_duration_seconds: number
  caption_styles: { key: string; label: string }[]
  default_caption_style: string
  voice: { voice: string; downloaded: boolean }
  themes: (Option & { group: 'theme' | 'world' })[]
  voices: { value: string; label: string; downloaded: boolean; available: boolean }[]
  speeds: { value: number; label: string }[]
  default_voice: string
  musics: Option[]
  music_volumes: Option[]
  default_music: string
  music_folder: string
  story: StoryOptions
  looks: LookOptions
  diorama: {
    worlds: Option[]
    times: Option[]
    weathers: Option[]
    kinds: Option[]
    places: Option[]
    actions: Option[]
    feels: Option[]
    max_scenes: number
    max_plots: number
  }
  brick: {
    voices: Option[]
    cams: Option[]
    parts: Option[]
    min_seconds: number
    max_seconds: number
    max_shots: number
  }
  novela: {
    min_seconds: number
    max_seconds: number
    credits_by_duration: Record<string, number>
    max_words: number
    moods: Option[]
  }
}

/** Frutas realistas: conta do Google Flow vista na última vez que a janela abriu. */
export interface FlowStatus {
  available: boolean
  connected: boolean
  credits: number | null
  checked_at: string | null
  busy: boolean
  signing_in: boolean
  error: string | null
}

export interface NovelaScene {
  summary: string
  /** Texto na tela no começo da cena: quem é quem, quanto tempo passou. */
  context: string
  left: string
  right: string
  mood: string
  lines: { who: string; text: string }[]
  seconds: number
  /** Chave do arquivo já gerado (muda quando o conteúdo muda). */
  image: string | null
  clip: string | null
  problem: string | null
}

export interface Novela {
  title: string
  premise: string
  part: number
  cast: { id: string; name: string; fruit: string; image: string | null }[]
  scenes: NovelaScene[]
  seconds: number
  missing_images: number
  missing_clips: number
  credits: number
  clip_cost: number
}

/** Boneco 3D: um plano de câmera de uma fala (os demais campos vão e voltam sem mudar). */
export interface BrickShot {
  cam: string
  [key: string]: unknown
}

export interface BrickLine {
  who: string
  /** ``|`` marca onde a câmera corta: um plano por trecho. */
  text: string
  shots: BrickShot[]
  pause: number
}

export interface Brick {
  title: string
  premise: string
  style: string
  narrator_is: string | null
  narrator_voice: string
  cast: { id: string; name: string; voice: string }[]
  giant: string | null
  objects: string[]
  lines: BrickLine[]
  seconds: number
}

/** Andamento da criação em segundo plano (história inteira ou uma parte). */
export interface CreationState {
  status: 'idle' | 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  progress: number
  message: string | null
  error: string | null
}

/** Fase D-2: maquete 3D (cenas validadas por ``diorama.normalize``). */
export interface DioramaScene {
  type: 'gancho' | 'pedaco' | 'momento' | 'total' | 'pergunta'
  narration: string
  time: string
  weather: string
  lines?: { text: string; color: string; big: boolean }[]
  kind?: string
  name?: string
  detail?: string
  value?: number
  place?: string | number
  acts?: DioramaAct[]
  /** Lugar desenhado pela IA (sem ele, vem do catálogo de reserva). */
  set?: Record<string, unknown>
  about?: string
  tag?: string
  chips?: string[]
  text?: string
}

/** O que um personagem faz a partir do trecho ``part`` da narração (separados por ``|``). */
export interface DioramaAct {
  who: string
  do: string
  feel: string
  part: number
}

/** Fase D-3: personagem desenhado pela IA para a história (``body`` é o projeto 3D dele). */
export interface DioramaMember {
  id: string
  name: string
  about: string
  body: Record<string, unknown>
}

export interface Diorama {
  title: string
  world: string
  cast?: DioramaMember[]
  /** Paisagem desenhada pela IA. */
  scenery?: Record<string, unknown> | null
  counter: { label: string; prefix: string; note: string }
  scenes: DioramaScene[]
  seed: number
}

export interface ImprovedStory {
  title: string
  story: string
  changes: string[]
  facts: string[]
  why_world: string
}

/** Fase V-2: valores aceitos na aparência dos personagens montados. */
export interface LookOptions {
  age: string[]
  gender: string[]
  skin: number[]
  skin_colors: string[]
  face: string[]
  eyes: string[]
  hair: string[]
  hair_color: string[]
  hair_colors: Record<string, string>
  top: string[]
  bottom: string[]
  color: string[]
  colors: Record<string, string>
  extras: string[]
}

export interface Look {
  age: string
  gender: string
  skin: number
  face: string
  eyes: string
  hair: string
  hair_color: string
  top: string
  top_color: string
  bottom: string
  bottom_color: string
  shoes_color: string
  extras: string[]
}

export interface CastView {
  key: string
  name: string
  description: string
  custom: boolean
  look: Look | null
  label: string
}

export interface StoryOptions {
  line_layouts: Option[]
  emotions: Option[]
  sfx: Option[]
  locations: Option[]
  default_cast: StoryCastMember[]
  default_narrator_voice: string
  times: Option[]
  weathers: Option[]
}

export interface StoryCastMember {
  key: string
  name: string
  character: string
  voice: string
  description?: string
}

export interface StoryLine {
  speaker: string
  layout: 'dialogue' | 'phone_message' | 'prop_focus' | string
  text: string
  show?: string[]
  emotions?: Record<string, string>
  sfx?: string[]
  on_screen?: string
  message?: string
  contact?: string
  clock?: string
  prop?: string
}

export interface StoryBeat {
  id?: string
  location: string
  place?: string | null
  time?: string
  weather?: string
  lines: StoryLine[]
}

export interface StoryPlace {
  id: string
  name: string
  description: string
  variant?: number
}

export interface PlaceStatus {
  id: string
  name: string
  art: string
  status: 'ready' | 'drawing' | 'pending' | 'failed'
  error: string | null
}

export interface StoryAnalysis {
  summary: string
  genre: string
  mood: string
  setting: string
  characters: { name: string; gender: string; role: string; description: string }[]
  conflict: string
  missing: string[]
  ideas: string[]
  scene_plan: string[]
}

export interface Story {
  series: string
  episode: {
    number: number | null
    title: string
    next: string
    cta: string
  } | null
  cast: StoryCastMember[]
  narrator_voice: string
  places?: StoryPlace[]
  beats: StoryBeat[]
}

export interface RenderState {
  music: string
  music_volume: string
  sfx: boolean
  voice: string
  speed: number
  theme: string
  theme_resolved: string
  world: string | null
  status: 'idle' | 'queued' | 'rendering' | 'completed' | 'failed' | 'cancelled'
  progress: number
  message: string | null
  error: string | null
  caption_style: string
  has_video: boolean
  video_duration_seconds: number | null
  rendered_at: string | null
  outdated: boolean
}

/** Link de vídeo → história (Fase H-2): baixar, transcrever, olhar cenas e escrever. */
export interface LinkState {
  status: 'idle' | 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  progress: number
  message: string | null
  error: string | null
  url: string | null
  mode: 'retell' | 'inspired'
  source_title: string | null
  source_channel: string | null
  source_duration: number | null
  has_transcript: boolean
  summary: string | null
}

export interface Claim {
  text: string
  source_reference_ids: string[]
  confidence: 'corroborated' | 'single_source' | 'unverified' | 'user_provided' | string
}

export interface ScriptBlock {
  id: string
  role: 'hook' | 'context' | 'explanation' | 'impact' | 'closing'
  narration: string
  on_screen_text: string | null
  estimated_seconds: number
  claims: Claim[]
  uncertainty: string | null
}

export interface Script {
  kind?: 'story' | 'diorama' | 'brick' | 'novela'
  novela?: Novela
  brick?: Brick
  diorama?: Diorama
  improved?: ImprovedStory | null
  story?: Story
  analysis?: StoryAnalysis | null
  title: string
  provider: string
  generated_at: string
  edited_at?: string
  notes: string[]
  blocks: ScriptBlock[]
}

export interface SourceRef {
  id: string
  position: number
  kind: string
  url: string | null
  publisher: string | null
  title: string
  published_at: string | null
  excerpt: string | null
}

export interface Scene {
  id: string
  scene_index: number
  block_id: string | null
  duration_seconds: number
  narration_text: string
  visual_description: string
  on_screen_text: string | null
  transition: string | null
  layout: string
  asset_requirements: string[]
  source_reference_ids: string[]
  asset_status: string
  render_status: string
  location: string | null
}

export interface AnimationProject {
  id: string
  title: string
  input_type: string
  status: string
  objective: string
  visual_style: string
  aspect_ratio: string
  target_duration_seconds: number
  tone: string
  sensitive: boolean
  brief_text: string | null
  sources: SourceRef[]
  script: Script | null
  script_approved_at: string | null
  script_problems: string[]
  script_warnings: string[]
  story_seconds: number | null
  places?: PlaceStatus[]
  cast?: CastView[]
  scenes: Scene[]
  scene_problems: string[]
  total_scene_seconds: number
  estimated_cost_usd: number
  render: RenderState
  link: LinkState | null
  creation: CreationState | null
  created_at: string
}

export interface AnimationListItem {
  id: string
  title: string
  status: string
  input_type: string
  target_duration_seconds: number
  scene_count: number
  source_count: number
  script_approved: boolean
  sensitive: boolean
  render_status: string
  has_video: boolean
  created_at: string
}
