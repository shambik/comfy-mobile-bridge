import React, { useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ArrowDown, ArrowUp, AudioLines, BrainCircuit, Check, ChevronDown, ChevronLeft, ChevronsDownUp, ChevronsUpDown, Clapperboard, Combine, Copy, Download, Folder, FolderPlus, Gauge, Image as ImageIcon, Link2, LoaderCircle, Lock, Mic, Minus, Move, Pencil, Play, Plus, Power, RefreshCw, Route, Search, Send, ShieldAlert, SlidersHorizontal, Sparkles, Square, Terminal, Trash2, Upload, X, Zap, Users, Wand2 } from 'lucide-react'
import './styles.css'
import { ProductionStudio } from './production'
import { AppModal, useAppModal, type AppModalRequest } from './app-modal'
import { FeedbackToast, useFeedback } from './feedback'
import { BotImagesPage } from './bot-images'
import { PostProcessSheet, POST_METHOD_LABELS, canAddH3Detail, type PostSheetOperation, type PostOptions } from './post-process'
import { VideoEditSheet } from './video-edit'
import { SwapSheet } from './swap'
import { skinJobTag, skinTierLabel } from './skinLabels'

type Mode = 'text' | 'frames' | 'reference' | 'opening' | 'closing' | 'lip_sync' | 'interpolate' | 'upscale' | 'swap' | 'edit'
type Engine = 'turbo' | 'standard' | 'spectrum' | 'fused_sla' | 'ltx' | 'singularity' | 'pika' | 'omni' | 'post' | 'swap'
type LtxRecipe = 'app' | 'official'
type PikaSpeed = 'direct' | 'turbo4'
type SkinTier = 'skin_god' | 'skin_balanced' | 'skin_max' | 'skin_app'
type SkinMegapixels = 0.8 | 1 | 1.5   // 0.8: 15 s long-take parts (issue #95) and single jobs up to 15 s (issue #97)
type OmniMegapixels = 0.6 | 1 | 1.5
type LongTakeContinuity = 'visual' | 'hard'
type SkinOptions = { model: 'pruned' | 'full' | 'base' | 'prism'; speed_lora: 'tier' | 'ema600' | 'ref8' | 'ref_v01' | 'pika' | 'none'; flow?: 't8' | 'pika'; ref_size?: 'max' | 'match'; speed_strength: number; people_strength: number; shift_video: number; shift_audio: number; scheduler: 'beta' | 'beta57' | 'native_flow'; tail_steps: number; parts?: LongTakeParts; continuity?: LongTakeContinuity; part_seconds?: LongTakePartSeconds; ref_roles?: ReferenceRole[]; ref_crops?: (ReferenceCrop | null)[]; part_cuts?: PartCut[] }
// Issue #91: how each long-take part starts: continue, a hard cut, or a cut back to the wide (automatic master frame).
type PartCut = 'continue' | 'cut' | 'cutback'
// Issue #86: per reference picture, its role and an optional marked area [x, y, w, h] (0-1).
type ReferenceRole = 'full' | 'face' | 'layout'
type ReferenceCrop = [number, number, number, number]
// Singularity long take (issue #65): continuous parts through Context-Loop; 1 = one normal pass. Issue #84: up to 9
// parts (more than 3 run as batches of 3 inside the job) of 5, 7 or 10 s (7 and 10 s get the memory nodes).
type LongTakeParts = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9
type LongTakePartSeconds = 5 | 7 | 10 | 15
type LtxQuality = 'balanced' | 'high'
type LtxReferenceModel = '2.5' | '2.3'
type FusedWorkflow = 'direct' | 'i2v_fl2v' | 'ref2va' | 'ref2va_multiref' | 'derope' | 'dyrope'
type Encoder = 'native' | 'clipproj'
type TurboProfile = 'v1' | 'v4'
type AttentionMode = 'standard' | 'sage' | 'sla' | 'sage_sla' | 'int8'
type Resolution = '512x288' | '736x416' | '864x480' | '768x768' | '1024x768' | '768x1024' | '1344x768' | '768x1344'
type Status = 'queued' | 'starting' | 'running' | 'verifying' | 'completed' | 'failed' | 'canceled'
type Phase = 'queued' | 'starting' | 'sampling' | 'processing' | 'verifying' | 'completed' | 'failed' | 'canceled'
type Page = 'studio' | 'production' | 'comfy' | 'video_vault' | 'h3_still' | 'bot_images'
type RuntimeMetadata = {
  swap?: { window_now?: number }   // character swap: the window being sampled
  long_take?: { run: string; parts: number; saved?: number }   // Context-Loop long take: parts saved so far
  spill?: { active?: boolean; longest_seconds?: number }   // the spill rules (issue #82): GPU busy but starved
  spill_rules?: { step_limit_seconds?: number; no_limits?: boolean; canceled?: string }
  captured_at?: string
  capture_error?: string
  bridge?: { python?: string; pid?: number }
  comfy?: {
    version?: string; commit?: { commit?: string; branch?: string; dirty?: boolean }; root?: string;
    python?: string; python_version?: string; pytorch?: string; cuda?: string; host?: string; port?: number;
    argv?: string[]; command_line?: string; prompt_id?: string;
    packages?: { name?: string; installed?: string; required?: string }[]
  }
  devices?: { name?: string; type?: string; vram_total?: number; vram_free?: number }[]
  job?: Record<string, unknown>
  workflow?: { builder?: string; node_count?: number; node_classes?: string[]; nodes?: { id: string; class_type: string; inputs: Record<string, unknown> }[]; nodes_note?: string }
}
type JobSourceAsset = { field: string; kind: string; name: string; url: string }
type Job = {
  id: string; prompt: string; mode: Mode; duration: number; audio_start?: number; status: Status; progress: number;
  engine: Engine; workflow_variant?: FusedWorkflow | string; turbo_profile?: TurboProfile; attention_mode?: AttentionMode | string; ltx_reference_model?: LtxReferenceModel | null; ltx_sharp_decode?: boolean | number; ltx_calm_sampler?: boolean | number; skin_options_json?: string | null; ltx_recipe?: string | null; post_options?: PostOptions | null; encoder: Encoder; steps: number; width: number; height: number; megapixels?: number; aspect_ratio?: string; seed?: string; position?: number;
  phase?: Phase; step?: number; total_steps?: number; eta_seconds?: number | null;
  error?: string; video_url?: string; video_filename?: string; created_at: string; started_at?: string; finished_at?: string;
  metrics?: { generation_seconds?: number; ffprobe?: { streams?: { codec_type?: string; width?: number; height?: number }[] } }; runtime?: RuntimeMetadata | null; runtime_details?: boolean;
  swap_options?: { windows?: number; steps?: number; card?: { kind?: string; tags?: string[]; variant?: string };
    graph?: { set?: Record<string, unknown>; add?: Record<string, { class_type?: string; inputs?: Record<string, unknown> }> } } | null; no_audio?: boolean; no_limits?: boolean; source_assets?: JobSourceAsset[];
}

type SequenceKind = 'connected' | 'history'
type Sequence = {
  id: string; kind: SequenceKind; title: string; status: Status; position: number;
  engine?: Engine | null; encoder?: Encoder | null; steps?: number | null;
  width?: number | null; height?: number | null; duration?: number | null;
  progress: number; phase: string; current_item: number; total_items: number;
  eta_seconds?: number | null; error?: string; video_url?: string;
  created_at: string; started_at?: string; finished_at?: string;
  metrics?: { assembly_seconds?: number; source_durations?: number[] };
  items?: { item_index: number; prompt?: string; status: string }[];
}

const modes: { id: Mode; label: string; hint: string }[] = [
  { id: 'text', label: 'טקסט בלבד', hint: 'רעיון הופך לסרטון' },
  { id: 'frames', label: 'I2V', hint: 'פריים פותח · פריים סוגר אופציונלי' },
  { id: 'reference', label: 'רפרנס', hint: 'זהות וסגנון מהתמונה' },
  { id: 'lip_sync', label: 'דיבוב', hint: 'אודיו מדויק · פריים פותח אופציונלי' },
]

type Aspect = '1:1' | '4:3' | '3:4' | '16:9' | '9:16'
type ResolutionOption = { id: Resolution; label: string; hint: string; width: number; height: number; aspect: Aspect; megapixels: number }
const resolutions: ResolutionOption[] = [
  { id: '512x288', label: 'חסכוני', hint: '512×288 · 0.15MP', width: 512, height: 288, aspect: '16:9', megapixels: 0.15 },
  { id: '736x416', label: 'מאוזן', hint: '736×416 · 0.31MP', width: 736, height: 416, aspect: '16:9', megapixels: 0.31 },
  { id: '864x480', label: 'גבוה', hint: '864×480 · 0.41MP', width: 864, height: 480, aspect: '16:9', megapixels: 0.41 },
  { id: '768x768', label: 'ריבוע טבעי', hint: '768×768 · 0.56MP', width: 768, height: 768, aspect: '1:1', megapixels: 0.56 },
  { id: '1024x768', label: '4:3 טבעי', hint: '1024×768 · 0.75MP', width: 1024, height: 768, aspect: '4:3', megapixels: 0.75 },
  { id: '768x1024', label: '3:4 טבעי', hint: '768×1024 · 0.75MP', width: 768, height: 1024, aspect: '3:4', megapixels: 0.75 },
  { id: '1344x768', label: '16:9 טבעי', hint: '1344×768 · 1.03MP', width: 1344, height: 768, aspect: '16:9', megapixels: 1.03 },
  { id: '768x1344', label: '9:16 טבעי', hint: '768×1344 · 1.03MP', width: 768, height: 1344, aspect: '9:16', megapixels: 1.03 },
]
const aspectOptions: Aspect[] = ['1:1', '4:3', '3:4', '16:9', '9:16']
const MUTATION_TIMEOUT_MS = 120_000
const LIP_SYNC_PRETRIM_THRESHOLD_BYTES = 2 * 1024 * 1024

async function copyTextToClipboard(value: string): Promise<void> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value)
      return
    }
  } catch {
    // Clipboard API access is unavailable on many phones over plain LAN HTTP.
    // Fall through to the legacy DOM copy path in that case.
  }

  const textarea = document.createElement('textarea')
  textarea.value = value
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.top = '0'
  textarea.style.left = '-9999px'
  textarea.style.opacity = '0'
  document.body.appendChild(textarea)
  textarea.focus()
  textarea.select()
  textarea.setSelectionRange(0, textarea.value.length)
  try {
    if (!document.execCommand('copy')) throw new Error('Clipboard copy was rejected')
  } finally {
    textarea.remove()
  }
}

function dimensionsFor(aspect: Aspect, megapixels: number) {
  const ratios: Record<Aspect, number> = { '1:1': 1, '4:3': 4 / 3, '3:4': 3 / 4, '16:9': 16 / 9, '9:16': 9 / 16 }
  const ratio = ratios[aspect]
  const width = Math.max(256, Math.round(Math.sqrt(megapixels * 1_000_000 * ratio) / 32) * 32)
  const height = Math.max(256, Math.round(Math.sqrt(megapixels * 1_000_000 / ratio) / 32) * 32)
  return { width, height, id: `${width}x${height}` as Resolution }
}

type BrowserAudioContextConstructor = new () => AudioContext

type PreparedLipSyncAudio = { file: File; pretrimmed: boolean }

async function prepareLipSyncAudio(file: File, startSeconds: number, durationSeconds: number): Promise<PreparedLipSyncAudio> {
  // Large WAV uploads are needlessly expensive over a relayed Tailscale path.
  // Decode and send only the requested window when the browser can do so; on
  // older browsers, preserve the original upload and let the bridge trim it.
  if (file.size <= LIP_SYNC_PRETRIM_THRESHOLD_BYTES && startSeconds <= 0.01) {
    return { file, pretrimmed: false }
  }
  const AudioContextCtor = (window.AudioContext || (window as Window & { webkitAudioContext?: BrowserAudioContextConstructor }).webkitAudioContext) as BrowserAudioContextConstructor | undefined
  if (!AudioContextCtor) return { file, pretrimmed: false }
  const context = new AudioContextCtor()
  try {
    const decoded = await context.decodeAudioData(await file.arrayBuffer())
    const sampleRate = decoded.sampleRate
    const startFrame = Math.max(0, Math.floor(startSeconds * sampleRate))
    const frameCount = Math.max(1, Math.ceil(durationSeconds * sampleRate))
    const channelCount = Math.max(1, Math.min(2, decoded.numberOfChannels))
    const dataBytes = frameCount * channelCount * 2
    const wav = new ArrayBuffer(44 + dataBytes)
    const view = new DataView(wav)
    const writeText = (offset: number, value: string) => Array.from(value).forEach((character, index) => view.setUint8(offset + index, character.charCodeAt(0)))
    writeText(0, 'RIFF'); view.setUint32(4, 36 + dataBytes, true); writeText(8, 'WAVE')
    writeText(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true)
    view.setUint16(22, channelCount, true); view.setUint32(24, sampleRate, true)
    view.setUint32(28, sampleRate * channelCount * 2, true); view.setUint16(32, channelCount * 2, true)
    view.setUint16(34, 16, true); writeText(36, 'data'); view.setUint32(40, dataBytes, true)
    const channels = Array.from({ length: channelCount }, (_, index) => decoded.getChannelData(Math.min(index, decoded.numberOfChannels - 1)))
    let offset = 44
    for (let frame = 0; frame < frameCount; frame += 1) {
      const sourceFrame = startFrame + frame
      for (const channel of channels) {
        const source = sourceFrame < channel.length ? channel[sourceFrame] : 0
        const sample = Math.max(-1, Math.min(1, source))
        view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true)
        offset += 2
      }
    }
    const stem = file.name.replace(/\.[^.]+$/, '') || 'audio'
    return { file: new File([wav], `${stem}_segment.wav`, { type: 'audio/wav' }), pretrimmed: true }
  } catch {
    return { file, pretrimmed: false }
  } finally {
    await context.close().catch(() => undefined)
  }
}

type LibraryFolder = { id: string; project_id: string; name: string }
type LibraryProject = { id: string; name: string; asset_count: number; folders: LibraryFolder[] }
type AssetAssignment = { source_type: 'job'|'sequence'; source_id: string; project_id: string; project_name: string; folder_id?: string|null; folder_name?: string|null; filename?: string|null }
type AssetLibrary = { root: string; projects: LibraryProject[]; assignments: AssetAssignment[] }
type ResultAsset =
  | { kind: 'job'; id: string; created_at: string; job: Job }
  | { kind: 'sequence'; id: string; created_at: string; sequence: Sequence }

type Preferences = {
  engine: Engine
  encoder: Encoder
  turboProfile: TurboProfile
  attentionMode: AttentionMode
  ltxQuality: LtxQuality
  ltxReferenceModel: LtxReferenceModel
  ltxRecipe: LtxRecipe
  pikaSpeed: PikaSpeed
  omniMegapixels: OmniMegapixels
  ltxSharpDecode: boolean
  ltxCalmSampler: boolean
  turboSteps: number
  fusedSlaSteps: number
  fusedWorkflow: FusedWorkflow
  skinTier: SkinTier
  skinMegapixels: SkinMegapixels
  skinSteps: number
  skinOptions: SkinOptions
  standardSteps: number
  spectrumSteps: number
  resolution: Resolution
  aspect: Aspect
  megapixels: number
}

// Mirrors backend/generation.py SKIN_OPTION_DEFAULTS (the pack's own settings).
const SKIN_OPTION_DEFAULTS: SkinOptions = { model: 'pruned', speed_lora: 'tier', flow: 't8', speed_strength: 1, people_strength: 1, shift_video: 12, shift_audio: 3, scheduler: 'beta', tail_steps: 0 }
const defaultPreferences: Preferences = { engine: 'turbo', encoder: 'native', turboProfile: 'v1', attentionMode: 'standard', ltxQuality: 'balanced', ltxRecipe: 'app', pikaSpeed: 'direct', omniMegapixels: 1.5, ltxReferenceModel: '2.5', ltxSharpDecode: false, ltxCalmSampler: false, turboSteps: 4, fusedSlaSteps: 4, fusedWorkflow: 'direct', skinTier: 'skin_god', skinMegapixels: 1, skinSteps: 8, skinOptions: SKIN_OPTION_DEFAULTS, standardSteps: 20, spectrumSteps: 16, resolution: '736x416', aspect: '16:9', megapixels: 0.31 }
const preferenceKey = 'h3-generation-preferences-v1'
const queueCollapsedKey = 'h3-queue-collapsed-v1'

function readPreferences(): Preferences {
  try {
    const saved = JSON.parse(localStorage.getItem(preferenceKey) || '{}') as Partial<Preferences>
    return {
      engine: saved.engine === 'standard' || saved.engine === 'spectrum' || saved.engine === 'fused_sla' || saved.engine === 'ltx' || saved.engine === 'singularity' || saved.engine === 'pika' || saved.engine === 'omni' ? saved.engine : 'turbo',
      encoder: saved.encoder === 'clipproj' ? 'clipproj' : 'native',
      turboProfile: saved.turboProfile === 'v4' ? 'v4' : 'v1',
      attentionMode: isAttentionMode(saved.attentionMode) ? saved.attentionMode : 'standard',
      ltxQuality: saved.ltxQuality === 'high' ? 'high' : 'balanced',
      ltxReferenceModel: saved.ltxReferenceModel === '2.3' ? '2.3' : '2.5',
      ltxRecipe: saved.ltxRecipe === 'official' ? 'official' : 'app',
      pikaSpeed: saved.pikaSpeed === 'turbo4' ? 'turbo4' : 'direct',
      omniMegapixels: saved.omniMegapixels === 0.6 || saved.omniMegapixels === 1 ? saved.omniMegapixels : 1.5,
      ltxSharpDecode: saved.ltxSharpDecode === true,
      ltxCalmSampler: saved.ltxCalmSampler === true,
      turboSteps: Number.isInteger(saved.turboSteps) && saved.turboSteps! >= 4 && saved.turboSteps! <= 12 ? saved.turboSteps! : 4,
      fusedSlaSteps: Number.isInteger(saved.fusedSlaSteps) && saved.fusedSlaSteps! >= 4 && saved.fusedSlaSteps! <= 8 ? saved.fusedSlaSteps! : 4,
      fusedWorkflow: saved.fusedWorkflow === 'i2v_fl2v' || saved.fusedWorkflow === 'ref2va' || saved.fusedWorkflow === 'ref2va_multiref' || saved.fusedWorkflow === 'derope' || saved.fusedWorkflow === 'dyrope' ? saved.fusedWorkflow : 'direct',
      skinTier: isSkinTier(saved.skinTier) ? saved.skinTier : 'skin_god',
      skinMegapixels: saved.skinMegapixels === 1.5 ? 1.5 : saved.skinMegapixels === 0.8 ? 0.8 : 1,
      skinSteps: Number.isInteger(saved.skinSteps) && saved.skinSteps! >= 4 && saved.skinSteps! <= 16 ? saved.skinSteps! : 8,
      skinOptions: { ...SKIN_OPTION_DEFAULTS, ...(saved.skinOptions || {}) },
      standardSteps: Number.isInteger(saved.standardSteps) && saved.standardSteps! >= 8 && saved.standardSteps! <= 30 ? saved.standardSteps! : 20,
      spectrumSteps: Number.isInteger(saved.spectrumSteps) && saved.spectrumSteps! >= 8 && saved.spectrumSteps! <= 30 ? saved.spectrumSteps! : 16,
      resolution: resolutions.some(item => item.id === saved.resolution) ? saved.resolution! : '736x416',
      aspect: aspectOptions.includes(saved.aspect as Aspect) ? saved.aspect as Aspect : '16:9',
      megapixels: typeof saved.megapixels === 'number' && saved.megapixels >= 0.1 && saved.megapixels <= 2 ? saved.megapixels : 0.31,
    }
  } catch {
    return defaultPreferences
  }
}

type ImageDropzoneProps = {
  label: string
  hint: string
  preview: string
  onChange: (file: File | null) => void
}

function ImageDropzone({ label, hint, preview, onChange }: ImageDropzoneProps) {
  return <label className={`dropzone ${preview ? 'has-image' : ''}`}>
    <input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => onChange(e.target.files?.[0] || null)} />
    {preview ? <><img src={preview} alt="תצוגה מקדימה" /><button type="button" aria-label="הסרת תמונה" onClick={e => { e.preventDefault(); e.stopPropagation(); onChange(null) }}><X size={17} /></button></> : <><ImageIcon size={24} /><strong>{label}</strong><span>{hint}</span></>}
  </label>
}

type AudioDropzoneProps = {
  file: File | null
  onChange: (file: File | null) => void
  label?: string
  hint?: string
  disabled?: boolean
}

function AudioDropzone({ file, onChange, label = 'הוסף אודיו לרפרנס', hint = 'WAV, MP3, M4A, AAC, FLAC, OGG או WebM · עד 50MB', disabled = false }: AudioDropzoneProps) {
  return <label className={`dropzone audio-dropzone ${file ? 'has-audio' : ''}`}>
    <input type="file" disabled={disabled} accept="audio/wav,audio/x-wav,audio/mpeg,audio/mp4,audio/x-m4a,audio/aac,audio/flac,audio/ogg,audio/webm" onChange={e => onChange(e.target.files?.[0] || null)} />
    {file ? <><AudioLines size={24} /><strong dir="auto">{file.name}</strong><span>{(file.size / 1024 / 1024).toFixed(1)}MB</span><button type="button" aria-label="הסרת אודיו" onClick={e => { e.preventDefault(); e.stopPropagation(); onChange(null) }}><X size={17} /></button></> : <><AudioLines size={24} /><strong>{label}</strong><span>{hint}</span></>}
  </label>
}

function MultiImageDropzone({ files, onChange, single = false }: { files: File[]; onChange: (files: File[]) => void; single?: boolean }) {
  return <label className={`dropzone multi-dropzone ${files.length ? 'has-image' : ''}`}>
    <input type="file" multiple accept="image/jpeg,image/png,image/webp" onChange={event => onChange(Array.from(event.target.files || []))} />
    {files.length ? <><ImageIcon size={24} /><strong>{files.length} תמונות רפרנס</strong><span>{single ? 'דף רפרנס אחד' : 'עד 9 תמונות'} · JPG, PNG או WebP</span><button type="button" aria-label="הסרת תמונות" onClick={event => { event.preventDefault(); event.stopPropagation(); onChange([]) }}><X size={17} /></button></> : <><ImageIcon size={24} /><strong>{single ? 'הוסף דף רפרנס' : 'הוסף תמונות רפרנס'}</strong><span>{single ? 'תמונה אחת בלבד' : 'אפשר לבחור עד 9 תמונות'}</span></>}
  </label>
}

// Issue #86: small reference pictures. Face = the marked face view of a sheet (or a portrait) sent at ~0.3 MP; layout =
// one picture of the place and the seats at ~0.33 MP; full = as uploaded. Lab 2026-11-25: small pictures fit more
// references on 10 GB and make every step faster; 4 full-size pictures spilled a 7 s part.
const REFERENCE_ROLE_AREA: Record<ReferenceRole, number> = { full: 0, face: 300_000, layout: 335_000 }
const REFERENCE_ROLE_LABEL: Record<ReferenceRole, string> = { full: 'מלאה', face: 'פנים', layout: 'מיקום' }
const LONG_TAKE_PICTURE_LIMIT_MP = 1.5

function referencePixels(size: [number, number] | undefined, role: ReferenceRole, crop: ReferenceCrop | null, outputArea: number, refSize: 'max' | 'match'): number {
  if (!size) return 0
  const width = size[0] * (crop ? crop[2] : 1), height = size[1] * (crop ? crop[3] : 1)
  const area = width * height
  if (role !== 'full') return Math.min(area, REFERENCE_ROLE_AREA[role])
  if (refSize === 'match') return Math.min(area, outputArea)
  const short = Math.min(width, height)
  return short > 2048 ? area * (2048 / short) ** 2 : area   // "max": H3 scales the short edge down to 2048
}

function ReferenceRolesPanel({ files, roles, crops, onRoles, onCrops, outputArea, refSize, longTake }: { files: File[]; roles: ReferenceRole[]; crops: (ReferenceCrop | null)[]; onRoles: (roles: ReferenceRole[]) => void; onCrops: (crops: (ReferenceCrop | null)[]) => void; outputArea: number; refSize: 'max' | 'match'; longTake: boolean }) {
  const urls = useMemo(() => files.map(file => URL.createObjectURL(file)), [files])
  useEffect(() => () => urls.forEach(url => URL.revokeObjectURL(url)), [urls])
  const [sizes, setSizes] = useState<Record<number, [number, number]>>({})
  const [editing, setEditing] = useState<number | null>(null)
  const [draft, setDraft] = useState<{ x: number; y: number; x2: number; y2: number } | null>(null)
  useEffect(() => { setSizes({}); setEditing(null) }, [files])
  const totalMp = files.reduce((sum, _, index) => sum + referencePixels(sizes[index], roles[index] ?? 'full', crops[index] ?? null, outputArea, refSize), 0) / 1_000_000
  // One layout picture at most: choosing layout here turns the previous one back to full.
  const setRole = (index: number, role: ReferenceRole) => onRoles(files.map((_, i) => i === index ? role : (role === 'layout' && roles[i] === 'layout' ? 'full' : roles[i] ?? 'full')))
  const setCrop = (index: number, crop: ReferenceCrop | null) => onCrops(files.map((_, i) => i === index ? crop : crops[i] ?? null))
  const point = (event: React.PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    return { x: Math.min(1, Math.max(0, (event.clientX - box.left) / box.width)), y: Math.min(1, Math.max(0, (event.clientY - box.top) / box.height)) }
  }
  const rectStyle = (crop: ReferenceCrop) => ({ left: `${crop[0] * 100}%`, top: `${crop[1] * 100}%`, width: `${crop[2] * 100}%`, height: `${crop[3] * 100}%` })
  const draftCrop: ReferenceCrop | null = draft ? [Math.min(draft.x, draft.x2), Math.min(draft.y, draft.y2), Math.abs(draft.x2 - draft.x), Math.abs(draft.y2 - draft.y)] : null
  const shownCrop = editing !== null ? (draftCrop || crops[editing] || null) : null
  return <div className="reference-roles">
    <div className="setting-title"><span>תפקיד לכל תמונה</span><small dir="ltr">{totalMp.toFixed(2)} MP</small></div>
    <div className="reference-role-grid">
      {files.map((file, index) => {
        const role = roles[index] ?? 'full', crop = crops[index] ?? null
        return <div key={`${file.name}-${index}`} className={`reference-role-tile ${editing === index ? 'editing' : ''}`}>
          <div className="reference-role-thumb">
            <img src={urls[index]} alt={`Picture ${index + 1}`} onLoad={event => { const image = event.currentTarget; setSizes(current => ({ ...current, [index]: [image.naturalWidth, image.naturalHeight] })) }} />
            {crop && <i style={rectStyle(crop)} />}
            <b dir="ltr">{`<Picture ${index + 1}>`}</b>
          </div>
          <div className="reference-role-buttons">{(['full', 'face', 'layout'] as ReferenceRole[]).map(value => <button key={value} type="button" className={role === value ? 'active' : ''} aria-pressed={role === value} onClick={() => setRole(index, value)}>{REFERENCE_ROLE_LABEL[value]}</button>)}</div>
          <div className="reference-role-actions">
            <button type="button" onClick={() => { setEditing(editing === index ? null : index); setDraft(null) }}>{editing === index ? 'סיום סימון' : crop ? 'שינוי אזור' : 'סמן אזור'}</button>
            {crop && <button type="button" onClick={() => setCrop(index, null)}>נקה</button>}
            <small dir="ltr">{sizes[index] ? `${(referencePixels(sizes[index], role, crop, outputArea, refSize) / 1_000_000).toFixed(2)} MP` : ''}</small>
          </div>
        </div>
      })}
    </div>
    {editing !== null && files[editing] && <div className="reference-crop-editor">
      <small>גררו מלבן סביב הפנים (או האזור שרוצים לשלוח). רק האזור המסומן יישלח.</small>
      <div className="reference-crop-canvas"
        onPointerDown={event => { event.currentTarget.setPointerCapture(event.pointerId); const at = point(event); setDraft({ x: at.x, y: at.y, x2: at.x, y2: at.y }) }}
        onPointerMove={event => { if (!draft) return; const at = point(event); setDraft({ ...draft, x2: at.x, y2: at.y }) }}
        onPointerUp={() => { if (draftCrop && draftCrop[2] > 0.03 && draftCrop[3] > 0.03) setCrop(editing, draftCrop); setDraft(null) }}>
        <img src={urls[editing]} alt="" draggable={false} />
        {shownCrop && <i style={rectStyle(shownCrop)} />}
      </div>
    </div>}
    <p className="setting-note"><b>פנים</b>: סמנו את הפנים בדף הדמות, או העלו פורטרט; נשלח קטן (≈0.3 MP). דף שלם מקטין כל פנים ומאבד דמיון. <b>מיקום</b>: תמונה אחת של המקום, השולחן ומי יושב איפה (≈0.33 MP); כל חלק בפרומפט מקבל שורה שהמקום, התאורה והמקומות נשארים כמו בה, אם הוא לא מזכיר אותה כבר. <b>מלאה</b>: כמו שהועלתה.</p>
    {longTake && totalMp > LONG_TAKE_PICTURE_LIMIT_MP && <p className="setting-note warning-note">סה״כ <span dir="ltr">{totalMp.toFixed(2)} MP</span> של תמונות לכל חלק: מעל ≈1.5 MP טייק ארוך עלול לזלוג (במעבדה 4 תמונות מלאות זלגו, 4 קטנות ≈1.2 MP עברו ומהר יותר). סמנו פנים או מיקום.</p>}
  </div>
}

// Issue #88: a first + last long take's end images, one per part in part order (picked together, sorted by file name).
function EndFramesDropzone({ files, onChange, parts }: { files: File[]; onChange: (files: File[]) => void; parts: number }) {
  const urls = useMemo(() => files.map(file => URL.createObjectURL(file)), [files])
  useEffect(() => () => urls.forEach(url => URL.revokeObjectURL(url)), [urls])
  return <div className="end-frames">
    <label className={`dropzone multi-dropzone ${files.length ? 'has-image' : ''}`}>
      <input type="file" multiple accept="image/jpeg,image/png,image/webp" onChange={event => onChange(Array.from(event.target.files || []).sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })).slice(0, LONG_TAKE_END_FRAMES_MAX))} />
      <ImageIcon size={24} /><strong>{files.length ? `${files.length} / ${parts} תמונות סיום` : `הוסף תמונת סיום לכל חלק · ${parts} חובה`}</strong><span>חלק 1 מסתיים בתמונה 1, חלק 2 בתמונה 2… · לפי שם הקובץ</span>
      {files.length > 0 && <button type="button" aria-label="הסרת תמונות" onClick={event => { event.preventDefault(); event.stopPropagation(); onChange([]) }}><X size={17} /></button>}
    </label>
    {files.length > 0 && <div className="end-frame-strip">{files.map((file, index) => <figure key={`${file.name}-${index}`}><img src={urls[index]} alt="" /><figcaption dir="ltr">{`Part ${index + 1}`}</figcaption></figure>)}</div>}
  </div>
}

function VideoDropzone({ files, onChange }: { files: File[]; onChange: (files: File[]) => void }) {
  return <label className={`dropzone multi-dropzone ${files.length ? 'has-image' : ''}`}>
    <input type="file" multiple accept="video/mp4,video/quicktime,video/webm,video/x-matroska,video/mpeg" onChange={event => onChange(Array.from(event.target.files || []))} />
    {files.length ? <><Clapperboard size={24} /><strong>{files.length} סרטוני רפרנס</strong><span>עד 3 סרטונים · 2–15 שניות לכל סרטון</span><button type="button" aria-label="הסרת סרטונים" onClick={event => { event.preventDefault(); event.stopPropagation(); onChange([]) }}><X size={17} /></button></> : <><Clapperboard size={24} /><strong>הוסף סרטוני רפרנס</strong><span>אפשר לבחור עד 3 סרטונים · 2–15 שניות</span></>}
  </label>
}

type ComfyPageProps = { running: boolean; responsive: boolean; loading: boolean; busy: boolean; lines: string[]; error: string; onRefresh: () => void }

function ComfyPage({ running, responsive, loading, busy, lines, error, onRefresh, onClear }: ComfyPageProps & { onClear: () => void }) {
  const stateClass = loading ? 'checking' : running ? (responsive ? 'running' : 'busy') : 'stopped'
  const stateLabel = loading ? 'Checking ComfyUI…' : !running ? 'ComfyUI stopped' : responsive ? 'ComfyUI running' : 'ComfyUI busy — API responding slowly'
  return <section className="comfy-page">
    <div className="comfy-page-heading"><div><span className="eyebrow"><Terminal size={15} /> ComfyUI</span><h2>ComfyUI logs</h2></div><div className="log-actions"><button className="icon-button" onClick={onClear} aria-label="Clear visible log" title="Clear visible log"><Trash2 size={17} /></button><button className="icon-button" onClick={onRefresh} aria-label="Refresh log" title="Refresh log"><RefreshCw size={18} /></button></div></div>
    <div className={`comfy-state ${stateClass}`}><i /> {stateLabel}<span>{busy ? 'Updating…' : 'Auto-refreshing'}</span></div>
    {error && <div className="error-banner">{error}</div>}
    <pre className="comfy-log" aria-live="polite">{lines.length ? lines.join('\n') : 'No log output yet. Start ComfyUI to begin.'}</pre>
  </section>
}

function isFusedWorkflow(value: unknown): value is FusedWorkflow {
  return value === 'direct' || value === 'i2v_fl2v' || value === 'ref2va' || value === 'ref2va_multiref' || value === 'derope' || value === 'dyrope'
}

function fusedWorkflowLabel(value: unknown) {
  if (value === 'i2v_fl2v') return 'I2V / FL2V'
  if (value === 'ref2va') return 'Ref2VA'
  if (value === 'ref2va_multiref') return 'Ref2VA · Multi-reference'
  if (value === 'derope') return 'De-rope'
  if (value === 'dyrope') return 'DyRoPE'
  return 'Direct SLA'
}

type H3StillInputMode = 'text' | 'edit' | 'reference'
type H3StillEngine = 'standard' | 'turbo'
type H3StillRun = {
  id: string
  prompt_id: string
  prompt: string
  seed: string
  input_mode: H3StillInputMode
  engine: H3StillEngine
  steps: number
  aspect_ratio: string
  megapixels: number
  reference_count: number
  ref_image_size: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  phase: string
  step: number
  total_steps: number
  progress: number
  elapsed_seconds: number
  generation_seconds?: number | null
  eta_seconds?: number | null
  started_at?: string | null
  finished_at?: string | null
  error?: string | null
  image_url?: string
  image_filename?: string
}

const h3StillRunKey = 'h3-still-active-run-v2'

function formatStillSeconds(value?: number | null) {
  if (value === undefined || value === null || !Number.isFinite(value)) return '—'
  const seconds = Math.max(0, Math.round(value))
  if (seconds < 60) return `${seconds}s`
  return `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`
}

function H3StillPage({ csrf, comfyRunning, comfyResponsive }: { csrf: string; comfyRunning: boolean; comfyResponsive: boolean }) {
  const [prompt, setPrompt] = useState('A cinematic photorealistic still frame of a lone performer in a rain-soaked neon city at night, dramatic colored practical lighting, realistic skin and fabric texture, crisp facial detail, professional music-video cinematography, no text, no logo, no watermark.')
  const [inputMode, setInputMode] = useState<H3StillInputMode>('text')
  const [engine, setEngine] = useState<H3StillEngine>('standard')
  const [steps, setSteps] = useState(20)
  const [turboProfile, setTurboProfile] = useState<'v1' | 'v4'>('v1')
  const [aspect, setAspect] = useState<Aspect>('1:1')
  const [megapixels, setMegapixels] = useState(1.0)
  const [refImageSize, setRefImageSize] = useState<'match' | 'max'>('max')
  const [editImage, setEditImage] = useState<File | null>(null)
  const [referenceImages, setReferenceImages] = useState<File[]>([])
  const [run, setRun] = useState<H3StillRun | null>(null)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')

  const editPreview = useMemo(() => editImage ? URL.createObjectURL(editImage) : '', [editImage])
  useEffect(() => () => { if (editPreview) URL.revokeObjectURL(editPreview) }, [editPreview])

  useEffect(() => {
    setSteps(previous => engine === 'turbo' ? Math.min(12, Math.max(4, previous)) : Math.min(30, Math.max(8, previous)))
  }, [engine])

  useEffect(() => {
    const savedId = localStorage.getItem(h3StillRunKey)
    if (!savedId) return
    let cancelled = false
    void fetch(`/api/h3-still/${savedId}`, { cache: 'no-store' }).then(async response => {
      const data = await response.json() as H3StillRun & { detail?: string }
      if (!response.ok) throw new Error(data.detail || 'The saved H3 still run is no longer available')
      if (!cancelled) setRun(data)
    }).catch(() => { localStorage.removeItem(h3StillRunKey) })
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    if (!run || run.status === 'completed' || run.status === 'failed') return
    let cancelled = false
    const refresh = async () => {
      try {
        const response = await fetch(`/api/h3-still/${run.id}`, { cache: 'no-store' })
        const data = await response.json() as H3StillRun & { detail?: string }
        if (!response.ok) throw new Error(data.detail || 'Unable to read H3 still status')
        if (!cancelled) setRun(data)
      } catch (reason) {
        if (!cancelled) setError(reason instanceof Error ? reason.message : 'Unable to read H3 still status')
      }
    }
    void refresh()
    const timer = window.setInterval(() => { void refresh() }, 1000)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [run?.id, run?.status])

  const submit = async () => {
    if (!csrf || !prompt.trim() || sending) return
    setSending(true)
    setError('')
    setRun(null)
    const form = new FormData()
    form.append('prompt', prompt.trim())
    form.append('input_mode', inputMode)
    form.append('engine', engine)
    form.append('steps', String(steps))
    form.append('aspect_ratio', aspect)
    form.append('megapixels', String(megapixels))
    form.append('ref_image_size', refImageSize)
    form.append('turbo_profile', turboProfile)
    if (inputMode === 'edit' && editImage) form.append('image', editImage, editImage.name)
    if (inputMode === 'reference') referenceImages.forEach(file => form.append('reference_images', file, file.name))
    try {
      const response = await fetch('/api/h3-still/advanced', { method: 'POST', headers: { 'X-CSRF-Token': csrf }, body: form })
      const raw = await response.text()
      let data: H3StillRun & { detail?: string }
      try { data = JSON.parse(raw) } catch { throw new Error(raw || `HTTP ${response.status}`) }
      if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`)
      localStorage.setItem(h3StillRunKey, data.id)
      setRun(data)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'H3 still submission failed')
    } finally {
      setSending(false)
    }
  }

  const deleteRun = async () => {
    if (!csrf || !run || run.status === 'queued' || run.status === 'running') return
    try {
      const response = await fetch(`/api/h3-still/${run.id}`, { method: 'DELETE', headers: { 'X-CSRF-Token': csrf } })
      const raw = await response.text()
      let data: { detail?: string }
      try { data = raw ? JSON.parse(raw) as { detail?: string } : {} } catch { throw new Error(raw || `HTTP ${response.status}`) }
      if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`)
      localStorage.removeItem(h3StillRunKey)
      setRun(null)
      setError('')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to delete the H3 still')
    }
  }

  const statusLabel = !run ? 'Ready' : run.status === 'queued' ? 'Queued in ComfyUI' : run.status === 'running' ? 'Generating first frame…' : run.status === 'completed' ? 'Completed' : 'Failed'
  const stepOptions = engine === 'turbo' ? [4, 5, 6, 8, 10, 12] : [8, 10, 12, 16, 20, 24, 30]
  const missingInput = inputMode === 'edit' ? !editImage : inputMode === 'reference' ? referenceImages.length === 0 : false
  const validMegapixels = Number.isFinite(megapixels) && megapixels >= 0.1 && megapixels <= 2.0
  const canSubmit = !!csrf && comfyRunning && comfyResponsive && !!prompt.trim() && validMegapixels && !missingInput && !sending

  return <section className="h3-still-page">
    <div className="h3-still-head">
      <div><span className="eyebrow"><Sparkles size={15} /> MiniMax H3 still experiment</span><h2>Generate one image from H3</h2><p>Standalone H3 image experiment. H3 samples its minimum five-frame latent and saves only the first decoded frame. Text, image-edit, and Ref2VA reference modes are available.</p></div>
      <div className={`h3-still-runtime ${comfyRunning && comfyResponsive ? 'ready' : ''}`}><i /> {comfyRunning && comfyResponsive ? 'ComfyUI ready' : 'ComfyUI not ready'}</div>
    </div>
    <div className="h3-still-mode-tabs" role="tablist" aria-label="H3 still input mode">
      {([['text', 'Text to image'], ['edit', 'Image edit'], ['reference', 'Reference images']] as [H3StillInputMode, string][]).map(([value, label]) => <button type="button" role="tab" aria-selected={inputMode === value} className={inputMode === value ? 'active' : ''} key={value} onClick={() => setInputMode(value)}>{label}</button>)}
    </div>
    <label className="h3-still-prompt"><span>Prompt</span><textarea value={prompt} onChange={event => setPrompt(event.target.value)} maxLength={4000} /></label>
    {inputMode === 'edit' && <div className="h3-still-upload"><label><ImageIcon size={19} /><span>{editImage ? editImage.name : 'Choose one image to edit'}</span><input type="file" accept="image/jpeg,image/png,image/webp" onChange={event => setEditImage(event.target.files?.[0] || null)} /></label>{editPreview && <img src={editPreview} alt="Image-edit input preview" />}</div>}
    {inputMode === 'reference' && <div className="h3-still-upload"><label><ImageIcon size={19} /><span>{referenceImages.length ? `${referenceImages.length} reference image${referenceImages.length === 1 ? '' : 's'} selected` : 'Choose up to 9 reference images'}</span><input type="file" multiple accept="image/jpeg,image/png,image/webp" onChange={event => setReferenceImages(Array.from(event.target.files || []).slice(0, 9))} /></label><small>Use &lt;Picture 1&gt;, &lt;Picture 2&gt;, and so on in the prompt. “Max identity” uses larger reference tokens and takes longer.</small></div>}
    <div className="h3-still-controls">
      <label><span>Engine</span><select value={engine} onChange={event => setEngine(event.target.value as H3StillEngine)}><option value="standard">Standard H3</option><option value="turbo">Turbo H3</option></select></label>
      <label><span>Steps</span><select value={steps} onChange={event => setSteps(Number(event.target.value))}>{stepOptions.map(value => <option key={value} value={value}>{value} steps</option>)}</select></label>
      <label><span>Aspect ratio</span><select value={aspect} onChange={event => setAspect(event.target.value as Aspect)}>{aspectOptions.map(value => <option key={value} value={value}>{value}</option>)}</select></label>
      <label><span>Megapixels · max 2.0</span><input type="number" min={0.1} max={2.0} step={0.01} value={megapixels} onChange={event => setMegapixels(Number(event.target.value))} /></label>
      {engine === 'turbo' && inputMode !== 'reference' && <label><span>Turbo profile</span><select value={turboProfile} onChange={event => setTurboProfile(event.target.value as 'v1' | 'v4')}><option value="v1">Turbo profile v1</option><option value="v4">Turbo profile v4</option></select></label>}
      {inputMode === 'reference' && <label><span>Reference fidelity</span><select value={refImageSize} onChange={event => setRefImageSize(event.target.value as 'match' | 'max')}><option value="max">Max identity · slower</option><option value="match">Match canvas · faster</option></select></label>}
    </div>
    <button type="button" className="h3-still-submit" onClick={() => { void submit() }} disabled={!canSubmit}>{sending ? <LoaderCircle className="spin" size={16} /> : <Sparkles size={16} />} {sending ? 'Submitting…' : 'Generate H3 still'}</button>
    {error && <div className="h3-still-error">{error}</div>}
    {run && <div className={`h3-still-result ${run.status}`}>
      <div className="h3-still-result-head"><strong>{statusLabel}</strong><span>Seed {run.seed} · {run.engine} · {run.steps} steps</span></div>
      <div className="h3-still-progress-meta"><span>{run.phase}</span><span>Step {run.step}/{run.total_steps || run.steps} · {Math.round(run.progress * 100)}%</span><span>Elapsed {formatStillSeconds(run.elapsed_seconds)}{run.status === 'completed' ? ` · Generated in ${formatStillSeconds(run.generation_seconds)}` : run.eta_seconds !== null && run.eta_seconds !== undefined ? ` · ETA ${formatStillSeconds(run.eta_seconds)}` : ''}</span></div>
      <div className="h3-still-progress-track"><i style={{ width: `${Math.max(0, Math.min(100, run.progress * 100))}%` }} /></div>
      {run.status === 'completed' && run.image_url ? <img src={`${run.image_url}?v=${run.id}`} alt="MiniMax H3 generated still" /> : <div className="h3-still-placeholder"><LoaderCircle className={run.status === 'failed' ? '' : 'spin'} size={24} />{run.status === 'failed' ? (run.error || 'Generation failed') : 'Waiting for the PNG output…'}</div>}
      {run.status === 'completed' && run.image_url && <a href={run.image_url} download={run.image_filename || 'h3-still.png'}>Download PNG</a>}
      {(run.status === 'completed' || run.status === 'failed') && <button type="button" className="h3-still-delete" onClick={() => { if (window.confirm('Delete this generated H3 still from storage?')) void deleteRun() }}><Trash2 size={14} /> Delete generated still</button>}
    </div>}
  </section>
}

type VideoVaultItem = {
  id: string
  original_name: string
  content_type: string
  size: number
  sha256: string
  duration: number
  width: number
  height: number
  frame_rate?: string | null
  created_at: string
  available: boolean
  video_url: string
  download_url: string
  delete_url: string
}

function formatVaultBytes(value: number) {
  if (!Number.isFinite(value) || value < 0) return '—'
  if (value < 1024 * 1024) return `${Math.max(1, Math.round(value / 1024))} KB`
  if (value < 1024 * 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MB`
  return `${(value / 1024 / 1024 / 1024).toFixed(2)} GB`
}

function formatVaultDuration(value: number) {
  if (!Number.isFinite(value) || value < 0) return '—'
  const seconds = Math.round(value)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

function VideoVaultPage({ csrf, askConfirm }: { csrf: string; askConfirm: (request: Omit<AppModalRequest, 'type'>) => Promise<boolean> }) {
  const [items, setItems] = useState<VideoVaultItem[]>([])
  // Issue #98: find saved videos by ID (8 characters are enough) or words of the name; a ?vault= link fills it.
  const [vaultFind, setVaultFind] = useState(() => { try { return new URLSearchParams(window.location.search).get('vault') || '' } catch { return '' } })
  const vaultTokens = vaultFind.trim().toLowerCase().split(/[\s,;]+/).map(token => token.replace(/^[`'"(]+|[`'").]+$/g, '')).filter(Boolean)
  // Any piece anywhere in the ID or the name.
  const vaultHits = (item: VideoVaultItem) => vaultTokens.filter(token => `${item.id} ${item.original_name}`.toLowerCase().includes(token)).length
  // Only the videos matching the most pieces: words narrow the search, several pasted IDs still all show.
  const vaultBest = vaultTokens.length ? Math.max(0, ...items.map(vaultHits)) : 0
  const shownItems = vaultTokens.length ? items.filter(item => vaultBest > 0 && vaultHits(item) === vaultBest) : items
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const videoRefs = useRef<Record<string, HTMLVideoElement | null>>({})

  const readError = async (response: Response) => {
    const raw = await response.text()
    try {
      const payload = raw ? JSON.parse(raw) as { detail?: string } : {}
      return payload.detail || raw || `Request failed (${response.status})`
    } catch {
      return raw || `Request failed (${response.status})`
    }
  }

  const load = async () => {
    setLoading(true)
    try {
      const response = await fetch('/api/video-vault', { cache: 'no-store', credentials: 'same-origin' })
      if (!response.ok) throw new Error(await readError(response))
      const payload = await response.json() as { items?: VideoVaultItem[] }
      setItems(Array.isArray(payload.items) ? payload.items : [])
      setError('')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load the video vault')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [])

  const upload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (!csrf) {
      setError('The app session is not ready yet. Refresh and try again.')
      return
    }
    setBusy(file.name)
    setError('')
    try {
      const form = new FormData()
      form.append('video', file, file.name)
      const response = await fetch('/api/video-vault', {
        method: 'POST',
        headers: { 'X-CSRF-Token': csrf },
        body: form,
        credentials: 'same-origin',
      })
      if (!response.ok) throw new Error(await readError(response))
      const item = await response.json() as VideoVaultItem
      setItems(current => [item, ...current.filter(existing => existing.id !== item.id)])
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to add the video')
    } finally {
      setBusy('')
    }
  }

  const remove = async (item: VideoVaultItem) => {
    if (!csrf || busy) return
    if (!await askConfirm({
      title: 'Delete saved video',
      message: `Delete “${item.original_name}”? This permanently removes the video from the Video Vault and from the PC.`,
      confirmLabel: 'Delete permanently',
      danger: true,
    })) return
    const preview = videoRefs.current[item.id]
    if (preview) {
      preview.pause()
      preview.removeAttribute('src')
      preview.load()
      videoRefs.current[item.id] = null
      // Give the browser a moment to close its range request before the
      // Windows server attempts to unlink the MP4.
      await new Promise(resolve => window.setTimeout(resolve, 120))
    }
    setBusy(`delete:${item.id}`)
    setError('')
    try {
      const response = await fetch(item.delete_url, {
        method: 'DELETE',
        headers: { 'X-CSRF-Token': csrf },
        credentials: 'same-origin',
      })
      if (!response.ok) throw new Error(await readError(response))
      setItems(current => current.filter(existing => existing.id !== item.id))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to delete the video')
    } finally {
      setBusy('')
    }
  }

  return <section className="video-vault-page">
    <div className="video-vault-head">
      <div><span className="eyebrow"><Clapperboard size={15} /> Video Vault</span><h2>Saved videos</h2><p>One persistent download page for finished videos. No project registration is needed for each new file.</p></div>
      <button type="button" className="video-vault-refresh" onClick={() => { void load() }} disabled={loading || !!busy}><RefreshCw className={loading ? 'spin' : ''} size={16} /> Refresh</button>
    </div>
    <div className="video-vault-toolbar">
      <label className="video-vault-upload"><Plus size={17} /><span>{busy && !busy.startsWith('delete:') ? 'Adding…' : 'Add video'}</span><input type="file" accept="video/mp4,video/quicktime,video/webm,video/x-matroska,video/mpeg" onChange={event => { void upload(event) }} disabled={!!busy} /></label>
      <span className="video-vault-count">{vaultTokens.length ? `${shownItems.length} of ${items.length} shown` : `${items.length} ${items.length === 1 ? 'video' : 'videos'} stored`}</span>
      {busy.startsWith('delete:') && <span className="video-vault-progress" role="status"><LoaderCircle className="spin" size={14} /> Deleting stored file…</span>}
    </div>
    <div className="results-find">
      <label><Search size={16} /><input type="search" dir="auto" value={vaultFind} onChange={event => {
        setVaultFind(event.target.value)
        try { const url = new URL(window.location.href); if (event.target.value.trim()) url.searchParams.set('vault', event.target.value.trim()); else url.searchParams.delete('vault'); window.history.replaceState(null, '', url.toString()) } catch { /* optional */ }
      }} placeholder="Find: any part of an ID or the name" aria-label="Find saved videos" /></label>
      {!!vaultFind && <button type="button" onClick={() => { setVaultFind(''); try { const url = new URL(window.location.href); url.searchParams.delete('vault'); window.history.replaceState(null, '', url.toString()) } catch { /* optional */ } }} aria-label="Clear search"><X size={15} /></button>}
    </div>
    {error && <div className="video-vault-error" role="alert">{error}</div>}
    {!!vaultTokens.length && !!items.length && !shownItems.length && <div className="video-vault-empty"><Search size={22} /><strong>No saved video matches this search</strong></div>}
    {loading && !items.length && <div className="video-vault-empty"><LoaderCircle className="spin" size={20} /> Loading saved videos…</div>}
    {!loading && !items.length && <div className="video-vault-empty"><Clapperboard size={24} /><strong>No videos in the vault yet</strong><span>Add a finished MP4, MOV, WebM, MKV, or MPEG file above.</span></div>}
    {!!shownItems.length && <div className="video-vault-grid">
      {shownItems.map(item => <article className="video-vault-card" key={item.id}>
        {item.available ? <video ref={element => { videoRefs.current[item.id] = element }} src={item.video_url} controls preload="metadata" playsInline /> : <div className="video-vault-missing"><Clapperboard size={24} /><span>The stored file is missing</span></div>}
        <div className="video-vault-card-body">
          <h3 dir="auto" title={item.original_name}>{item.original_name}</h3>
          <div className="video-vault-meta"><span>{formatVaultDuration(item.duration)}</span><span>{item.width}×{item.height}</span><span>{formatVaultBytes(item.size)}</span></div>
          <small>{new Date(item.created_at).toLocaleString()}</small>
          <div className="video-vault-actions">
            {item.available && <a className="video-vault-download" href={item.download_url} download={item.original_name}><Download size={15} /> Download</a>}
            <button type="button" className="video-vault-delete" onClick={() => { void remove(item) }} disabled={!!busy}><Trash2 size={15} /> Delete</button>
          </div>
        </div>
      </article>)}
    </div>}
  </section>
}

function App() {
  const appModal = useAppModal()
  const feedback = useFeedback()
  // A ?vault= link (issue #98) opens the Video Vault; ?find= stays on Studio.
  const [page, setPage] = useState<Page>(() => { try { return new URLSearchParams(window.location.search).get('vault') ? 'video_vault' : 'studio' } catch { return 'studio' } })
  const [csrf, setCsrf] = useState('')
  const [jobs, setJobs] = useState<Job[]>([])
  const [jobsTotal, setJobsTotal] = useState(0)
  const [jobsLoading, setJobsLoading] = useState(true)
  const [sequences, setSequences] = useState<Sequence[]>([])
  const [prompt, setPrompt] = useState('')
  const [mode, setMode] = useState<Mode>('text')
  const [duration, setDuration] = useState(5)
  const [seedEnabled, setSeedEnabled] = useState(false)
  const [seedInput, setSeedInput] = useState('')
  const [batch, setBatch] = useState(false)
  const [connected, setConnected] = useState(false)
  const [preferences, setPreferences] = useState<Preferences>(readPreferences)
  const [confirming, setConfirming] = useState(false)
  const [referenceImages, setReferenceImages] = useState<File[]>([])
  const [referenceVideos, setReferenceVideos] = useState<File[]>([])
  const [referenceRoles, setReferenceRoles] = useState<ReferenceRole[]>([])
  const [referenceCrops, setReferenceCrops] = useState<(ReferenceCrop | null)[]>([])
  // New pictures start as full, unmarked (issue #86)
  // issue #93: a rerun hands over the job's picture roles for the pictures it reloads (crop marks stay off)
  const pendingReferenceRoles = useRef<ReferenceRole[] | null>(null)
  useEffect(() => {
    const pending = pendingReferenceRoles.current
    pendingReferenceRoles.current = null
    setReferenceRoles(referenceImages.map((_, index) => pending && pending.length === referenceImages.length ? pending[index] : 'full'))
    setReferenceCrops(referenceImages.map(() => null))
  }, [referenceImages])
  const [referenceAudio, setReferenceAudio] = useState<File | null>(null)
  const [lipSyncAudio, setLipSyncAudio] = useState<File | null>(null)
  const [lipSyncAudioDuration, setLipSyncAudioDuration] = useState<number | null>(null)
  const [lipSyncAudioPreview, setLipSyncAudioPreview] = useState('')
  const [audioTrimStart, setAudioTrimStart] = useState(0)
  const lipSyncAudioElementRef = useRef<HTMLAudioElement | null>(null)
  const [isRecording, setIsRecording] = useState(false)
  const [recordingSeconds, setRecordingSeconds] = useState(0)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const recordingStreamRef = useRef<MediaStream | null>(null)
  const recordingChunksRef = useRef<Blob[]>([])
  const recordingStartedAtRef = useRef(0)
  const recordingTargetRef = useRef<'lip_sync' | 'reference'>('lip_sync')
  const discardRecordingRef = useRef(false)
  const [openingFrame, setOpeningFrame] = useState<File | null>(null)
  const [closingFrame, setClosingFrame] = useState<File | null>(null)
  const [endFrames, setEndFrames] = useState<File[]>([])   // issue #88: a first + last long take's end image per part
  const [openingPreview, setOpeningPreview] = useState('')
  const [closingPreview, setClosingPreview] = useState('')
  const [sending, setSending] = useState(false)
  const [rerunLoading, setRerunLoading] = useState<string | null>(null)
  const [postSheet, setPostSheet] = useState<{ job?: Job; operation: PostSheetOperation } | null>(null)
  const [swapSheet, setSwapSheet] = useState<{ jobId?: string } | null>(null)
  const [editSheet, setEditSheet] = useState<{ job?: Job } | null>(null)
  const [mainErrors, setMainErrors] = useState<Partial<Record<MainErrorScope, string>>>({})
  const setMainError = (scope: MainErrorScope, message = '') => setMainErrors(current => ({ ...current, [scope]: message }))
  const clearMainError = (scope: MainErrorScope) => setMainErrors(current => ({ ...current, [scope]: '' }))
  const [referenceReady, setReferenceReady] = useState(false)
  const [spectrumReady, setSpectrumReady] = useState(false)
  const [clipprojReady, setClipprojReady] = useState(false)
  const [turboV4Ready, setTurboV4Ready] = useState(false)
  const [visualEnhancerReady, setVisualEnhancerReady] = useState(false)
  const [referenceTurboReady, setReferenceTurboReady] = useState(false)
  const [fusedSlaReady, setFusedSlaReady] = useState(false)
  const [singularityReady, setSingularityReady] = useState(false)
  const [pikaReady, setPikaReady] = useState(false)
  const [pikaTurboReady, setPikaTurboReady] = useState(false)
  const [omniReady, setOmniReady] = useState(false)
  const [ltxReady, setLtxReady] = useState(false)
  const [ltxReferenceReady, setLtxReferenceReady] = useState(false)
  const [ltx25ReferenceReady, setLtx25ReferenceReady] = useState(false)
  const [ltx23ReferenceReady, setLtx23ReferenceReady] = useState(false)
  const [fusedDirectReady, setFusedDirectReady] = useState(false)
  const [fusedI2vReady, setFusedI2vReady] = useState(false)
  const [fusedRef2vaReady, setFusedRef2vaReady] = useState(false)
  const [fusedRef2vaMultirefReady, setFusedRef2vaMultirefReady] = useState(false)
  const [fusedDeropeReady, setFusedDeropeReady] = useState(false)
  const [fusedDyropeReady, setFusedDyropeReady] = useState(false)
  const [audioLockReady, setAudioLockReady] = useState(false)
  const [gpuConflict, setGpuConflict] = useState(false)
  const [gpuBusy, setGpuBusy] = useState(false)
  const [noAudio, setNoAudio] = useState(false)
  // Issue #82: the spill rules cancel a stuck job; "No limits" lets this job run as long as it needs
  const [noLimits, setNoLimits] = useState(false)
  const [selectedResults, setSelectedResults] = useState<string[]>([])
  const [joining, setJoining] = useState(false)
  const [bulkMode, setBulkMode] = useState(false)
  const [bulkSelected, setBulkSelected] = useState<string[]>([])
  const [bulkSourceProject, setBulkSourceProject] = useState('')
  const [bulkSourceFolder, setBulkSourceFolder] = useState('')
  const [bulkProject, setBulkProject] = useState('')
  const [bulkFolder, setBulkFolder] = useState('')
  const [bulkBusy, setBulkBusy] = useState(false)
  const [comfyRunning, setComfyRunning] = useState(false)
  const [comfyResponsive, setComfyResponsive] = useState(false)
  const [comfyLoading, setComfyLoading] = useState(true)
  const [comfyBusy, setComfyBusy] = useState(false)
  const [comfyLogs, setComfyLogs] = useState<string[]>([])
  const [comfyLogCleared, setComfyLogCleared] = useState(false)
  const [comfyLogOffset, setComfyLogOffset] = useState<number | null>(null)
  const [comfyError, setComfyError] = useState('')
  const [library, setLibrary] = useState<AssetLibrary>({ root: '', projects: [], assignments: [] })
  const [destinationProject, setDestinationProject] = useState('')
  const [destinationFolder, setDestinationFolder] = useState('')
  const [libraryProject, setLibraryProject] = useState('all')
  const [libraryFolder, setLibraryFolder] = useState('all')
  const [editingAsset, setEditingAsset] = useState<{ type: 'job'|'sequence'; id: string; label: string } | null>(null)
  const [editProject, setEditProject] = useState('')
  const [editFolder, setEditFolder] = useState('')
  const [editFilename, setEditFilename] = useState('')
  const [collapsedAssetGroups, setCollapsedAssetGroups] = useState<Record<string, boolean>>({})
  // Issue #98: find results by job ID (8 characters are enough), output file name or words; a ?find= link fills it.
  const [findText, setFindText] = useState(() => { try { return new URLSearchParams(window.location.search).get('find') || '' } catch { return '' } })
  const [foundJobs, setFoundJobs] = useState<Job[] | null>(null)
  const [findLoading, setFindLoading] = useState(false)
  const findQuery = findText.trim()
  const resultsSectionRef = useRef<HTMLElement | null>(null)
  const findScrolledRef = useRef(false)
  // The waiting jobs fold away like a result folder; the choice is per browser and survives a reload.
  const [queueCollapsed, setQueueCollapsed] = useState(() => {
    try { return localStorage.getItem(queueCollapsedKey) === '1' } catch { return false }
  })
  const loadInFlightRef = useRef(false)
  const comfyLoadInFlightRef = useRef(false)
  const jobsRevisionRef = useRef('')
  // The 2 s refresh timer keeps the first render's load(), so the page size it asks for lives in a ref: a refresh
  // after "Load more" must keep the loaded jobs instead of falling back to the first 32.
  const loadedJobsLimitRef = useRef(32)
  const setLoadedJobsLimit = (limit: number) => { loadedJobsLimitRef.current = limit }
  // A full load asked for while another load is in flight runs right after it, instead of being dropped.
  const pendingFullLoadRef = useRef<number | null>(null)

  const loadSession = async (): Promise<string | null> => {
    try {
      const response = await fetch('/api/session', { cache: 'no-store', credentials: 'same-origin' })
      if (!response.ok) throw new Error('session unavailable')
      const data = await response.json()
      if (!data.csrf_token) throw new Error('missing session token')
      setCsrf(data.csrf_token)
      setReferenceReady(data.reference_ready)
      setFusedSlaReady(Boolean(data.fused_sla_ready))
      setSingularityReady(Boolean(data.singularity_ready))
      setPikaReady(Boolean(data.pika_ready))
      setPikaTurboReady(Boolean(data.pika_turbo4_ready))
      setOmniReady(Boolean(data.omni_ready))
      setLtxReady(Boolean(data.ltx_ready))
      setLtxReferenceReady(Boolean(data.ltx_reference_ready))
      setLtx25ReferenceReady(Boolean(data.ltx25_reference_ready))
      setLtx23ReferenceReady(Boolean(data.ltx23_reference_ready))
      setFusedDirectReady(Boolean(data.fused_direct_ready))
      setFusedI2vReady(Boolean(data.fused_i2v_fl2v_ready))
      setFusedRef2vaReady(Boolean(data.fused_ref2va_ready))
      setFusedRef2vaMultirefReady(Boolean(data.fused_ref2va_multiref_ready ?? data.fused_ref2va_ready))
      setFusedDeropeReady(Boolean(data.fused_derope_ready))
      setFusedDyropeReady(Boolean(data.fused_dyrope_ready))
      setSpectrumReady(data.spectrum_ready)
      setClipprojReady(data.clipproj_ready)
      setTurboV4Ready(data.turbo_v4_ready)
      setVisualEnhancerReady(Boolean(data.visual_enhancer_ready))
      setReferenceTurboReady(data.reference_turbo_ready)
      setAudioLockReady(Boolean(data.audio_lock_ready))
      setGpuConflict(Boolean(data.gpu_conflict))
      return data.csrf_token
    } catch {
      setCsrf('')
      return null
    }
  }

  const applyPublicHealth = (data: Record<string, any>) => {
    if ('reference_ready' in data) setReferenceReady(Boolean(data.reference_ready))
    if ('fused_sla_ready' in data) setFusedSlaReady(Boolean(data.fused_sla_ready))
    if ('singularity_ready' in data) setSingularityReady(Boolean(data.singularity_ready))
    if ('pika_ready' in data) setPikaReady(Boolean(data.pika_ready))
    if ('pika_turbo4_ready' in data) setPikaTurboReady(Boolean(data.pika_turbo4_ready))
    if ('omni_ready' in data) setOmniReady(Boolean(data.omni_ready))
    if ('ltx_ready' in data) setLtxReady(Boolean(data.ltx_ready))
    if ('ltx_reference_ready' in data) setLtxReferenceReady(Boolean(data.ltx_reference_ready))
    if ('ltx25_reference_ready' in data) setLtx25ReferenceReady(Boolean(data.ltx25_reference_ready))
    if ('ltx23_reference_ready' in data) setLtx23ReferenceReady(Boolean(data.ltx23_reference_ready))
    if ('fused_direct_ready' in data) setFusedDirectReady(Boolean(data.fused_direct_ready))
    if ('fused_i2v_fl2v_ready' in data) setFusedI2vReady(Boolean(data.fused_i2v_fl2v_ready))
    if ('fused_ref2va_ready' in data) setFusedRef2vaReady(Boolean(data.fused_ref2va_ready))
    if ('fused_ref2va_multiref_ready' in data || 'fused_ref2va_ready' in data) setFusedRef2vaMultirefReady(Boolean(data.fused_ref2va_multiref_ready ?? data.fused_ref2va_ready))
    if ('fused_derope_ready' in data) setFusedDeropeReady(Boolean(data.fused_derope_ready))
    if ('fused_dyrope_ready' in data) setFusedDyropeReady(Boolean(data.fused_dyrope_ready))
    if ('spectrum_ready' in data) setSpectrumReady(Boolean(data.spectrum_ready))
    if ('clipproj_ready' in data) setClipprojReady(Boolean(data.clipproj_ready))
    if ('turbo_v4_ready' in data) setTurboV4Ready(Boolean(data.turbo_v4_ready))
    if ('visual_enhancer_ready' in data) setVisualEnhancerReady(Boolean(data.visual_enhancer_ready))
    if ('reference_turbo_ready' in data) setReferenceTurboReady(Boolean(data.reference_turbo_ready))
    if ('audio_lock_ready' in data) setAudioLockReady(Boolean(data.audio_lock_ready))
    if ('gpu_conflict' in data) setGpuConflict(Boolean(data.gpu_conflict))
  }

  const load = async (forceFull = false, requestedLimit = loadedJobsLimitRef.current) => {
    if (loadInFlightRef.current) {
      if (forceFull) pendingFullLoadRef.current = Math.max(pendingFullLoadRef.current ?? 0, requestedLimit)
      return
    }
    loadInFlightRef.current = true
    try {
      if (!forceFull && jobsRevisionRef.current) {
        const revisionResponse = await fetch('/api/jobs/revision', { cache: 'no-store' })
        if (revisionResponse.ok) {
          const revisionData = await revisionResponse.json()
          applyPublicHealth(revisionData)
          if (revisionData.revision === jobsRevisionRef.current) return
        }
      }
      const response = await fetch(`/api/jobs?limit=${requestedLimit}`, { cache: 'no-store' })
      if (response.ok) {
        const data = await response.json()
        setJobs(data.jobs); setJobsTotal(Number(data.jobs_total || data.jobs?.length || 0)); setSequences(data.sequences || []); setLibrary(data.library || { root: '', projects: [], assignments: [] })
        jobsRevisionRef.current = data.revision || ''
        applyPublicHealth(data)
      }
    } catch {
      // The session retry below will recover after a brief bridge restart.
    } finally {
      setJobsLoading(false)
      loadInFlightRef.current = false
      const pending = pendingFullLoadRef.current
      pendingFullLoadRef.current = null
      if (pending !== null) void load(true, pending)
    }
  }

  useEffect(() => {
    void loadSession()
    void load(true)
  }, [])

  useEffect(() => {
    if (page !== 'studio') return
    const timer = window.setInterval(() => { void load(false) }, 2000)
    return () => window.clearInterval(timer)
  }, [page])

  // Search the whole job table (issue #98); re-run when the catalog changes so finished jobs appear. The address keeps
  // ?find= in step with the box, so the page can be reloaded or shared.
  useEffect(() => {
    try {
      const url = new URL(window.location.href)
      if (findQuery) url.searchParams.set('find', findQuery); else url.searchParams.delete('find')
      window.history.replaceState(null, '', url.toString())
    } catch { /* address bar update is optional */ }
    if (!findQuery) { setFoundJobs(null); setFindLoading(false); return }
    let canceled = false
    setFindLoading(true)
    const timer = window.setTimeout(async () => {
      try {
        const response = await fetch(`/api/jobs?find=${encodeURIComponent(findQuery)}&include_library=false&include_sequences=false`, { cache: 'no-store' })
        if (response.ok && !canceled) setFoundJobs((await response.json()).jobs || [])
      } catch { /* the next catalog refresh retries */ } finally {
        if (!canceled) setFindLoading(false)
      }
    }, 250)
    return () => { canceled = true; window.clearTimeout(timer) }
  }, [findQuery, jobs])

  useEffect(() => {
    // The results section mounts only once history has loaded, so wait for both before the one jump a ?find= link makes.
    if (!foundJobs || findScrolledRef.current || !resultsSectionRef.current || !new URLSearchParams(window.location.search).get('find')) return
    findScrolledRef.current = true
    window.setTimeout(() => resultsSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 100)
  }, [foundJobs, jobs])

  useEffect(() => {
    if (csrf) return
    const timer = window.setInterval(() => { void loadSession() }, 3000)
    return () => window.clearInterval(timer)
  }, [csrf])

  const loadComfy = async (forceLogs = false) => {
    if (comfyLoadInFlightRef.current) return
    comfyLoadInFlightRef.current = true
    try {
      const logQuery = comfyLogCleared && comfyLogOffset !== null
        ? `/api/comfy/logs?tail=400&since=${comfyLogOffset}`
        : '/api/comfy/logs?tail=400'
      const [statusResponse, logsResponse] = await Promise.all([
        fetch('/api/comfy/status', { cache: 'no-store' }),
        fetch(logQuery, { cache: 'no-store' }),
      ])
      if (!statusResponse.ok || !logsResponse.ok) throw new Error('ComfyUI status unavailable')
      const status = await statusResponse.json()
      const logs = await logsResponse.json()
      setComfyRunning(Boolean(status.running))
      setComfyResponsive(status.responsive !== false)
      if (forceLogs || !comfyLogCleared || comfyLogOffset !== null) setComfyLogs(Array.isArray(logs.lines) ? logs.lines : [])
      if (typeof logs.size === 'number' && comfyLogCleared && comfyLogOffset === null) setComfyLogOffset(logs.size)
      setComfyError('')
    } catch {
      setComfyError('Unable to read ComfyUI status')
    } finally {
      setComfyLoading(false)
      comfyLoadInFlightRef.current = false
    }
  }

  const releaseRecordingStream = () => {
    recordingStreamRef.current?.getTracks().forEach(track => track.stop())
    recordingStreamRef.current = null
  }

  const stopRecording = () => {
    const recorder = recorderRef.current
    if (!recorder) return
    if (recorder.state === 'inactive') {
      releaseRecordingStream()
      recorderRef.current = null
      setIsRecording(false)
      return
    }
    recorder.stop()
  }

  const cancelRecording = () => {
    discardRecordingRef.current = true
    const recorder = recorderRef.current
    if (recorder && recorder.state !== 'inactive') {
      recorder.stop()
      return
    }
    releaseRecordingStream()
    recorderRef.current = null
    setIsRecording(false)
    setRecordingSeconds(0)
  }

  const startRecording = async (target: 'lip_sync' | 'reference' = 'lip_sync') => {
    if (isRecording) return
    clearMainError('recording')
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setMainError('recording', 'הדפדפן הזה לא תומך בהקלטה מהמיקרופון')
      return
    }
    let stream: MediaStream | null = null
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mimeCandidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/ogg']
      const mimeType = mimeCandidates.find(candidate => MediaRecorder.isTypeSupported(candidate)) || ''
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
      const recordedMimeType = mimeType || 'audio/webm'
      recordingChunksRef.current = []
      recordingStartedAtRef.current = Date.now()
      recordingTargetRef.current = target
      discardRecordingRef.current = false
      recordingStreamRef.current = stream
      recorderRef.current = recorder
      recorder.ondataavailable = event => {
        if (event.data.size > 0) recordingChunksRef.current.push(event.data)
      }
      recorder.onstop = () => {
        const shouldDiscard = discardRecordingRef.current
        discardRecordingRef.current = false
        const chunks = recordingChunksRef.current
        recordingChunksRef.current = []
        const seconds = Math.min(60, Math.max(0, (Date.now() - recordingStartedAtRef.current) / 1000))
        const baseMimeType = (recorder.mimeType || recordedMimeType).split(';')[0] || 'audio/webm'
        recorderRef.current = null
        releaseRecordingStream()
        setIsRecording(false)
        setRecordingSeconds(seconds)
        if (shouldDiscard) return
        if (seconds < 0.5 || !chunks.length) {
          setMainError('recording', 'ההקלטה קצרה מדי. הקליטי לפחות חצי שנייה')
          return
        }
        const blob = new Blob(chunks, { type: baseMimeType })
        const extension = baseMimeType.includes('ogg') ? 'ogg' : 'webm'
        const prefix = target === 'reference' ? 'reference-recording' : 'lip-sync-recording'
        const file = new File([blob], `${prefix}-${Date.now()}.${extension}`, { type: baseMimeType })
        if (target === 'reference') setReferenceAudio(file)
        else {
          setLipSyncAudio(file)
          setAudioTrimStart(0)
        }
        setMainError('recording')
        feedback.notify('success', target === 'reference' ? 'Reference audio recording saved' : 'Lip-sync audio recording saved')
      }
      recorder.onerror = () => {
        discardRecordingRef.current = true
        setMainError('recording', 'ההקלטה נכשלה. בדקי שהמיקרופון זמין ונסי שוב')
        if (recorder.state !== 'inactive') recorder.stop()
      }
      recorder.start(250)
      setRecordingSeconds(0)
      setIsRecording(true)
    } catch {
      stream?.getTracks().forEach(track => track.stop())
      setMainError('recording', 'אין גישה למיקרופון. אפשרי הרשאת מיקרופון בדפדפן ונסי שוב')
    }
  }

  useEffect(() => {
    if (!isRecording) return
    const timer = window.setInterval(() => {
      const elapsed = (Date.now() - recordingStartedAtRef.current) / 1000
      if (elapsed >= 59.8) {
        setRecordingSeconds(60)
        stopRecording()
        return
      }
      setRecordingSeconds(elapsed)
    }, 200)
    return () => window.clearInterval(timer)
  }, [isRecording])

  useEffect(() => () => {
    discardRecordingRef.current = true
    if (recorderRef.current && recorderRef.current.state !== 'inactive') recorderRef.current.stop()
    releaseRecordingStream()
  }, [])

  useEffect(() => {
    void loadComfy()
    const timer = window.setInterval(() => { void loadComfy() }, 2000)
    return () => window.clearInterval(timer)
  }, [comfyLogCleared, comfyLogOffset])

  useEffect(() => {
    if (!openingFrame) { setOpeningPreview(''); return }
    const url = URL.createObjectURL(openingFrame); setOpeningPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [openingFrame])

  useEffect(() => {
    if (!closingFrame) { setClosingPreview(''); return }
    const url = URL.createObjectURL(closingFrame); setClosingPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [closingFrame])

  useEffect(() => {
    if (!lipSyncAudio) {
      setLipSyncAudioPreview('')
      setLipSyncAudioDuration(null)
      setAudioTrimStart(0)
      return
    }
    const url = URL.createObjectURL(lipSyncAudio)
    setLipSyncAudioPreview(url)
    const probe = new Audio()
    probe.preload = 'metadata'
    probe.onloadedmetadata = () => {
      if (Number.isFinite(probe.duration) && probe.duration > 0) {
        setLipSyncAudioDuration(probe.duration)
      }
    }
    probe.src = url
    return () => {
      probe.removeAttribute('src')
      probe.load()
      URL.revokeObjectURL(url)
    }
  }, [lipSyncAudio])

  // Issue #88: Context-Loop locks a lip-sync long take's voice track to the take's clock, so its window is what the take
  // delivers (part 1 + each later part's new frames), shorter than parts x length. (Singularity has no engine fallback.)
  // Issue #107: a Singularity reference take (single or long) can carry a song as locked audio, so the lips and the
  // movement follow it and the take keeps it as its sound. The file must start where the take starts.
  const lockedSoundtrackOn = mode === 'reference' && preferences.engine === 'singularity' && preferences.skinTier !== 'skin_app'
  const lipSyncLongTakeParts = mode === 'lip_sync' && preferences.engine === 'singularity' && preferences.skinTier !== 'skin_app' ? (preferences.skinOptions.parts ?? 1) : 1
  const lipSyncWindow = lipSyncLongTakeParts > 1
    ? longTakeDeliveredSeconds(lipSyncLongTakeParts, preferences.skinOptions.part_seconds === 15 ? 'hard' : preferences.skinOptions.continuity ?? 'visual', preferences.skinOptions.part_seconds ?? LONG_TAKE_PART_SECONDS, preferences.skinOptions.part_cuts ?? [])
    : duration
  const maxAudioStart = lipSyncAudioDuration
    ? lipSyncAudioDuration > lipSyncWindow + 0.08
      ? Math.max(0, lipSyncAudioDuration - lipSyncWindow)
      : Math.max(0, lipSyncAudioDuration - 0.1)
    : 0

  useEffect(() => {
    if (mode !== 'lip_sync' || !lipSyncAudioDuration) return
    setAudioTrimStart(current => Math.min(Math.max(0, current), maxAudioStart))
  }, [mode, lipSyncAudioDuration, lipSyncWindow, maxAudioStart])

  const audioPreviewIsTrimmed = mode === 'lip_sync' && !!lipSyncAudioDuration && (lipSyncAudioDuration > lipSyncWindow + 0.08 || audioTrimStart > 0.01)
  const audioPreviewEnd = audioPreviewIsTrimmed && lipSyncAudioDuration
    ? Math.min(lipSyncAudioDuration, audioTrimStart + lipSyncWindow)
    : null
  const syncLipSyncAudioPreview = () => {
    const audio = lipSyncAudioElementRef.current
    if (!audio || !audioPreviewIsTrimmed || audioPreviewEnd === null) return
    if (audio.currentTime < audioTrimStart || audio.currentTime >= audioPreviewEnd) audio.currentTime = audioTrimStart
  }
  const stopAtLipSyncAudioPreviewEnd = () => {
    const audio = lipSyncAudioElementRef.current
    if (!audio || !audioPreviewIsTrimmed || audioPreviewEnd === null) return
    if (audio.currentTime >= audioPreviewEnd - 0.02) {
      audio.pause()
      audio.currentTime = audioTrimStart
    }
  }

  useEffect(() => {
    const audio = lipSyncAudioElementRef.current
    if (!audio || mode !== 'lip_sync') return
    audio.pause()
    if (audioPreviewIsTrimmed) audio.currentTime = audioTrimStart
  }, [mode, lipSyncAudioPreview, audioPreviewIsTrimmed, audioTrimStart, duration])

  useEffect(() => {
    localStorage.setItem(preferenceKey, JSON.stringify(preferences))
  }, [preferences])

  useEffect(() => {
    if (!confirming) return
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === 'Escape') setConfirming(false) }
    document.addEventListener('keydown', closeOnEscape)
    return () => document.removeEventListener('keydown', closeOnEscape)
  }, [confirming])

  const paragraphCount = useMemo(() => batch ? prompt.trim().split(/\n\s*\n/).filter(Boolean).length : 1, [prompt, batch])
  const effectiveEngine: Engine = mode === 'reference' && preferences.engine === 'turbo' && !referenceTurboReady
    ? 'standard'
    : preferences.engine === 'fused_sla' && !fusedSlaReady
        ? 'turbo'
      : preferences.engine === 'ltx' && (mode === 'reference' ? !ltxReferenceReady : !ltxReady)
        ? 'turbo'
      : (preferences.engine === 'singularity' && !singularityReady) || (preferences.engine === 'pika' && (!pikaReady || !PIKA_MODES.includes(mode))) || (preferences.engine === 'omni' && (!omniReady || mode !== 'reference'))
        ? mode === 'reference' ? 'standard' : 'turbo'
      : preferences.engine
  // Pika Turbo 4-step was lab-tested with Sage only, in opening frame, first + last and lip-sync.
  const pikaTurbo = effectiveEngine === 'pika' && preferences.pikaSpeed === 'turbo4' && pikaTurboReady && PIKA_TURBO_MODES.includes(mode)
  const allowedAttentionModes = (pikaTurbo ? ['sage' as AttentionMode] : effectiveEngine === 'pika' && (mode === 'opening' || mode === 'frames') ? ['standard' as AttentionMode, 'sage' as AttentionMode] : ATTENTION_MODES_BY_ENGINE[effectiveEngine] || ['standard'])
    .filter(attention => attention !== 'int8' || (INT8_MODES_BY_ENGINE[effectiveEngine] || []).includes(mode))
  const effectiveAttention: AttentionMode = allowedAttentionModes.includes(preferences.attentionMode) ? preferences.attentionMode : allowedAttentionModes[0]
  const effectiveFusedWorkflow: FusedWorkflow = effectiveEngine !== 'fused_sla'
    ? 'direct'
    : mode === 'reference'
    ? preferences.fusedWorkflow === 'ref2va_multiref' && (fusedRef2vaMultirefReady || fusedRef2vaReady) ? 'ref2va_multiref' : 'ref2va'
    : mode === 'lip_sync'
      ? 'direct'
    : mode === 'text'
        ? preferences.fusedWorkflow === 'ref2va' || preferences.fusedWorkflow === 'ref2va_multiref' || preferences.fusedWorkflow === 'i2v_fl2v' ? 'direct' : preferences.fusedWorkflow
        : preferences.fusedWorkflow === 'ref2va' || preferences.fusedWorkflow === 'ref2va_multiref' ? 'i2v_fl2v' : preferences.fusedWorkflow
  const effectiveEncoder: Encoder = mode === 'lip_sync' || effectiveEngine === 'fused_sla' || effectiveEngine === 'singularity' || effectiveEngine === 'pika' || effectiveEngine === 'omni' ? 'native' : preferences.encoder
  const skinAspect: '9:16' | '16:9' = preferences.aspect === '16:9' ? '16:9' : '9:16'
  const effectiveSkinTier: SkinTier = mode === 'reference' && preferences.skinTier === 'skin_app' ? 'skin_god' : preferences.skinTier
  // Pika sampler (lcm on Pika's 6 fixed sigmas): steps, scheduler, shift and tail steps do not apply.
  const skinPikaFlow = effectiveEngine === 'singularity' && effectiveSkinTier !== 'skin_app' && preferences.skinOptions.flow === 'pika'
  // Issue #88: every mode but closing frame (lab 2026-11-24: text, opening frame, first + last and lip-sync all work)
  const longTakeAllowed = effectiveEngine === 'singularity' && LONG_TAKE_MODES.includes(mode) && effectiveSkinTier !== 'skin_app'
  const longTakeParts: LongTakeParts = longTakeAllowed ? (preferences.skinOptions.parts ?? 1) : 1
  const longTakePartSeconds: LongTakePartSeconds = preferences.skinOptions.part_seconds ?? LONG_TAKE_PART_SECONDS
  // Issue #95: a long take of 15 s parts runs at 0.8 MP with Hard picture (the lab run), and other long takes do not
  // use 0.8 MP. Issue #97: a single job may run at 0.8 MP (up to 15 s).
  const longTake15 = longTakeParts > 1 && longTakePartSeconds === 15
  const skinMegapixels: SkinMegapixels = longTake15 ? 0.8 : longTakeParts > 1 && preferences.skinMegapixels === 0.8 ? 1 : preferences.skinMegapixels
  const skinMaxSeconds = SKIN_MAX_SECONDS[skinMegapixels]
  const longTakeContinuity: LongTakeContinuity = longTake15 ? 'hard' : preferences.skinOptions.continuity ?? 'visual'
  const referenceRolesUsed = mode === 'reference' && effectiveEngine === 'singularity' && referenceImages.length > 0 && (referenceRoles.some(role => role !== 'full') || referenceCrops.some(Boolean))
  const longTakeCuts: PartCut[] = Array.from({ length: longTakeParts }, (_, index) => index === 0 ? 'continue' : (preferences.skinOptions.part_cuts?.[index] ?? 'continue'))
  const longTakeCutsUsed = longTakeParts > 1 && longTakeCuts.some(cut => cut !== 'continue')
  const effectiveSkinOptions: SkinOptions = { ...preferences.skinOptions, flow: skinPikaFlow ? 'pika' : 't8', parts: longTakeParts, part_seconds: longTakePartSeconds, continuity: longTakeContinuity, part_cuts: longTakeCutsUsed ? longTakeCuts : [],
    ref_roles: referenceRolesUsed ? referenceImages.map((_, index) => referenceRoles[index] ?? 'full') : [], ref_crops: referenceRolesUsed ? referenceImages.map((_, index) => referenceCrops[index] ?? null) : [] }
  const omniMegapixels: OmniMegapixels = preferences.omniMegapixels
  const fusedWorkflowHasFixedSteps = effectiveFusedWorkflow === 'i2v_fl2v' || effectiveFusedWorkflow === 'derope' || effectiveFusedWorkflow === 'dyrope'
  const generationSteps = effectiveEngine === 'omni'
    ? 8
    : effectiveEngine === 'pika'
    ? pikaTurbo ? 4 : 6
    : effectiveEngine === 'singularity'
    ? skinPikaFlow ? 6 : preferences.skinSteps
    : effectiveEngine === 'ltx'
    ? 8
    : mode === 'reference' && effectiveEngine === 'turbo'
    ? 4
    : effectiveEngine === 'turbo'
      ? preferences.turboSteps
      : effectiveEngine === 'fused_sla'
        ? fusedWorkflowHasFixedSteps ? 4 : preferences.fusedSlaSteps
        : effectiveEngine === 'spectrum'
          ? preferences.spectrumSteps
          : preferences.standardSteps
  const stepRange = effectiveEngine === 'omni'
    ? { min: 8, max: 8, recommended: 8 }
    : effectiveEngine === 'pika'
    ? pikaTurbo ? { min: 4, max: 4, recommended: 4 } : { min: 6, max: 6, recommended: 6 }
    : effectiveEngine === 'singularity'
    ? skinPikaFlow ? { min: 6, max: 6, recommended: 6 } : { min: 4, max: 16, recommended: 8 }
    : effectiveEngine === 'ltx'
    ? { min: 8, max: 8, recommended: 8 }
    : effectiveEngine === 'fused_sla'
    ? fusedWorkflowHasFixedSteps ? { min: 4, max: 4, recommended: 4 } : { min: 4, max: 8, recommended: 4 }
    : effectiveEngine === 'turbo'
    ? preferences.turboProfile === 'v4' ? { min: 4, max: 8, recommended: 6 } : { min: 4, max: 12, recommended: 4 }
    : effectiveEngine === 'spectrum' ? { min: 8, max: 30, recommended: 16 } : { min: 8, max: 30, recommended: 20 }
  const ltxReference = effectiveEngine === 'ltx' && mode === 'reference'
  const effectiveLtxReferenceModel: LtxReferenceModel = preferences.ltxReferenceModel === '2.3'
    ? ltx23ReferenceReady ? '2.3' : '2.5'
    : ltx25ReferenceReady ? '2.5' : '2.3'
  const ltxVideoOptions = effectiveEngine === 'ltx' && LTX_OPTION_MODES.includes(mode)
  const ltxSize = ltxReference ? LTX_REFERENCE_SIZE : LTX_SIZES[preferences.ltxQuality][preferences.aspect]
  const calculatedResolution = effectiveEngine === 'ltx'
    ? { id: `${ltxSize[0]}x${ltxSize[1]}`, width: ltxSize[0], height: ltxSize[1] }
    : effectiveEngine === 'omni'
    ? { id: `${OMNI_SIZES[omniMegapixels][skinAspect][0]}x${OMNI_SIZES[omniMegapixels][skinAspect][1]}`, width: OMNI_SIZES[omniMegapixels][skinAspect][0], height: OMNI_SIZES[omniMegapixels][skinAspect][1] }
    : effectiveEngine === 'pika'
    ? { id: `${SKIN_SIZES[1.5][skinAspect][0]}x${SKIN_SIZES[1.5][skinAspect][1]}`, width: SKIN_SIZES[1.5][skinAspect][0], height: SKIN_SIZES[1.5][skinAspect][1] }
    : effectiveEngine === 'singularity'
    ? { id: `${SKIN_SIZES[skinMegapixels][skinAspect][0]}x${SKIN_SIZES[skinMegapixels][skinAspect][1]}`, width: SKIN_SIZES[skinMegapixels][skinAspect][0], height: SKIN_SIZES[skinMegapixels][skinAspect][1] }
    : dimensionsFor(preferences.aspect, preferences.megapixels)
  const requestedFrames = Math.max(5, Math.round(duration * 24))
  const h3Frames = requestedFrames + (5 - requestedFrames % 17) % 17
  // LTX's distilled single pass ran about 4x faster per pixel than H3 Turbo in the lab.
  const engineLoadFactor = effectiveEngine === 'ltx' ? 0.25 : effectiveEngine === 'spectrum' ? 1.8 : effectiveEngine === 'fused_sla' && (effectiveFusedWorkflow === 'derope' || effectiveFusedWorkflow === 'dyrope') ? 2 : 1
  const promptMultiplier = batch ? Math.max(1, paragraphCount) : 1
  const relativeLoad = calculatedResolution.width * calculatedResolution.height * duration * generationSteps * engineLoadFactor * promptMultiplier / (736 * 416 * 5 * 4)
  const loadLevel = relativeLoad >= 5 ? 'very-heavy' : relativeLoad >= 2 ? 'heavy' : 'normal'
  const loadLabel = loadLevel === 'very-heavy' ? 'כבד מאוד' : loadLevel === 'heavy' ? 'כבד' : 'רגיל'
  const needsConfirmation = effectiveEngine === 'spectrum' || effectiveEncoder === 'clipproj' || (effectiveEngine === 'turbo' && preferences.turboProfile === 'v4') || (effectiveEngine === 'fused_sla' && (effectiveFusedWorkflow !== 'direct' || generationSteps === 8)) || connected || relativeLoad >= 2 || (batch && paragraphCount >= 5)
  const queued = jobs.filter(j => j.status === 'queued')
  const active = jobs.filter(j => ['starting', 'running', 'verifying'].includes(j.status))
  const history = jobs.filter(j => !['queued', 'starting', 'running', 'verifying'].includes(j.status))
  const activeSequences = sequences.filter(item => ['starting', 'running', 'verifying'].includes(item.status))
  const queuedSequences = sequences.filter(item => item.status === 'queued')
  const sequenceHistory = sequences.filter(item => !['queued', 'starting', 'running', 'verifying'].includes(item.status))
  const assignmentFor = (type: 'job'|'sequence', id: string) => library.assignments.find(item => item.source_type === type && item.source_id === id)
  const assetVisible = (type: 'job'|'sequence', id: string) => {
    const assignment = assignmentFor(type, id)
    if (libraryProject === 'all') return true
    if (libraryProject === 'unassigned') return !assignment
    if (assignment?.project_id !== libraryProject) return false
    return libraryFolder === 'all' || (libraryFolder === 'root' ? !assignment.folder_id : assignment.folder_id === libraryFolder)
  }
  const visibleHistory = history.filter(job => assetVisible('job', job.id))
  const visibleSequenceHistory = sequenceHistory.filter(sequence => assetVisible('sequence', sequence.id))
  const visibleResultAssets: ResultAsset[] = [
    ...visibleHistory.map(job => ({ kind: 'job' as const, id: job.id, created_at: job.created_at, job })),
    ...visibleSequenceHistory.map(sequence => ({ kind: 'sequence' as const, id: sequence.id, created_at: sequence.created_at, sequence })),
  ].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))
  // Mount history progressively so mobile browsers do not create every video
  // element at once. All records remain loaded for counts and bulk actions.
  // While searching (issue #98) the tree shows the matches from the whole job table, in every project.
  const findPieces = findQuery.toLowerCase().split(/[\s,;]+/).map(token => token.replace(/^[`'"(\[<]+|[`'")\]>]+$/g, '')).filter(token => token.length > 1)
  const findSequences = findPieces.length ? sequenceHistory.filter(sequence => findPieces.some(piece => `${sequence.id} ${sequence.title}`.toLowerCase().includes(piece))) : []
  const foundResultAssets: ResultAsset[] = [
    ...(foundJobs || []).filter(job => !['queued', 'starting', 'running', 'verifying'].includes(job.status)).map(job => ({ kind: 'job' as const, id: job.id, created_at: job.created_at, job })),
    ...findSequences.map(sequence => ({ kind: 'sequence' as const, id: sequence.id, created_at: sequence.created_at, sequence })),
  ]  // server order: most matching pieces first, then newest
  const foundActiveCount = (foundJobs || []).filter(job => ['queued', 'starting', 'running', 'verifying'].includes(job.status)).length
  const displayedResultAssets = findQuery ? foundResultAssets : visibleResultAssets
  // Bulk delete also needs to cover failed and canceled history entries. Only
  // completed entries have a generated file that can be moved to a folder.
  const bulkCandidates = visibleResultAssets.filter(asset => {
    if (!bulkSourceProject) return false
    if (bulkSourceProject === 'all') return true
    const assignment = assignmentFor(asset.kind, asset.id)
    if (bulkSourceProject === 'unassigned') return !assignment
    if (assignment?.project_id !== bulkSourceProject) return false
    if (!bulkSourceFolder || bulkSourceFolder === 'all') return true
    return bulkSourceFolder === 'root' ? !assignment.folder_id : assignment.folder_id === bulkSourceFolder
  })
  const bulkVisibleKeys = bulkCandidates.map(asset => `${asset.kind}:${asset.id}`)
  const bulkMovableKeys = visibleResultAssets.filter(asset => asset.kind === 'job' ? asset.job.status === 'completed' : asset.sequence.status === 'completed').map(asset => `${asset.kind}:${asset.id}`)
  const bulkHasUnmovableSelection = bulkSelected.some(key => !bulkMovableKeys.includes(key))
  const allBulkVisibleSelected = bulkVisibleKeys.length > 0 && bulkVisibleKeys.every(key => bulkSelected.includes(key))
  const queuedTasks = [
    ...queued.map(job => ({ kind: 'job' as const, position: job.position || Number.MAX_SAFE_INTEGER, job })),
    ...queuedSequences.map(sequence => ({ kind: 'sequence' as const, position: sequence.position, sequence })),
  ].sort((a, b) => a.position - b.position)
  const toggleQueue = () => setQueueCollapsed(current => {
    const next = !current
    try { localStorage.setItem(queueCollapsedKey, next ? '1' : '0') } catch { /* storage unavailable: keep it for this page only */ }
    return next
  })

  const mutate = async (url: string, method = 'POST', body?: BodyInit, sessionToken = csrf) => {
    const controller = new AbortController()
    const timeoutId = window.setTimeout(() => controller.abort(), MUTATION_TIMEOUT_MS)
    try {
      const response = await fetch(url, { method, headers: { 'X-CSRF-Token': sessionToken }, body, signal: controller.signal })
      const raw = await response.text()
      let data: Record<string, any> = {}
      try { data = raw ? JSON.parse(raw) : {} } catch { /* preserve the raw server response below */ }
      if (!response.ok) {
        const detail = typeof data.detail === 'string' ? data.detail : raw.trim() || `HTTP ${response.status}`
        throw new Error(detail)
      }
      await load(true)
      return data
    } catch (error) {
      if (error && typeof error === 'object' && 'name' in error && error.name === 'AbortError') {
        throw new Error('The request timed out before the server confirmed it. Check the connection and try again.')
      }
      throw error
    } finally {
      window.clearTimeout(timeoutId)
    }
  }

  const bulkMutation = async (url: string, method = 'POST', body?: unknown) => {
    const sessionToken = csrf || await loadSession()
    if (!sessionToken) throw new Error('החיבור לשרת עדיין מתחבר. נסי שוב בעוד רגע')
    const response = await fetch(url, {
      method,
      headers: { 'X-CSRF-Token': sessionToken, ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    const raw = await response.text()
    let data: Record<string, any> = {}
    try { data = raw ? JSON.parse(raw) : {} } catch { /* preserve the raw response below */ }
    if (!response.ok) {
      const detail = typeof data.detail === 'string' ? data.detail : raw.trim() || `HTTP ${response.status}`
      throw new Error(detail)
    }
    return data
  }

  const jsonBody = (value: unknown) => new Blob([JSON.stringify(value)], { type: 'application/json' })

  const createStudioProject = async () => {
    const name = (await appModal.askPrompt({
      title: 'יצירת פרויקט חדש',
      message: 'השם הזה ישמש גם כשם התיקייה ב־Windows.',
      placeholder: 'שם הפרויקט',
      confirmLabel: 'יצירה',
      required: true,
    }))?.trim()
    if (!name) return
    try {
      const created = await mutate('/api/library/projects', 'POST', jsonBody({ name }))
      setLibraryProject(created.id); setLibraryFolder('all'); setDestinationProject(created.id); setDestinationFolder('')
      feedback.notify('success', `Project “${created.name || name}” created`)
    } catch (e) { setMainError('library', e instanceof Error ? e.message : 'Could not create project') }
  }

  const createStudioFolder = async (projectId: string) => {
    const name = (await appModal.askPrompt({
      title: 'יצירת תיקייה',
      message: 'השם הזה ישמש גם כשם התיקייה בדיסק.',
      placeholder: 'שם התיקייה',
      confirmLabel: 'יצירה',
      required: true,
    }))?.trim()
    if (!name) return
    try { await mutate(`/api/library/projects/${projectId}/folders`, 'POST', jsonBody({ name })); feedback.notify('success', `Folder “${name}” created`) }
    catch (e) { setMainError('library', e instanceof Error ? e.message : 'Could not create folder') }
  }

  const renameStudioProject = async (project: LibraryProject) => {
    const name = (await appModal.askPrompt({
      title: 'שינוי שם פרויקט',
      message: 'שינוי השם יעדכן גם את תיקיית הפרויקט בדיסק.',
      defaultValue: project.name,
      confirmLabel: 'שמירת שם',
      required: true,
    }))?.trim()
    if (!name || name === project.name) return
    try { await mutate(`/api/library/projects/${project.id}`, 'PATCH', jsonBody({ name })); feedback.notify('success', `Project renamed to “${name}”`) }
    catch (e) { setMainError('library', e instanceof Error ? e.message : 'Could not rename project') }
  }

  const renameStudioFolder = async (project: LibraryProject, folder: LibraryFolder) => {
    const name = (await appModal.askPrompt({
      title: 'שינוי שם תיקייה',
      message: 'שינוי השם יעדכן את התיקייה בדיסק.',
      defaultValue: folder.name,
      confirmLabel: 'שמירת שם',
      required: true,
    }))?.trim()
    if (!name || name === folder.name) return
    try { await mutate(`/api/library/projects/${project.id}/folders/${folder.id}`, 'PATCH', jsonBody({ name })); feedback.notify('success', `Folder renamed to “${name}”`) }
    catch (e) { setMainError('library', e instanceof Error ? e.message : 'Could not rename folder') }
  }

  const deleteStudioProject = async (project: LibraryProject) => {
    if (!await appModal.askConfirm({
      title: 'מחיקת פרויקט ריק',
      message: `למחוק את הפרויקט הריק „${project.name}” ואת תיקייתו בדיסק?`,
      confirmLabel: 'מחיקה',
      danger: true,
    })) return
    try { await mutate(`/api/library/projects/${project.id}`, 'DELETE'); setLibraryProject('all'); setLibraryFolder('all'); feedback.notify('success', `Project “${project.name}” deleted`) }
    catch (e) { setMainError('library', e instanceof Error ? e.message : 'Could not delete project') }
  }

  const deleteStudioFolder = async (project: LibraryProject, folder: LibraryFolder) => {
    if (!await appModal.askConfirm({
      title: 'מחיקת תיקייה ריקה',
      message: `למחוק את התיקייה „${folder.name}” מהפרויקט „${project.name}”?`,
      confirmLabel: 'מחיקה',
      danger: true,
    })) return
    try { await mutate(`/api/library/projects/${project.id}/folders/${folder.id}`, 'DELETE'); setLibraryFolder('all'); feedback.notify('success', `Folder “${folder.name}” deleted`) }
    catch (e) { setMainError('library', e instanceof Error ? e.message : 'Could not delete folder') }
  }

  const openAssetEditor = (type: 'job'|'sequence', id: string, label: string) => {
    // Release any active metadata/range request before Windows attempts to
    // move the selected MP4. The backend also retries short-lived locks.
    document.querySelectorAll('video').forEach(video => video.pause())
    clearMainError('asset')
    const assignment = assignmentFor(type, id)
    setEditingAsset({ type, id, label })
    setEditProject(assignment?.project_id || '')
    setEditFolder(assignment?.folder_id || '')
    setEditFilename(assignment?.filename?.replace(/\.mp4$/i, '') || '')
  }

  const saveAssetLocation = async () => {
    if (!editingAsset) return
    clearMainError('asset')
    try {
      const original = assignmentFor(editingAsset.type, editingAsset.id)
      const currentBase = original?.filename?.replace(/\.mp4$/i, '') || ''
      await mutate(`/api/library/assets/${editingAsset.type}/${editingAsset.id}/location`, 'PATCH', jsonBody({ project_id: editProject || null, folder_id: editProject ? editFolder || null : null }))
      if (editProject && editFilename.trim() && editFilename.trim() !== currentBase) {
        await mutate(`/api/library/assets/${editingAsset.type}/${editingAsset.id}/name`, 'PATCH', jsonBody({ name: editFilename.trim() }))
      }
      setEditingAsset(null)
      feedback.notify('success', 'Asset location and name saved')
    } catch (e) { setMainError('asset', e instanceof Error ? e.message : 'Could not organize asset') }
  }

  const deleteGeneratedAsset = async (type: 'job'|'sequence', id: string, label: string) => {
    if (!await appModal.askConfirm({
      title: 'מחיקת נכס',
      message: `למחוק את „${label}”? פעולה זו מוחקת לצמיתות גם את קובץ הווידאו מהדיסק.`,
      confirmLabel: 'מחיקה לצמיתות',
      danger: true,
    })) return
    try { await mutate(type === 'job' ? `/api/jobs/${id}` : `/api/sequences/${id}`, 'DELETE'); feedback.notify('success', 'Asset deleted') }
    catch (e) { setMainError('library', e instanceof Error ? e.message : 'Could not delete asset') }
  }

  const rerunJob = async (job: Job) => {
    if (rerunLoading || !['completed', 'failed'].includes(job.status)) return
    const assets = job.source_assets || []
    const reuseAssets = assets.length > 0 && await appModal.askConfirm({
      title: 'טעינת קבצי המקור מחדש',
      message: `לעבודה הזו יש ${assets.length} קבצי מקור. אישור יטען אותם מחדש; ביטול יטען רק את ההגדרות בלי הקבצים.`,
      confirmLabel: 'טען קבצים',
    })
    clearMainError('generation')
    setRerunLoading(job.id)
    try {
      const loadedAssets = reuseAssets
        ? await Promise.all(assets.map(async asset => {
            const response = await fetch(asset.url, { cache: 'no-store' })
            if (!response.ok) throw new Error(`לא ניתן לטעון את ${asset.name}`)
            const blob = await response.blob()
            return { ...asset, file: new File([blob], asset.name, { type: blob.type || 'application/octet-stream' }) }
          }))
        : []
      const files = new Map(loadedAssets.map(asset => [asset.field, asset.file]))
      const jobEngine = job.engine || 'turbo'
      const aspect = aspectOptions.includes(job.aspect_ratio as Aspect) ? job.aspect_ratio as Aspect : '16:9'
      const megapixels = job.megapixels ?? Math.max(0.1, Math.min(2, (job.width * job.height) / 1_000_000))
      const matchingResolution = resolutions.find(item => item.width === job.width && item.height === job.height)
      setPage('studio')
      setPrompt(job.prompt)
      setMode(job.mode)
      setDuration(Math.max(0.5, Math.min(job.engine === 'singularity' ? 90 : 60, job.duration)))  // 90: a 9-part long take (issue #84)
      setBatch(false)
      setConnected(false)
      setNoAudio(Boolean(job.no_audio))
      setNoLimits(Boolean(job.no_limits))
      setSeedEnabled(Boolean(job.seed))
      setSeedInput(job.seed || '')
      setAudioTrimStart(Math.max(0, Number(job.audio_start) || 0))
      const assignment = assignmentFor('job', job.id)
      setDestinationProject(assignment?.project_id || '')
      setDestinationFolder(assignment?.folder_id || '')
      setPreferences(current => ({
        ...current,
        engine: jobEngine,
        encoder: job.encoder || 'native',
        turboProfile: job.turbo_profile || current.turboProfile,
        attentionMode: isAttentionMode(job.attention_mode) ? job.attention_mode : 'standard',
        ltxQuality: jobEngine === 'ltx' ? ltxQualityForSize(job.width, job.height) : current.ltxQuality,
        ltxReferenceModel: job.ltx_reference_model === '2.3' || job.ltx_reference_model === '2.5' ? job.ltx_reference_model : current.ltxReferenceModel,
        ltxRecipe: jobEngine === 'ltx' ? (job.ltx_recipe === 'official' ? 'official' : 'app') : current.ltxRecipe,
        pikaSpeed: jobEngine === 'pika' ? (job.workflow_variant === 'turbo4' ? 'turbo4' : 'direct') : current.pikaSpeed,
        omniMegapixels: jobEngine === 'omni' && (job.megapixels === 0.6 || job.megapixels === 1 || job.megapixels === 1.5) ? job.megapixels : current.omniMegapixels,
        ltxSharpDecode: jobEngine === 'ltx' ? Boolean(job.ltx_sharp_decode) : current.ltxSharpDecode,
        ltxCalmSampler: jobEngine === 'ltx' ? Boolean(job.ltx_calm_sampler) : current.ltxCalmSampler,
        turboSteps: jobEngine === 'turbo' ? Math.max(4, Math.min(12, job.steps)) : current.turboSteps,
        fusedSlaSteps: jobEngine === 'fused_sla' ? Math.max(4, Math.min(8, job.steps)) : current.fusedSlaSteps,
        fusedWorkflow: jobEngine === 'fused_sla' && isFusedWorkflow(job.workflow_variant) ? job.workflow_variant : current.fusedWorkflow,
        skinTier: jobEngine === 'singularity' && isSkinTier(job.workflow_variant) ? job.workflow_variant : current.skinTier,
        // Issue #93: a Singularity rerun brings back its own options (model, sampler, long-take parts, cuts), size and
        // steps; the picture roles come back with the pictures below.
        skinOptions: jobEngine === 'singularity' ? rerunSkinOptions(job.skin_options_json) : current.skinOptions,
        skinMegapixels: jobEngine === 'singularity' ? (job.megapixels !== undefined && job.megapixels > 1 ? 1.5 : job.megapixels === 0.8 ? 0.8 : 1) : current.skinMegapixels,
        skinSteps: jobEngine === 'singularity' ? Math.max(4, Math.min(16, job.steps)) : current.skinSteps,
        standardSteps: jobEngine === 'standard' ? Math.max(8, Math.min(30, job.steps)) : current.standardSteps,
        spectrumSteps: jobEngine === 'spectrum' ? Math.max(8, Math.min(30, job.steps)) : current.spectrumSteps,
        resolution: matchingResolution?.id || current.resolution,
        aspect,
        megapixels,
      }))
      setReferenceImages([])
      setReferenceVideos([])
      setReferenceAudio(null)
      setLipSyncAudio(null)
      setOpeningFrame(null)
      setClosingFrame(null)
      setEndFrames([])
      if (reuseAssets) {
        const referenceImages = loadedAssets.filter(asset => asset.field.startsWith('reference_image_')).map(asset => asset.file)
        if (jobEngine === 'singularity') pendingReferenceRoles.current = rerunReferenceRoles(job.skin_options_json)
        const referenceVideos = loadedAssets.filter(asset => asset.field.startsWith('reference_video_')).map(asset => asset.file)
        setReferenceImages(referenceImages)
        setReferenceVideos(referenceVideos)
        setReferenceAudio(files.get('reference_audio') || null)
        setLipSyncAudio(files.get('audio') || null)
        setOpeningFrame(files.get('first_frame') || files.get('image') || null)
        setClosingFrame(files.get('last_frame') || null)
        // issue #93: a first + last long take's end images, in part order
        setEndFrames(loadedAssets.filter(asset => asset.field.startsWith('end_frame_'))
          .sort((a, b) => Number(a.field.slice(10)) - Number(b.field.slice(10))).map(asset => asset.file))
      }
      window.scrollTo({ top: 0, behavior: 'smooth' })
      feedback.notify('success', reuseAssets ? 'Generation settings and source assets loaded into the form' : 'Generation settings loaded into the form')
    } catch (e) {
      setMainError('generation', e instanceof Error ? e.message : 'לא ניתן לטעון מחדש את קבצי המקור')
    } finally {
      setRerunLoading(null)
    }
  }

  const useJobSeed = (job: Job) => {
    if (!job.seed) return
    setPage('studio')
    setSeedEnabled(true)
    setSeedInput(job.seed)
    clearMainError('generation')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const controlComfy = async (action: 'start' | 'stop') => {
    if (comfyBusy) return
    setComfyBusy(true)
    setComfyError('')
    try {
      const sessionToken = csrf || await loadSession()
      if (!sessionToken) throw new Error('The server session is not ready')
      const response = await fetch(`/api/comfy/${action}`, { method: 'POST', headers: { 'X-CSRF-Token': sessionToken } })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'ComfyUI action failed')
      setComfyRunning(Boolean(data.running))
      setComfyResponsive(data.responsive !== false)
      await loadComfy()
      feedback.notify('success', `ComfyUI ${action === 'start' ? 'started' : 'stopped'}`)
    } catch (e) {
      setComfyError(e instanceof Error ? e.message : 'ComfyUI action failed')
      feedback.notify('error', e instanceof Error ? e.message : 'ComfyUI action failed')
    } finally {
      setComfyBusy(false)
    }
  }

  const closeFortnite = async () => {
    if (gpuBusy || !await appModal.askConfirm({
      title: 'סגירת Fortnite',
      message: 'לסגור את Fortnite כדי לפנות את ה־GPU ל־ComfyUI?',
      confirmLabel: 'סגור Fortnite',
      danger: true,
    })) return
    setGpuBusy(true)
    try {
      const sessionToken = csrf || await loadSession()
      if (!sessionToken) throw new Error('The server session is not ready')
      const response = await fetch('/api/gpu/fortnite/stop', { method: 'POST', headers: { 'X-CSRF-Token': sessionToken } })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'Fortnite could not be closed')
      setGpuConflict(Boolean(data.gpu_conflict))
      await load(true)
      feedback.notify('success', 'Fortnite closed and GPU status refreshed')
    } catch (e) {
      setMainError('system', e instanceof Error ? e.message : 'Fortnite could not be closed')
      feedback.notify('error', e instanceof Error ? e.message : 'Fortnite could not be closed')
    } finally { setGpuBusy(false) }
  }

  const lockComputer = async () => {
    if (!await appModal.askConfirm({
      title: 'נעילת המחשב',
      message: 'לנעול עכשיו את מחשב ה־Windows?',
      confirmLabel: 'נעל מחשב',
    })) return
    try {
      const sessionToken = csrf || await loadSession()
      if (!sessionToken) throw new Error('The server session is not ready')
      const response = await fetch('/api/system/lock', { method: 'POST', headers: { 'X-CSRF-Token': sessionToken } })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'The PC could not be locked')
      feedback.notify('success', data.detail || 'Windows lock request initiated')
    } catch (e) { setMainError('system', e instanceof Error ? e.message : 'The PC could not be locked'); feedback.notify('error', e instanceof Error ? e.message : 'The PC could not be locked') }
  }

  const selectMode = (next: Mode) => {
    if (next === 'lip_sync' && !audioLockReady) {
      setMainError('generation', 'מצב דיבוב עדיין לא מוכן. הפעילי מחדש את ComfyUI אחרי התקנת Native AudioLock')
      return
    }
    if (next !== 'lip_sync' && isRecording) cancelRecording()
    setMode(next)
    clearMainError('generation')
    if (next !== 'text') setConnected(false)
    if (next !== 'lip_sync') setLipSyncAudio(null)
    if (next === 'frames') {
      setReferenceImages([]); setReferenceVideos([]); setReferenceAudio(null); setLipSyncAudio(null)
      setPreferences(current => current.engine === 'fused_sla' && (current.fusedWorkflow === 'ref2va' || current.fusedWorkflow === 'ref2va_multiref')
        ? { ...current, fusedWorkflow: fusedI2vReady ? 'i2v_fl2v' : 'direct' } : current)
    }
    else if (next === 'opening') {
      setClosingFrame(null)
      setReferenceImages([]); setReferenceVideos([]); setReferenceAudio(null); setLipSyncAudio(null)
      setPreferences(current => current.engine === 'fused_sla' && (current.fusedWorkflow === 'ref2va' || current.fusedWorkflow === 'ref2va_multiref')
        ? { ...current, fusedWorkflow: fusedI2vReady ? 'i2v_fl2v' : 'direct' } : current)
    }
    else if (next === 'lip_sync') {
      setClosingFrame(null)
      setReferenceImages([]); setReferenceVideos([]); setReferenceAudio(null); setNoAudio(false)
      setPreferences(current => ({ ...current, engine: current.engine === 'fused_sla' ? 'fused_sla' : 'standard', fusedWorkflow: current.engine === 'fused_sla' ? 'direct' : current.fusedWorkflow, encoder: 'native', aspect: '16:9', megapixels: Math.max(current.megapixels, 0.41) }))
      setBatch(false)
    }
    else if (next === 'reference') {
      setOpeningFrame(null)
      setClosingFrame(null)
      setLipSyncAudio(null)
      setPreferences(current => current.engine === 'fused_sla' && (fusedRef2vaReady || fusedRef2vaMultirefReady)
        ? { ...current, fusedWorkflow: current.fusedWorkflow === 'ref2va_multiref' && (fusedRef2vaMultirefReady || fusedRef2vaReady) ? 'ref2va_multiref' : 'ref2va' }
        : current.engine === 'fused_sla' ? { ...current, engine: 'standard' } : current)
    } else if (next === 'text') {
      setReferenceImages([])
      setReferenceVideos([])
      setReferenceAudio(null)
      setOpeningFrame(null)
      setClosingFrame(null)
      setLipSyncAudio(null)
      setPreferences(current => current.engine === 'fused_sla' && (current.fusedWorkflow === 'ref2va' || current.fusedWorkflow === 'ref2va_multiref' || current.fusedWorkflow === 'i2v_fl2v')
        ? { ...current, fusedWorkflow: 'direct' } : current)
    } else if (next === 'closing') {
      setPreferences(current => current.engine === 'fused_sla' && (current.fusedWorkflow === 'ref2va' || current.fusedWorkflow === 'ref2va_multiref')
        ? { ...current, fusedWorkflow: fusedI2vReady ? 'i2v_fl2v' : 'direct' } : current)
    }
  }

  const fusedWorkflowReady = (workflow: FusedWorkflow) => workflow === 'direct'
    ? fusedDirectReady
    : workflow === 'i2v_fl2v'
      ? fusedI2vReady
      : workflow === 'ref2va'
        ? fusedRef2vaReady
        : workflow === 'ref2va_multiref'
        ? fusedRef2vaMultirefReady || fusedRef2vaReady
          : workflow === 'derope'
            ? fusedDeropeReady
            : fusedDyropeReady

  const selectEngine = (engine: Engine) => {
    if (engine === 'ltx' && (mode === 'reference' ? !ltxReferenceReady : !ltxReady)) return
    if (mode === 'reference' && engine === 'turbo' && !referenceTurboReady) return
    if (engine === 'spectrum' && !spectrumReady) return
    if (engine === 'singularity' && !singularityReady) return
    if (engine === 'pika' && (!pikaReady || !PIKA_MODES.includes(mode))) return
    if (engine === 'omni' && (!omniReady || mode !== 'reference')) return
    if (engine === 'fused_sla' && (!fusedSlaReady || (mode === 'lip_sync' && !audioLockReady) || (mode === 'reference' && !fusedRef2vaReady && !fusedRef2vaMultirefReady))) return
    if (engine === 'fused_sla') setConnected(false)
    setPreferences(current => engine !== 'fused_sla'
      ? { ...current, engine }
      : { ...current, engine, fusedWorkflow: mode === 'reference' ? current.fusedWorkflow === 'ref2va_multiref' && (fusedRef2vaMultirefReady || fusedRef2vaReady) ? 'ref2va_multiref' : 'ref2va' : mode === 'lip_sync' || mode === 'text' ? 'direct' : fusedI2vReady ? 'i2v_fl2v' : 'direct' })
  }

  const selectFusedWorkflow = (workflow: FusedWorkflow) => {
    if (!fusedSlaReady || !fusedWorkflowReady(workflow)) return
    if (mode === 'lip_sync' && workflow !== 'direct') return
    if (mode === 'reference' && workflow !== 'ref2va' && workflow !== 'ref2va_multiref') return
    if (mode !== 'reference' && (workflow === 'ref2va' || workflow === 'ref2va_multiref')) return
    if (mode === 'text' && workflow === 'i2v_fl2v') return
    if (mode !== 'text' && mode !== 'opening' && mode !== 'closing' && mode !== 'frames' && mode !== 'reference') return
    setConnected(false)
    setPreferences(current => ({
      ...current,
      engine: 'fused_sla',
      fusedWorkflow: workflow,
      fusedSlaSteps: workflow === 'i2v_fl2v' || workflow === 'derope' || workflow === 'dyrope' ? 4 : current.fusedSlaSteps,
    }))
  }

  const setSkinOption = <K extends keyof SkinOptions>(key: K, value: SkinOptions[K]) =>
    setPreferences(current => ({ ...current, skinOptions: { ...current.skinOptions, [key]: value } }))

  const selectEncoder = (encoder: Encoder) => {
    if (mode === 'lip_sync' && encoder !== 'native') return
    if (preferences.engine === 'fused_sla' && encoder !== 'native') return
    if (encoder === 'clipproj' && !clipprojReady) return
    setPreferences(current => ({ ...current, encoder }))
  }

  const selectTurboProfile = (turboProfile: TurboProfile) => {
    if (turboProfile === 'v4' && !turboV4Ready) return
    setPreferences(current => ({
      ...current,
      turboProfile,
      turboSteps: turboProfile === 'v4' ? Math.min(current.turboSteps, 8) : current.turboSteps,
    }))
  }

  const setGenerationSteps = (value: number) => {
    const next = Math.max(stepRange.min, Math.min(stepRange.max, Math.round(value)))
    setPreferences(current => effectiveEngine === 'singularity'
      ? { ...current, skinSteps: next }
      : effectiveEngine === 'fused_sla'
      ? { ...current, fusedSlaSteps: next }
      : effectiveEngine === 'turbo'
      ? { ...current, turboSteps: next }
      : effectiveEngine === 'spectrum'
        ? { ...current, spectrumSteps: next }
        : { ...current, standardSteps: next })
  }

  const submit = async (confirmed = false) => {
    clearMainError('generation')
    if (!prompt.trim() && mode !== 'lip_sync') return setMainError('generation', 'צריך לכתוב פרומפט')
    if (mode === 'frames' && !openingFrame) return setMainError('generation', 'צריך לצרף פריים פותח')
    if (effectiveEngine === 'ltx' && mode === 'lip_sync' && !openingFrame) return setMainError('generation', 'LTX 2.5 צריך פריים פותח — עדיף close-up של הפנים')
    if (effectiveEngine === 'ltx' && (duration < 1 || duration > 10)) return setMainError('generation', 'LTX 2.5 תומך ב־1 עד 10 שניות')
    if (ltxReference && duration > LTX_REFERENCE_MAX_SECONDS) return setMainError('generation', `LTX רפרנס תומך עד ${LTX_REFERENCE_MAX_SECONDS} שניות — רק זה נבדק ועבד`)
    if (mode === 'lip_sync' && effectiveEngine !== 'ltx' && !audioLockReady) return setMainError('generation', 'Native AudioLock עדיין לא נטען ב־ComfyUI')
    if (mode === 'lip_sync' && !lipSyncAudio) return setMainError('generation', 'צריך לצרף אודיו לדיבוב')
    if (mode === 'reference' && !referenceImages.length && !referenceVideos.length) return setMainError('generation', 'צריך לצרף לפחות תמונת או סרטון רפרנס')
    if (mode === 'reference' && effectiveEngine === 'ltx' && (referenceImages.length !== 1 || referenceVideos.length || referenceAudio)) return setMainError('generation', 'LTX רפרנס מקבל תמונת רפרנס אחת בלבד (דף רפרנס), בלי סרטונים או אודיו')
    if (effectiveEngine === 'pika' && (duration < SKIN_DURATION[0] || duration > SKIN_DURATION[1])) return setMainError('generation', `Pika תומך ב־${SKIN_DURATION[0]}–${SKIN_DURATION[1]} שניות — רק זה נבדק`)
    if (effectiveEngine === 'omni' && (duration < OMNI_DURATION[0] || duration > OMNI_DURATION[1])) return setMainError('generation', `Omni תומך ב־${OMNI_DURATION[0]}–${OMNI_DURATION[1]} שניות`)
    if (effectiveEngine === 'omni' && referenceVideos.length > 1) return setMainError('generation', 'Omni נבדק עם סרטון רפרנס אחד')
    if (pikaTurbo && duration > PIKA_TURBO_MAX_SECONDS) return setMainError('generation', `Pika Turbo נבדק עד ${PIKA_TURBO_MAX_SECONDS} שניות`)
    if (effectiveEngine === 'singularity' && longTakeParts > 1) {
      if (duration !== longTakeParts * longTakePartSeconds) return setMainError('generation', `טייק ארוך של ${longTakeParts} חלקים של ${longTakePartSeconds} שנ׳ הוא ${longTakeParts * longTakePartSeconds} שניות`)
      if (longTakePartSeconds === 10 && skinMegapixels > 1) return setMainError('generation', 'חלקים של 10 שנ׳ רק ב־1 MP; ב־1.5 MP בחרו חלקים של 7 שנ׳')
      if (mode === 'frames' && longTakeParts > LONG_TAKE_END_FRAMES_MAX) return setMainError('generation', `טייק ארוך בפריים פותח + סוגר: עד ${LONG_TAKE_END_FRAMES_MAX} חלקים`)
      if (mode === 'frames' && endFrames.length !== longTakeParts) return setMainError('generation', `טייק ארוך בפריים פותח + סוגר: צריך תמונת סיום לכל חלק (${longTakeParts}), לפי הסדר (נבחרו ${endFrames.length})`)
      if (mode === 'lip_sync' && lipSyncAudioDuration && lipSyncAudioDuration - audioTrimStart < lipSyncWindow - 0.1) return setMainError('generation', `טייק ארוך בדיבוב צריך ${lipSyncWindow.toFixed(1)} שנ׳ של אודיו מנקודת ההתחלה`)
      const found = longTakePromptParts(prompt).length
      if (found !== longTakeParts) return setMainError('generation', `טייק ארוך: כתבו ${longTakeParts} חלקים, מופרדים בשורה שיש בה רק --- (נמצאו ${found})`)
      if (batch) return setMainError('generation', 'טייק ארוך הוא עבודה אחת: בטלו את מצב הבאץ׳')
    } else if (effectiveEngine === 'singularity' && (duration < SKIN_DURATION[0] || duration > skinMaxSeconds)) return setMainError('generation', `Singularity ב־${skinMegapixels.toFixed(1)} MP תומך ב־${SKIN_DURATION[0]}–${skinMaxSeconds} שניות (7 ב־1.5MP, 10 ב־1MP, 15 ב־0.8MP) — רק זה נבדק`)
    if (seedEnabled && !seedInput.trim()) return setMainError('generation', 'יש להזין מספר Seed או לבטל את הסימון')
    if (batch && paragraphCount > 20) return setMainError('generation', 'אפשר להוסיף עד 20 פרומפטים יחד')
    if (connected && (!batch || mode !== 'text' || paragraphCount < 2)) return setMainError('generation', 'רצף מחובר דורש לפחות שני פרומפטים במצב טקסט')
    if (effectiveEncoder === 'clipproj' && !clipprojReady) return setMainError('generation', 'ClipProj עדיין לא מוכן להפעלה')
    if (!confirmed && needsConfirmation) { setConfirming(true); return }
    const sessionToken = csrf || await loadSession()
    if (!sessionToken) return setMainError('generation', 'החיבור לשרת עדיין מתחבר. נסי שוב בעוד רגע')
    setConfirming(false)
    setSending(true)
    try {
      const form = new FormData()
      const requestPrompt = prompt.trim() || 'The subject is actively singing or speaking along to the uploaded audio. Synchronize mouth opening, vowels, consonants, jaw and facial movement to each audible vocal phrase. During instrumental-only moments keep the mouth naturally closed. Do not smile continuously, invent words, or add unrelated speech. Keep the face and camera stable.'
      form.set('prompt', requestPrompt); form.set('mode', mode); form.set('duration', String(duration)); form.set('batch', String(batch && mode !== 'lip_sync'))
      form.set('engine', effectiveEngine); form.set('workflow_variant', effectiveEngine === 'fused_sla' ? effectiveFusedWorkflow : effectiveEngine === 'singularity' ? (mode === 'reference' && preferences.skinTier === 'skin_app' ? 'skin_god' : preferences.skinTier) : pikaTurbo ? 'turbo4' : 'direct'); form.set('encoder', effectiveEncoder); form.set('steps', String(generationSteps)); form.set('megapixels', String(preferences.megapixels)); form.set('aspect_ratio', preferences.aspect); form.set('connected', String(connected)); form.set('no_audio', String(noAudio)); form.set('no_limits', String(noLimits)); form.set('seed', seedEnabled ? seedInput.trim() : '')
      if (destinationProject) { form.set('project_id', destinationProject); if (destinationFolder) form.set('folder_id', destinationFolder) }
      if (effectiveEngine === 'turbo' && mode !== 'reference') form.set('turbo_profile', preferences.turboProfile)
      form.set('attention_mode', effectiveAttention)
      if (effectiveEngine === 'ltx') form.set('ltx_quality', preferences.ltxQuality)
      if (effectiveEngine === 'ltx' && preferences.ltxRecipe === 'official' && LTX_RECIPE_MODES.includes(mode)) form.set('ltx_recipe', 'official')
      if (effectiveEngine === 'pika') { form.set('aspect_ratio', skinAspect); form.set('megapixels', '1.5') }
      if (effectiveEngine === 'omni') { form.set('aspect_ratio', skinAspect); form.set('megapixels', String(omniMegapixels)) }
      if (ltxReference) { form.set('ltx_reference_model', effectiveLtxReferenceModel); form.set('aspect_ratio', '16:9') }
      if (effectiveEngine === 'singularity') { form.set('aspect_ratio', skinAspect); form.set('megapixels', String(skinMegapixels)); form.set('skin_options', JSON.stringify(effectiveSkinOptions)) }
      if (ltxVideoOptions) { form.set('ltx_sharp_decode', String(preferences.ltxSharpDecode)); form.set('ltx_calm_sampler', String(preferences.ltxCalmSampler)) }
      if (mode === 'frames') {
        form.set('first_frame', openingFrame!)
        if (effectiveEngine === 'singularity' && longTakeParts > 1) endFrames.forEach(file => form.append('end_frames', file))
        else if (closingFrame) form.set('last_frame', closingFrame)
      } else if (mode === 'lip_sync') {
        if (openingFrame && !(effectiveEngine === 'singularity' && longTakeParts > 1)) form.set('first_frame', openingFrame)
        if (closingFrame && effectiveEngine !== 'ltx' && !(effectiveEngine === 'singularity' && longTakeParts > 1)) form.set('last_frame', closingFrame)
        const preparedAudio = await prepareLipSyncAudio(lipSyncAudio!, audioTrimStart, lipSyncWindow)
        form.set('audio', preparedAudio.file)
        form.set('audio_start', String(preparedAudio.pretrimmed ? 0 : audioTrimStart))
        if (preparedAudio.pretrimmed) {
          form.set('audio_pretrimmed', 'true')
          form.set('audio_original_start', String(audioTrimStart))
        }
      } else if (mode === 'reference') {
        referenceImages.forEach(file => form.append('reference_images', file))
        referenceVideos.forEach(file => form.append('reference_videos', file))
        if (referenceAudio) form.set('reference_audio', referenceAudio)
        if (lockedSoundtrackOn && lipSyncAudio) form.set('audio', lipSyncAudio)   // issue #107 locked soundtrack
      }
      await mutate('/api/jobs', 'POST', form, sessionToken)
      setPrompt(''); setReferenceImages([]); setReferenceVideos([]); setReferenceAudio(null); setLipSyncAudio(null); setOpeningFrame(null); setClosingFrame(null); setEndFrames([]); setBatch(false); setConnected(false); setAudioTrimStart(0)
      feedback.notify('success', 'Generation added to the queue')
    } catch (e) { setMainError('generation', e instanceof Error ? e.message : 'השליחה נכשלה'); feedback.notify('error', e instanceof Error ? e.message : 'השליחה נכשלה') }
    finally { setSending(false) }
  }

  const move = async (id: string, delta: number) => {
    const ids = queued.map(j => j.id); const index = ids.indexOf(id); const next = index + delta
    if (next < 0 || next >= ids.length) return
    ;[ids[index], ids[next]] = [ids[next], ids[index]]
    try { await mutate('/api/queue/order', 'PATCH', new Blob([JSON.stringify({ ids })], { type: 'application/json' })); feedback.notify('success', 'Queue order saved') } catch (e) { setMainError('queue', String(e)) }
  }

  const toggleResult = (reference: string) => {
    setSelectedResults(current => current.includes(reference)
      ? current.filter(item => item !== reference)
      : [...current, reference])
  }

  const moveSelectedResult = (index: number, delta: number) => {
    setSelectedResults(current => {
      const nextIndex = index + delta
      if (nextIndex < 0 || nextIndex >= current.length) return current
      const next = [...current]
      ;[next[index], next[nextIndex]] = [next[nextIndex], next[index]]
      return next
    })
  }

  const joinSelected = async () => {
    clearMainError('queue')
    if (selectedResults.length < 2) return setMainError('queue', 'צריך לבחור לפחות שני סרטונים לחיבור')
    if (joining) return
    setJoining(true)
    try {
      const sessionToken = csrf || await loadSession()
      if (!sessionToken) throw new Error('החיבור לשרת עדיין מתחבר. נסי שוב בעוד רגע')
      await mutate('/api/sequences/join', 'POST', new Blob([JSON.stringify({ ids: selectedResults })], { type: 'application/json' }), sessionToken)
      setSelectedResults([])
    } catch (e) { setMainError('queue', e instanceof Error ? e.message : 'החיבור נכשל'); feedback.notify('error', e instanceof Error ? e.message : 'החיבור נכשל') }
    finally { setJoining(false) }
  }

  const toggleBulkMode = () => {
    if (bulkMode) {
      setBulkMode(false)
      setBulkSelected([])
    } else {
      setBulkSourceProject(libraryProject === 'all' ? '' : libraryProject)
      setBulkSourceFolder(!['all', 'unassigned'].includes(libraryProject) && libraryFolder !== 'all' ? libraryFolder : '')
      setBulkMode(true)
      if (jobs.length < jobsTotal) {
        setLoadedJobsLimit(jobsTotal)
        void load(true, jobsTotal)
      }
    }
  }

  const toggleBulkAsset = (reference: string) => {
    setBulkSelected(current => current.includes(reference)
      ? current.filter(item => item !== reference)
      : [...current, reference])
  }

  const selectAllBulkVisible = () => {
    setBulkSelected(current => allBulkVisibleSelected
      ? current.filter(item => !bulkVisibleKeys.includes(item))
      : [...new Set([...current, ...bulkVisibleKeys])])
  }

  const selectedBulkAssets = () => bulkSelected.map(reference => {
    const [source_type, source_id] = reference.split(':', 2)
    return { source_type: source_type as 'job'|'sequence', source_id }
  })

  const moveBulkAssets = async () => {
    const assets = selectedBulkAssets()
    if (!assets.length || bulkBusy) return
    if (bulkHasUnmovableSelection) {
      setMainError('library', 'העברה לתיקייה אפשרית רק לנכסים שהסתיימו בהצלחה. אפשר למחוק את הכשלים והביטולים בבחירה המרובה.')
      return
    }
    setBulkBusy(true)
    clearMainError('library')
    try {
      document.querySelectorAll('video').forEach(video => video.pause())
      for (const asset of assets) {
        await bulkMutation(`/api/library/assets/${asset.source_type}/${asset.source_id}/location`, 'PATCH', {
          project_id: bulkProject || null,
          folder_id: bulkProject ? bulkFolder || null : null,
        })
      }
      await load(true)
      setBulkSelected([])
      feedback.notify('success', `${assets.length} assets moved successfully`)
    } catch (e) {
      setMainError('library', e instanceof Error ? e.message : 'העברת הנכסים נכשלה'); feedback.notify('error', e instanceof Error ? e.message : 'העברת הנכסים נכשלה')
    } finally { setBulkBusy(false) }
  }

  const deleteBulkAssets = async () => {
    const assets = selectedBulkAssets()
    if (!assets.length || bulkBusy) return
    if (!await appModal.askConfirm({
      title: 'מחיקת נכסים מרובים',
      message: `למחוק לצמיתות ${assets.length} נכסים ואת קבצי הווידאו שלהם?`,
      confirmLabel: 'מחיקה לצמיתות',
      danger: true,
    })) return
    setBulkBusy(true)
    clearMainError('library')
    try {
      document.querySelectorAll('video').forEach(video => video.pause())
      for (const asset of assets) {
        await bulkMutation(asset.source_type === 'job' ? `/api/jobs/${asset.source_id}` : `/api/sequences/${asset.source_id}`, 'DELETE')
      }
      await load(true)
      setBulkSelected([])
      feedback.notify('success', `${assets.length} assets deleted`)
    } catch (e) {
      setMainError('library', e instanceof Error ? e.message : 'מחיקת הנכסים נכשלה'); feedback.notify('error', e instanceof Error ? e.message : 'מחיקת הנכסים נכשלה')
    } finally { setBulkBusy(false) }
  }

  const selectedResultLabel = (reference: string) => {
    const [kind, id] = reference.split(':', 2)
    if (kind === 'sequence') return sequences.find(item => item.id === id)?.title || 'וידאו מחובר'
    const job = jobs.find(item => item.id === id)
    return job?.prompt || 'וידאו מההיסטוריה'
  }

  // Projects and their folders start folded closed (issue #78, user 2026-11-23: "annoying that they're all expanded");
  // a tap opens one for the session. Only the "no project" group starts open.
  const groupCollapsed = (groups: Record<string, boolean>, key: string) => groups[key] ?? key !== 'unassigned'
  const toggleAssetGroup = (key: string) => setCollapsedAssetGroups(current => ({ ...current, [key]: !groupCollapsed(current, key) }))

  const renderResultAsset = (asset: ResultAsset) => {
    if (asset.kind === 'sequence') {
      const { sequence } = asset
      const reference = `sequence:${sequence.id}`
      const order = selectedResults.indexOf(reference) + 1
      return <SequenceCard key={reference} sequence={sequence} assignment={assignmentFor('sequence', sequence.id)} csrf={csrf} selectedOrder={order || undefined} onSelect={sequence.status === 'completed' ? () => toggleResult(reference) : undefined} onManage={sequence.status === 'completed' ? () => openAssetEditor('sequence', sequence.id, sequence.title) : undefined} onDelete={() => { void deleteGeneratedAsset('sequence', sequence.id, sequence.title) }} bulkMode={bulkMode} bulkSelected={bulkSelected.includes(reference)} onToggleBulk={() => toggleBulkAsset(reference)} />
    }
    const { job } = asset
    const reference = `job:${job.id}`
    const order = selectedResults.indexOf(reference) + 1
    return <JobCard key={reference} job={job} assignment={assignmentFor('job', job.id)} csrf={csrf} selectedOrder={order || undefined} onSelect={job.status === 'completed' ? () => toggleResult(reference) : undefined} onManage={job.status === 'completed' ? () => openAssetEditor('job', job.id, job.prompt.slice(0, 100)) : undefined} onRerun={job.engine !== 'post' && job.engine !== 'swap' && ['completed', 'failed'].includes(job.status) ? () => { void rerunJob(job) } : undefined} onUseSeed={job.engine !== 'post' && job.engine !== 'swap' ? () => useJobSeed(job) : undefined} onSwap={job.status === 'completed' && job.video_url && job.engine !== 'post' ? () => setSwapSheet({ jobId: job.id }) : undefined} onEdit={job.status === 'completed' && job.video_url ? () => setEditSheet({ job }) : undefined} onPostProcess={job.status === 'completed' && job.video_url ? operation => setPostSheet({ job, operation }) : undefined} rerunLoading={rerunLoading === job.id} onDelete={() => { void deleteGeneratedAsset('job', job.id, job.prompt.slice(0, 80)) }} bulkMode={bulkMode} bulkSelected={bulkSelected.includes(reference)} onToggleBulk={() => toggleBulkAsset(reference)} />
  }

  // Collapse or expand every folder nested in a project at once; expanding also opens the project itself.
  const setNestedGroups = (key: string, nestedKeys: string[], collapse: boolean) => setCollapsedAssetGroups(current => ({
    ...current, ...Object.fromEntries(nestedKeys.map(nested => [nested, collapse])), ...(collapse ? {} : { [key]: false }),
  }))

  const renderAssetContainer = (key: string, title: string, assets: ResultAsset[], level: 'project'|'folder'|'unassigned', children?: React.ReactNode, onCreateFolder?: () => void, nestedKeys: string[] = []) => {
    const collapsed = !findQuery && groupCollapsed(collapsedAssetGroups, key)
    const allNestedCollapsed = !collapsed && nestedKeys.length > 0 && nestedKeys.every(nested => groupCollapsed(collapsedAssetGroups, nested))
    return <section className={`asset-result-container ${level}${collapsed ? ' collapsed' : ''}`} key={key}>
      <div className="asset-container-head">
        <button type="button" className="asset-container-toggle" onClick={() => toggleAssetGroup(key)} aria-expanded={!collapsed}>
          {collapsed ? <ChevronLeft size={17}/> : <ChevronDown size={17}/>}
          <Folder size={17}/><strong>{title}</strong><span>{assets.length} נכסים</span>
        </button>
        {(onCreateFolder || nestedKeys.length > 1) && <div className="asset-container-actions">
          {nestedKeys.length > 1 && <button type="button" className="asset-container-add asset-container-bulk" onClick={() => setNestedGroups(key, nestedKeys, !(collapsed || allNestedCollapsed))}>
            {collapsed || allNestedCollapsed ? <><ChevronsUpDown size={14}/> הרחב הכול</> : <><ChevronsDownUp size={14}/> כווץ הכול</>}
          </button>}
          {onCreateFolder && <button type="button" className="asset-container-add" onClick={onCreateFolder}><FolderPlus size={14}/> תיקייה חדשה</button>}
        </div>}
      </div>
      {!collapsed && <div className={`asset-container-content ${children ? 'nested' : 'cards'}`}>{children || assets.map(renderResultAsset)}</div>}
    </section>
  }

  const renderProjectResults = (project: LibraryProject, assets: ResultAsset[]) => {
    const rootAssets = assets.filter(asset => { const assignment = assignmentFor(asset.kind, asset.id); return assignment?.project_id === project.id && !assignment.folder_id })
    const folderGroups = project.folders.map(folder => ({ folder, assets: assets.filter(asset => assignmentFor(asset.kind, asset.id)?.folder_id === folder.id) }))
      .filter(group => group.assets.length || (!findQuery && (libraryProject === project.id || libraryProject === 'all')))
    const content = <>
      {!!rootAssets.length && renderAssetContainer(`root:${project.id}`, 'שורש הפרויקט', rootAssets, 'folder', undefined, () => { void createStudioFolder(project.id) })}
      {folderGroups.map(group => renderAssetContainer(`folder:${group.folder.id}`, group.folder.name, group.assets, 'folder', undefined, () => { void createStudioFolder(project.id) }))}
      {!rootAssets.length && !folderGroups.length && <div className="asset-container-empty">אין נכסים בפרויקט הזה.</div>}
    </>
    const nestedKeys = [...(rootAssets.length ? [`root:${project.id}`] : []), ...folderGroups.map(group => `folder:${group.folder.id}`)]
    return renderAssetContainer(`project:${project.id}`, project.name, assets, 'project', content, () => { void createStudioFolder(project.id) }, nestedKeys)
  }

  return <main className={`shell ${page === 'production' ? 'production-shell-host' : ''}`}>
    <header className="topbar">
      <div className="brand-mark"><Clapperboard size={22} /></div>
      <div><h1>H3 Studio</h1><p>יוצרים וידאו מהמחשב שלך</p></div>
      <div className="topbar-actions">
        <button className={`comfy-status-button ${comfyLoading ? 'checking' : comfyRunning ? (comfyResponsive ? 'running' : 'busy') : ''}`} onClick={() => setPage('comfy')}><i /> <span>{comfyLoading ? 'Checking ComfyUI…' : !comfyRunning ? 'ComfyUI stopped' : comfyResponsive ? 'ComfyUI running' : 'ComfyUI busy'}</span></button>
        <button className="comfy-control-button" onClick={() => { void controlComfy(comfyRunning ? 'stop' : 'start') }} disabled={comfyBusy} aria-label={comfyRunning ? 'Stop ComfyUI' : 'Start ComfyUI'}>{comfyBusy ? <LoaderCircle className="spin" size={16} /> : comfyRunning ? <Square size={15} /> : <Power size={16} />}</button>
        <button className="comfy-control-button lock-button" onClick={() => { void lockComputer() }} aria-label="Lock Windows PC" title="Lock Windows PC"><Lock size={15} /></button>
        <button className="icon-button" onClick={() => { if (page === 'comfy') { setComfyLogCleared(false); setComfyLogOffset(null); void loadComfy(true) } else { void loadSession(); void load(true) } }} aria-label="רענון"><RefreshCw size={18} /></button>
      </div>
    </header>
    <nav className="page-tabs" aria-label="Navigation"><button className={page === 'studio' ? 'active' : ''} onClick={() => setPage('studio')}><Clapperboard size={15} /> Studio</button><button className={page === 'production' ? 'active' : ''} onClick={() => setPage('production')}><Sparkles size={15} /> Production</button><button className={page === 'h3_still' ? 'active' : ''} onClick={() => setPage('h3_still')}><Sparkles size={15} /> H3 still</button><button className={page === 'bot_images' ? 'active' : ''} onClick={() => setPage('bot_images')}><ImageIcon size={15} /> Image lab</button><button className={page === 'video_vault' ? 'active' : ''} onClick={() => setPage('video_vault')}><Download size={15} /> Video Vault</button><button className={page === 'comfy' ? 'active' : ''} onClick={() => setPage('comfy')}><Terminal size={15} /> ComfyUI logs</button></nav>
    {gpuConflict && <div className="gpu-conflict-note"><ShieldAlert size={16} /><div><span>Fortnite is running and may use the GPU. Generation can become slow or stall; close Fortnite before starting ComfyUI jobs.</span><button type="button" className="gpu-close-button" onClick={() => { void closeFortnite() }} disabled={gpuBusy}>{gpuBusy ? 'Closing…' : 'Close Fortnite'}</button></div></div>}
    <MainSectionError message={mainErrors.system} onDismiss={() => clearMainError('system')} />
    {page === 'comfy' ? <ComfyPage running={comfyRunning} responsive={comfyResponsive} loading={comfyLoading} busy={comfyBusy} lines={comfyLogs} error={comfyError} onClear={() => { setComfyLogCleared(true); setComfyLogs([]) }} onRefresh={() => { setComfyLogCleared(false); setComfyLogOffset(null); void loadComfy(true) }} /> : page === 'bot_images' ? <BotImagesPage csrf={csrf} /> : page === 'h3_still' ? <H3StillPage csrf={csrf} comfyRunning={comfyRunning} comfyResponsive={comfyResponsive} /> : page === 'production' ? <ProductionStudio csrf={csrf} /> : page === 'video_vault' ? <VideoVaultPage csrf={csrf} askConfirm={appModal.askConfirm} /> : <>
    {jobsLoading && <div className="app-loading-strip" role="status" aria-live="polite"><LoaderCircle className="spin" size={14} /> Loading generation history and asset library…</div>}

    <section className="asset-library-panel">
      <div className="asset-library-head"><div><span className="eyebrow"><Folder size={15}/> Asset library</span><h2>Projects and folders</h2><small dir="ltr">{library.root || 'state/projects'}</small></div><button type="button" onClick={() => { void createStudioProject() }}><FolderPlus size={16}/> New project</button></div>
      <MainSectionError message={mainErrors.library} onDismiss={() => clearMainError('library')} />
      <div className="asset-library-toolbar"><label><span>Show assets</span><select value={libraryProject} onChange={event => { setLibraryProject(event.target.value); setLibraryFolder('all'); setBulkSelected([]) }}><option value="all">All assets</option><option value="unassigned">Unassigned</option>{library.projects.map(project => <option key={project.id} value={project.id}>{project.name} ({project.asset_count})</option>)}</select></label>{!['all','unassigned'].includes(libraryProject) && <label><span>Folder</span><select value={libraryFolder} onChange={event => { setLibraryFolder(event.target.value); setBulkSelected([]) }}><option value="all">All folders</option><option value="root">Project root</option>{library.projects.find(project => project.id === libraryProject)?.folders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}</select></label>}</div>
      {!['all','unassigned'].includes(libraryProject) && (() => { const project=library.projects.find(item=>item.id===libraryProject); return project ? <div className="asset-project-detail"><div className="asset-project-title"><div className="asset-project-label"><b>{project.name}</b><span>{project.asset_count} assets</span></div><div className="asset-project-actions"><button onClick={() => { void createStudioFolder(project.id) }}><FolderPlus size={14}/> Folder</button><button onClick={() => { void renameStudioProject(project) }}><Pencil size={13}/> Rename</button><button className="danger" onClick={() => { void deleteStudioProject(project) }}><Trash2 size={13}/></button></div></div><div className="asset-folder-list">{project.folders.map(folder => <div key={folder.id}><div className="asset-folder-name"><Folder size={14}/><span>{folder.name}</span></div><div className="asset-folder-actions"><button onClick={() => { void renameStudioFolder(project,folder) }}><Pencil size={12}/></button><button onClick={() => { void deleteStudioFolder(project,folder) }}><Trash2 size={12}/></button></div></div>)}{!project.folders.length && <small>No folders yet. Assets can still be stored in the project root.</small>}</div></div> : null })()}
    </section>

    <section className="composer">
      <div className="eyebrow"><Sparkles size={15} /> יצירה חדשה</div>
      <MainSectionError message={mainErrors.generation} onDismiss={() => clearMainError('generation')} />
      <MainSectionError message={mainErrors.recording} onDismiss={() => clearMainError('recording')} />
      <div className="generation-destination"><Folder size={16}/><label><span>Save new results in project</span><select value={destinationProject} onChange={event => { setDestinationProject(event.target.value); setDestinationFolder('') }}><option value="">Unassigned · ComfyUI output</option>{library.projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><label><span>Folder</span><select value={destinationFolder} disabled={!destinationProject} onChange={event => setDestinationFolder(event.target.value)}><option value="">Project root</option>{library.projects.find(project => project.id === destinationProject)?.folders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}</select></label>{destinationProject && <button type="button" onClick={() => { void createStudioFolder(destinationProject) }}><FolderPlus size={15}/> New folder</button>}</div>
      <textarea value={prompt} onChange={e => setPrompt(e.target.value)} maxLength={batch ? 80000 : 4000}
        placeholder={batch ? 'הדבק כמה פרומפטים. השאר שורה ריקה בין כל אחד…' : mode === 'lip_sync' ? 'אופציונלי: תאר את ההופעה, המצלמה וההבעה…' : 'תאר את הסרטון שאתה רוצה ליצור…'} />
      <div className="composer-meta"><span>{prompt.length.toLocaleString()} תווים</span><label className="batch-toggle"><input type="checkbox" checked={batch} disabled={mode === 'lip_sync'} onChange={e => { setBatch(e.target.checked); if (!e.target.checked) setConnected(false) }} /><span>כמה פרומפטים</span></label></div>
      {batch && <div className="batch-note">כל פסקה היא שוט אחד · {paragraphCount} שוטים</div>}
      {batch && mode === 'text' && <div className="sequence-choice" aria-label="אופן עיבוד הפרומפטים">
        <button type="button" className={!connected ? 'active' : ''} onClick={() => setConnected(false)}><Clapperboard size={17} /><span><strong>נפרדים</strong><small>כל פרומפט הוא תוצאה</small></span></button>
        <button type="button" className={connected ? 'active connected' : ''} onClick={() => setConnected(true)}><Route size={17} /><span><strong>רצף מחובר</strong><small>סוף שוט הופך לפתיחת הבא</small></span></button>
      </div>}
      {connected && <div className="connected-note"><Route size={14} /><span>האפליקציה תייצר לפי הסדר, תבדוק כל שוט, תחלץ את הפריים האחרון ותחבר MP4 סופי אחד.</span></div>}

      <div className="mode-grid">
        {modes.map(item => <button key={item.id} type="button" disabled={item.id === 'lip_sync' && !audioLockReady} className={`mode-card ${mode === item.id ? 'selected' : ''}`} onClick={() => selectMode(item.id)}>
          <span className="mode-check">{mode === item.id && <Check size={13} />}</span>
          <strong>{item.label}</strong><small>{item.id === 'lip_sync' && !audioLockReady ? 'ממתין ל־Native AudioLock' : item.hint}</small>
        </button>)}
      </div>

      {mode === 'frames' && <div className="frame-grid">
        <ImageDropzone label="הוסף פריים פותח · חובה" hint="התמונה הראשונה · JPG, PNG או WebP עד 20MB" preview={openingPreview} onChange={setOpeningFrame} />
        {longTakeParts > 1
          ? <EndFramesDropzone files={endFrames} onChange={setEndFrames} parts={longTakeParts} />
          : <ImageDropzone label="הוסף פריים סוגר · אופציונלי" hint="אם מצורף, H3 יכוון את הסרטון גם לתמונה הזו" preview={closingPreview} onChange={setClosingFrame} />}
      </div>}
      {mode === 'lip_sync' && <div className="lip-sync-inputs">
        {!(effectiveEngine === 'singularity' && longTakeParts > 1) && <ImageDropzone label={effectiveEngine === 'ltx' ? 'פריים פותח · חובה ב־LTX' : 'פריים פותח · אופציונלי'} hint={effectiveEngine === 'ltx' ? 'עדיף close-up שבו הפנים ממלאות את רוב התמונה · עד 20MB' : 'JPG, PNG או WebP עד 20MB'} preview={openingPreview} onChange={setOpeningFrame} />}
        {!(effectiveEngine === 'singularity' && longTakeParts > 1) && effectiveEngine !== 'ltx' && <ImageDropzone label="פריים סוגר · אופציונלי" hint="H3 יכוון את הסרטון גם לפריים הזה" preview={closingPreview} onChange={setClosingFrame} />}
        <div className="lip-sync-audio-box">
          <AudioDropzone file={lipSyncAudio} onChange={setLipSyncAudio} disabled={isRecording} label="הוסף אודיו לדיבוב · חובה" hint="WAV, MP3, M4A, AAC, FLAC, OGG או WebM · עד 50MB" />
          <div className="recording-controls">
            {!isRecording ? <button type="button" className="record-button" onClick={() => { void startRecording('lip_sync') }} disabled={sending}>
              <Mic size={17} /><span>התחל הקלטה</span><small>מיקרופון · עד 60 שניות</small>
            </button> : <button type="button" className="record-button recording" onClick={stopRecording}>
              <Square size={15} /><span>עצור הקלטה</span><b dir="ltr">{formatClipTime(recordingSeconds)}</b>
            </button>}
            {!isRecording && <span className="recording-alternative"><Mic size={13} /> או הקלט מהמיקרופון במקום להעלות קובץ</span>}
          </div>
          {lipSyncAudioPreview && <audio ref={lipSyncAudioElementRef} className="lip-sync-audio-player" controls preload="metadata" src={lipSyncAudioPreview} onLoadedMetadata={syncLipSyncAudioPreview} onPlay={syncLipSyncAudioPreview} onSeeking={syncLipSyncAudioPreview} onTimeUpdate={stopAtLipSyncAudioPreviewEnd} />}
          {lipSyncAudio && lipSyncAudioDuration && <div className="audio-trim-box">
            <div className="audio-trim-heading"><span>חיתוך אודיו</span><small>מתחיל ב־{audioTrimStart.toFixed(1)} שנ׳ · אורך הווידאו {lipSyncWindow.toFixed(1)} שנ׳ מתוך {lipSyncAudioDuration.toFixed(1)} שנ׳</small></div>
            <input className="audio-trim-range" dir="ltr" type="range" min="0" max={maxAudioStart} step="0.1" value={audioTrimStart} onChange={event => setAudioTrimStart(Number(event.target.value))} aria-label="נקודת התחלה באודיו" disabled={maxAudioStart <= 0} />
            <div className="audio-trim-times" dir="ltr"><span>{formatClipTime(audioTrimStart)}</span><span>{formatClipTime(audioTrimStart + duration)}</span></div>
            <small className="audio-trim-note">נקודת ההתחלה נשמרת. האודיו ייחתך לאורך המבוקש או יושלם בשקט אם הוא קצר יותר.</small>
          </div>}
        </div>
      </div>}
      {mode === 'reference' && <>
        <div className="reference-grid">
          <MultiImageDropzone files={referenceImages} onChange={setReferenceImages} single={effectiveEngine === 'ltx'} />
          {effectiveEngine !== 'ltx' && <VideoDropzone files={referenceVideos} onChange={setReferenceVideos} />}
          {effectiveEngine !== 'ltx' && <AudioDropzone file={referenceAudio} onChange={setReferenceAudio} disabled={isRecording} />}
          {lockedSoundtrackOn && <AudioDropzone file={lipSyncAudio} onChange={file => { setLipSyncAudio(file); if (file) setNoAudio(false) }}
            label="פסקול נעול (שיר)" hint="השפתיים והתנועה הולכות עם השיר · הקובץ מתחיל בתחילת הטייק ומכסה את כולו" disabled={sending} />}
        </div>
        {effectiveEngine === 'singularity' && referenceImages.length > 0 && <ReferenceRolesPanel files={referenceImages} roles={referenceRoles} crops={referenceCrops} onRoles={setReferenceRoles} onCrops={setReferenceCrops}
          outputArea={SKIN_SIZES[skinMegapixels][skinAspect][0] * SKIN_SIZES[skinMegapixels][skinAspect][1]} refSize={preferences.skinOptions.ref_size ?? 'max'} longTake={longTakeParts > 1} />}
        {effectiveEngine !== 'ltx' && <div className="recording-controls reference-recording-controls">
          {!isRecording ? <button type="button" className="record-button" onClick={() => { void startRecording('reference') }} disabled={sending}>
            <Mic size={17} /><span>הקלט אודיו לרפרנס</span><small>מיקרופון · עד 60 שניות</small>
          </button> : <button type="button" className="record-button recording" onClick={stopRecording}>
            <Square size={15} /><span>עצור הקלטה</span><b dir="ltr">{formatClipTime(recordingSeconds)}</b>
          </button>}
        </div>}
        {effectiveEngine === 'ltx'
          ? <div className="reference-limits-note"><ImageIcon size={14} /><span>LTX רפרנס: תמונת דף רפרנס אחת בלבד, עד 20MB · בלי סרטונים ובלי אודיו</span></div>
          : <div className="reference-limits-note"><ImageIcon size={14} /><span>תמונות: עד 9 קבצים, עד 20MB לכל תמונה · סרטונים: עד 3 קבצים, עד 500MB לכל סרטון, באורך 2–15 שניות</span></div>}
        {effectiveEngine !== 'ltx' && referenceVideos.length > 0 && <div className="reference-limits-note reference-video-slow-note"><Gauge size={14} /><span>סרטון רפרנס מוסיף ל־H3 בערך כמות עבודה של סרטון שלם, ולכן היצירה איטית בהרבה: ב־1MP נמדדו כ־6 דקות לכל צעד (בערך 50 דקות ל־8 צעדים) על כרטיס 10GB. מומלץ 0.6MP עם סרטון רפרנס, ולסגור אפליקציות אחרות שמשתמשות ב־GPU לפני היצירה.</span></div>}
        {effectiveEngine === 'fused_sla' && effectiveFusedWorkflow === 'ref2va' && <div className="reference-limits-note">Official Ref2VA uses exactly one reference image; reference video and audio inputs are unavailable for this workflow.</div>}
        {effectiveEngine === 'fused_sla' && effectiveFusedWorkflow === 'ref2va_multiref' && <div className="reference-limits-note">Ref2VA Multi-reference accepts up to 9 images, 3 videos, and 1 standalone reference audio.</div>}
        {referenceAudio && <div className="reference-audio-note"><AudioLines size={14} /><span>בפרומפט אפשר לכתוב <b dir="ltr">&lt;Picture 1&gt;</b> ו־<b dir="ltr">&lt;Audio 1&gt;</b>. H3 ישתמש בקול ובתזמון כרפרנס וייצר אודיו חדש יחד עם תנועת השפתיים.</span></div>}
      </>}

      <div className="generation-panel">
        <div className="generation-heading">
          <div><SlidersHorizontal size={16} /><span>הגדרות יצירה</span></div>
          <span className={`load-badge ${loadLevel}`}><i /> עומס {loadLabel} · ×{relativeLoad.toFixed(relativeLoad < 10 ? 1 : 0)}</span>
        </div>

        <div className="settings-grid">
          <div className="setting-block">
            <div className="setting-title"><span>מנוע</span><small>מהירות מול איכות</small></div>
            <div className="engine-toggle">
              <button type="button" className={effectiveEngine === 'turbo' ? 'active' : ''} aria-pressed={effectiveEngine === 'turbo'} disabled={mode === 'reference' && !referenceTurboReady} onClick={() => selectEngine('turbo')}>
                <Zap size={16} /><span><strong>Turbo</strong><small>מהיר</small></span>
              </button>
              <button type="button" className={effectiveEngine === 'standard' ? 'active' : ''} aria-pressed={effectiveEngine === 'standard'} onClick={() => selectEngine('standard')}>
                <Gauge size={16} /><span><strong>רגיל</strong><small>מדויק</small></span>
              </button>
              <button type="button" className={effectiveEngine === 'spectrum' ? 'active' : ''} aria-pressed={effectiveEngine === 'spectrum'} disabled={mode === 'lip_sync' || !spectrumReady} onClick={() => selectEngine('spectrum')}>
                <Sparkles size={16} /><span><strong>Spectrum</strong><small>native + מהיר</small></span>
              </button>
              <button type="button" className={effectiveEngine === 'fused_sla' ? 'active' : ''} aria-pressed={effectiveEngine === 'fused_sla'} disabled={!fusedSlaReady || (mode === 'lip_sync' && !audioLockReady) || (mode === 'reference' && !fusedRef2vaReady)} onClick={() => selectEngine('fused_sla')}>
                <BrainCircuit size={16} /><span><strong>H3 Fused SLA</strong><small>INT8 · 4–8 steps</small></span>
              </button>
              <button type="button" className={effectiveEngine === 'ltx' ? 'active' : ''} aria-pressed={effectiveEngine === 'ltx'} disabled={mode === 'reference' ? !ltxReferenceReady : !ltxReady} onClick={() => selectEngine('ltx')}>
                <Clapperboard size={16} /><span><strong>{mode === 'reference' ? 'LTX' : 'LTX 2.5'}</strong><small>{mode === 'reference' ? '2.5 או 2.3 · רפרנס' : 'מהיר · 8 סטפים'}</small></span>
              </button>
              {<button type="button" className={effectiveEngine === 'singularity' ? 'active' : ''} aria-pressed={effectiveEngine === 'singularity'} disabled={!singularityReady} onClick={() => selectEngine('singularity')}>
                <Sparkles size={16} /><span><strong>Singularity</strong><small>עור ריאליסטי · 8 סטפים</small></span>
              </button>}
              {PIKA_MODES.includes(mode) && <button type="button" className={effectiveEngine === 'pika' ? 'active' : ''} aria-pressed={effectiveEngine === 'pika'} disabled={!pikaReady} onClick={() => selectEngine('pika')}>
                <Sparkles size={16} /><span><strong>Pika</strong><small>אקשן · 6 סטפים</small></span>
              </button>}
              {mode === 'reference' && <button type="button" className={effectiveEngine === 'omni' ? 'active' : ''} aria-pressed={effectiveEngine === 'omni'} disabled={!omniReady} onClick={() => selectEngine('omni')}>
                <Sparkles size={16} /><span><strong>Omni</strong><small>FastH3 · רפרנס · 8 סטפים</small></span>
              </button>}
            </div>
            {effectiveEngine === 'omni' && <>
              <div className="setting-title turbo-profile-title"><span>גודל</span><small>{referenceVideos.length ? 'עם סרטון רפרנס מומלץ 0.6MP · מעל זה איטי מאוד' : '9:16 או 16:9'}</small></div>
              <div className="turbo-profile-toggle">
                {([0.6, 1, 1.5] as OmniMegapixels[]).map(value => <button key={value} type="button" className={omniMegapixels === value ? 'active' : ''} aria-pressed={omniMegapixels === value} onClick={() => setPreferences(current => ({ ...current, omniMegapixels: value }))}><strong dir="ltr">{value.toFixed(1)} MP · {OMNI_SIZES[value][skinAspect].join('×')}</strong><small>{value === 0.6 ? '≈2 דק׳ · עם סרטון ≈12 דק׳' : referenceVideos.length ? 'עם סרטון: איטי מאוד, עלול לחרוג מ־10GB' : value === 1 ? '≈3.5 דק׳' : '≈6 דק׳'}</small></button>)}
              </div>
              <p className="setting-note">FastH3 OmniRef · 8 סטפים קבועים · תמונות, אודיו ועד סרטון רפרנס אחד · {OMNI_DURATION[0]}–{OMNI_DURATION[1]} שניות. הסאונד של סרטון הרפרנס לא נכנס (רק התנועה והמצלמה). מעבדה — לא נבדק בפרודקשן.</p>
            </>}
            {effectiveEngine === 'pika' && <p className="setting-note">Pika H3 Flex על מודל H3 הרגיל · {pikaTurbo ? '4' : '6'} סטפים קבועים · 1.5MP ב־9:16 או 16:9 · {SKIN_DURATION[0]}–{pikaTurbo ? PIKA_TURBO_MAX_SECONDS : SKIN_DURATION[1]} שניות · מומלץ לאקשן</p>}
            {effectiveEngine === 'pika' && PIKA_TURBO_MODES.includes(mode) && <>
              <div className="setting-title turbo-profile-title"><span>מהירות Pika</span><small>Turbo נבדק בפריים פותח, פותח + סוגר ודיבוב</small></div>
              <div className="turbo-profile-toggle">
                <button type="button" className={!pikaTurbo ? 'active' : ''} aria-pressed={!pikaTurbo} onClick={() => setPreferences(current => ({ ...current, pikaSpeed: 'direct' }))}><strong dir="ltr">Pika · 6 steps</strong><small>כל אפשרויות ה־attention · עד {SKIN_DURATION[1]} שנ׳</small></button>
                <button type="button" className={pikaTurbo ? 'active' : ''} aria-pressed={pikaTurbo} disabled={!pikaTurboReady} onClick={() => setPreferences(current => ({ ...current, pikaSpeed: 'turbo4' }))}><strong dir="ltr">Turbo · 4 steps</strong><small>≈25–30% מהר יותר · Sage · עד {PIKA_TURBO_MAX_SECONDS} שנ׳ · טשטוש קל בתנועה מהירה</small></button>
              </div>
            </>}
            {effectiveEngine === 'singularity' && <>
              <div className="setting-title turbo-profile-title"><span>רמת עור</span><small>LoRA מהירות אחת בכל פעם</small></div>
              <div className="turbo-profile-toggle">
                {SKIN_TIERS.filter(tier => mode !== 'reference' || tier !== 'skin_app').map(tier => <button key={tier} type="button" className={preferences.skinTier === tier ? 'active' : ''} aria-pressed={preferences.skinTier === tier} onClick={() => setPreferences(current => ({ ...current, skinTier: tier }))}><strong dir="ltr">{skinTierLabel(tier)}</strong><small>{tier === 'skin_god' ? 'קלוז־אפ ופורטרט · העור הכי טוב · רקע רך' : tier === 'skin_balanced' ? 'מדיום ודיבור · עור טוב ותנועה אמינה' : tier === 'skin_max' ? 'וייד ואקשן · בלי People LoRA · הכי חכם' : 'הגרף של האפליקציה (Turbo v4) + Singularity + People'}</small></button>)}
              </div>
              <div className="setting-title turbo-profile-title"><span>גודל</span><small>9:16 או 16:9</small></div>
              <div className="turbo-profile-toggle">
                {((longTake15 ? [0.8] : longTakeParts > 1 ? [1, 1.5] : [0.8, 1, 1.5]) as SkinMegapixels[]).map(value => <button key={value} type="button" disabled={longTake15} className={skinMegapixels === value ? 'active' : ''} aria-pressed={skinMegapixels === value} onClick={() => { setPreferences(current => ({ ...current, skinMegapixels: value, skinOptions: value > 1 && current.skinOptions.part_seconds === 10 ? { ...current.skinOptions, part_seconds: 7 } : current.skinOptions })); if (value > 1 && longTakePartSeconds === 10 && longTakeParts > 1) setDuration(longTakeParts * 7); if (longTakeParts <= 1 && duration > SKIN_MAX_SECONDS[value]) setDuration(SKIN_MAX_SECONDS[value]) }}><strong dir="ltr">{value.toFixed(1)} MP · {SKIN_SIZES[value][skinAspect].join('×')}</strong><small>{longTake15 ? 'רק לחלקים של 15 שנ׳ (נבחר אוטומטית)' : value === 0.8 ? 'עד 15 שנ׳ בעבודה אחת · פחות פרטים' : value === 1 ? 'נבדק · ≈5.5–8 דק׳ · עד 10 שנ׳' : 'בבדיקה · עור חד יותר, איטי יותר · עד 7 שנ׳'}</small></button>)}
              </div>
              {longTakeAllowed && <>
                <div className="setting-title turbo-profile-title"><span>טייק ארוך</span><small>Context-Loop · חלקים רציפים</small></div>
                <div className="turbo-profile-toggle long-take-parts">
                  {([1, 2, 3, 4, 5, 6, 7, 8, 9] as LongTakeParts[]).map(parts => <button key={parts} type="button" disabled={(mode === 'frames' && parts > LONG_TAKE_END_FRAMES_MAX) || (longTakePartSeconds === 15 && parts > LONG_TAKE_15S_MAX_PARTS)} className={longTakeParts === parts ? 'active' : ''} aria-pressed={longTakeParts === parts} onClick={() => { setSkinOption('parts', parts); setDuration(parts > 1 ? parts * longTakePartSeconds : Math.min(duration, SKIN_MAX_SECONDS[preferences.skinMegapixels])) }}><strong dir="ltr">{parts === 1 ? 'Off' : `${parts} parts`}</strong><small dir="ltr">{parts === 1 ? `2–${SKIN_MAX_SECONDS[preferences.skinMegapixels]} s` : `${parts * longTakePartSeconds} s`}</small></button>)}
                </div>
                {longTakeParts > 1 && <>
                  <div className="setting-title turbo-profile-title"><span>אורך כל חלק</span><small>7, 10 ו־15 שנ׳ עם Memory nodes אוטומטית</small></div>
                  <div className="turbo-profile-toggle long-take-seconds">
                    {([5, 7, 10, 15] as LongTakePartSeconds[]).map(value => <button key={value} type="button" disabled={value === 10 && skinMegapixels > 1} className={longTakePartSeconds === value ? 'active' : ''} aria-pressed={longTakePartSeconds === value} onClick={() => {
                      const parts = value === 15 ? Math.min(longTakeParts, LONG_TAKE_15S_MAX_PARTS) as LongTakeParts : longTakeParts
                      setPreferences(current => ({ ...current, skinOptions: { ...current.skinOptions, part_seconds: value, parts } }))
                      setDuration(parts * value) }}><strong dir="ltr">{value} s</strong><small>{value === 5 ? 'ברירת מחדל · נבדק' : value === 7 ? 'נבדק ב־1.5 MP · 9 חלקים' : value === 10 ? 'רק 1 MP · נבדק עד 60 שנ׳' : 'רק 0.8 MP · Hard picture · עד 6 חלקים'}</small></button>)}
                  </div>
                  {longTake15 && <p className="setting-note">חלקים של 15 שנ׳ (issue #95): רצים ב־0.8 MP <span dir="ltr">({SKIN_SIZES[0.8][skinAspect].join('×')})</span> עם Hard picture, 2 חלקים בכל באץ׳. במעבדה: 2 × 15 שנ׳ = 28.5 שנ׳ ב־32 דק׳, בלי זליגה (ב־1 MP זלג). חשוב: תמונות פנים צריכות להיות מצולמות בתוך הסצנה (קלוז־אפ במקום עצמו) ולא פורטרט סטודיו — בניסיון הראשון חלק 2 קפץ ל־4.7 שנ׳ לפורטרט על רקע אפור. עם תמונת מיקום, היא נשלחת גדולה יותר (≈0.5 MP), ובכל חלק נוספת שורה שתמונות הפנים הן רק לפנים.</p>}
                  {longTakeMinutes(longTakeParts, longTakePartSeconds, skinMegapixels, effectiveAttention) !== null && <p className="setting-note long-take-estimate">זמן משוער: <b dir="ltr">≈ {formatMinutes(longTakeMinutes(longTakeParts, longTakePartSeconds, skinMegapixels, effectiveAttention) as number)}</b> · {longTakeParts} חלקים × <span dir="ltr">≈{Math.round((LONG_TAKE_PART_MINUTES[longTakePartSeconds][sizeKey(skinMegapixels)] ?? 0) * (LONG_TAKE_ATTENTION_FACTOR[effectiveAttention] ?? 1) * 10) / 10} min</span> לחלק, לפי הריצות שנמדדו (God, תמונות קטנות; int8 הכי מהיר, Sage ≈×1.16, רגיל ≈×1.8). תמונות מלאות, רמות אחרות או זליגה — יותר.</p>}
                  <div className="setting-title turbo-profile-title"><span>איך כל חלק מתחיל</span><small>המשך · חיתוך לקלוז־אפ · חזרה לרחב</small></div>
                  <div className="part-cuts">{longTakeCuts.slice(1).map((cut, offset) => {
                    const index = offset + 1
                    const wideBefore = longTakeWide(longTakeCuts.slice(0, index))
                    return <div key={index} className="part-cut-row"><span dir="ltr">{`Part ${index + 1}`}</span>
                      {(['continue', 'cut', 'cutback'] as PartCut[]).map(value => <button key={value} type="button" disabled={value === 'cutback' && (mode !== 'reference' || wideBefore)}
                        className={cut === value ? 'active' : ''} aria-pressed={cut === value}
                        onClick={() => setSkinOption('part_cuts', longTakeCuts.map((current, i) => i === index ? value : current))}>{PART_CUT_LABEL[value]}</button>)}</div>
                  })}</div>
                  {longTakeCutsUsed && <p className="setting-note">חיתוך: החלק לא ממשיך פריימים מהקודם (קלוז־אפ או זווית אחרת). חזרה לרחב: הגשר לוקח את הפריים האחרון של החלק הרחב האחרון (master frame) ומוסיף אותו כתמונת רפרנס קטנה, כך שהחדר, המקומות, האור והבגדים חוזרים כמו שהיו; בפרומפטים נוספת שורה שמזכירה אותה. עבודה אחת: לפני כל חזרה לרחב מתחיל באץ׳ חדש. במעבדה (wide → קלוז־אפ → חזרה → המשך, 7 שנ׳, 1632×928): 27 דק׳, בלי זליגה, הסצנה הנכונה בחזרה.</p>}
                  <div className="setting-title turbo-profile-title"><span>המשכיות בין החלקים</span><small>איך כל חלק ממשיך את הקודם</small></div>
                  <div className="turbo-profile-toggle">
                    {(['visual', 'hard'] as LongTakeContinuity[]).map(value => <button key={value} type="button" disabled={longTake15 && value === 'visual'} className={longTakeContinuity === value ? 'active' : ''} aria-pressed={longTakeContinuity === value} onClick={() => setSkinOption('continuity', value)}><strong dir="ltr">{value === 'visual' ? 'Visual continuity' : 'Hard picture'}</strong><small>{value === 'visual' ? 'ברירת מחדל · 22 פריימים מנחים · תנועה חופשית' : '39 פריימים נעולים · מעבר יציב יותר בסצנות כבדות · פחות תנועה'}</small></button>)}
                  </div>
                  <p className="setting-note">כתבו {longTakeParts} פרומפטים מלאים בתיבה אחת, אחד לכל חלק, מופרדים בשורה שיש בה רק <span dir="ltr">---</span>. כל חלק ממשיך מסוף הקודם: {longTakeContinuity === 'hard' ? '39 הפריימים האחרונים של תמונה וסאונד נעולים בדיוק (Hard picture), כדי שהמעבר לא יקפוץ בחדות או בבהירות; התנועה אחרי המעבר מעט מאופקת יותר.' : '22 הפריימים האחרונים של תמונה וסאונד מנחים אותו (Visual continuity), והתנועה חופשית. אם המעבר קופץ בסצנה כבדה, נסו Hard picture.'} {longTakeParts > (longTake15 ? 2 : 3) ? ` יותר מ־${longTake15 ? 2 : 3} חלקים רצים בבאצ׳ים של ${longTake15 ? 2 : 3} באותה עבודה: כל באץ׳ ממשיך מהחלקים השמורים, והטייק המלא נשמר בסוף.` : ''} {mode === 'reference' ? 'נבדק במעבדה עם God · int8: חלקים של 5 שנ׳, 7 שנ׳ ב־1.5 MP ו־10 שנ׳ ב־1 MP; שאר הרמות לא נבדקו.' : mode === 'frames' ? 'פריים פותח לחלק 1 ותמונת סיום לכל חלק (עד 8 חלקים). נבדק ב־1 MP עם God: 2 × 5 שנ׳ (מעבדה) ו־3 × 7 שנ׳ (כל חלק נחת על תמונת הסיום שלו).' : mode === 'lip_sync' ? `כל חלק מקבל את החלון שלו מהאודיו, והסרטון הסופי שומר את האודיו שלכם. האודיו צריך ${lipSyncWindow.toFixed(1)} שנ׳ (אורך הטייק בפועל, קצר מ־חלקים × אורך כי חלקים חופפים). בלי פריים פותח/סוגר. נבדק: 2 × 5 ו־4 × 5 שנ׳ ב־1 MP, God · int8.` : mode === 'opening' ? 'התמונה פותחת רק את חלק 1; שאר החלקים ממשיכים ממנו. נבדק: 2 × 5 שנ׳ ב־1 MP (מעבדה); אותו חיבור רץ ב־3 × 7 שנ׳ של פותח + סוגר.' : 'נבדק: 2 × 5 שנ׳ ב־1 MP, God · int8 (מעבדה).'}</p>
                </>}
              </>}
              <details className="skin-advanced">
                <summary>הגדרות מתקדמות</summary>
                <div className="skin-advanced-grid">
                  <label><span>Sampler</span><select value={skinPikaFlow ? 'pika' : 't8'} disabled={effectiveSkinTier === 'skin_app'} onChange={event => setPreferences(current => ({ ...current, skinOptions: { ...current.skinOptions, flow: event.target.value as 't8' | 'pika', tail_steps: event.target.value === 'pika' ? 0 : current.skinOptions.tail_steps } }))}><option value="t8">T8 Dual-Clock</option><option value="pika">Pika (6 steps)</option></select></label>
                  <label><span>מודל</span><select value={preferences.skinOptions.model} onChange={event => setSkinOption('model', event.target.value as SkinOptions['model'])}><option value="pruned">Pruned 21GB</option><option value="full">Full 34GB</option><option value="prism">PRISM (בלי LoRA)</option></select></label>
                  <label><span>Speed LoRA</span><select value={preferences.skinOptions.speed_lora} onChange={event => setSkinOption('speed_lora', event.target.value as SkinOptions['speed_lora'])}><option value="tier">לפי הרמה</option><option value="ema600">EMA-600 (Turbo v4)</option><option value="ref8">Ref2V 8-step</option><option value="ref_v01">Ref2VA v0.1 (האפליקציה)</option><option value="none">בלי</option></select></label>
                  <label><span>People strength</span><input dir="ltr" type="number" min="0" max="2" step="0.05" value={preferences.skinOptions.people_strength} onChange={event => setSkinOption('people_strength', clampNumber(event.target.value, 0, 2, 1))} /></label>
                  <label><span>Speed strength</span><input dir="ltr" type="number" min="0" max="2" step="0.05" value={preferences.skinOptions.speed_strength} onChange={event => setSkinOption('speed_strength', clampNumber(event.target.value, 0, 2, 1))} /></label>
                  <label><span>Shift video</span><input dir="ltr" type="number" min="1" max="30" step="0.5" value={preferences.skinOptions.shift_video} disabled={skinPikaFlow} onChange={event => setSkinOption('shift_video', clampNumber(event.target.value, 1, 30, 12))} /></label>
                  <label><span>Shift audio</span><input dir="ltr" type="number" min="1" max="30" step="0.5" value={preferences.skinOptions.shift_audio} disabled={skinPikaFlow} onChange={event => setSkinOption('shift_audio', clampNumber(event.target.value, 1, 30, 3))} /></label>
                  <label><span>Scheduler</span><select value={preferences.skinOptions.scheduler} disabled={skinPikaFlow} onChange={event => setSkinOption('scheduler', event.target.value as SkinOptions['scheduler'])}><option value="beta">beta</option><option value="beta57">beta57</option><option value="native_flow">native_flow</option></select></label>
                  <label><span>Tail detail steps</span><input dir="ltr" type="number" min="0" max="4" step="1" value={preferences.skinOptions.tail_steps} disabled={skinPikaFlow} onChange={event => setSkinOption('tail_steps', Math.round(clampNumber(event.target.value, 0, 4, 0)))} /></label>
                </div>
                {skinPikaFlow && <p className="setting-note">Pika sampler: lcm on Pika's 6 fixed steps, as in the Pika engine. Steps, scheduler, shift and tail-detail steps do not apply.</p>}
                {effectiveSkinTier === 'skin_app' && <p className="setting-note">App flow uses the app's Turbo sampler; the sampler choice applies to God, Balanced and Max.</p>}
                <button type="button" className="skin-advanced-reset" onClick={() => setPreferences(current => ({ ...current, skinOptions: SKIN_OPTION_DEFAULTS, skinSteps: 8 }))}>ברירת מחדל של החבילה</button>
              </details>
              <p className="setting-note">Singularity Ref2VA · מעבר אחד של 8 סטפים · 0.8, 1.0 או 1.5MP ב־9:16 או 16:9 · {SKIN_DURATION[0]}–{skinMaxSeconds} שניות בגודל הזה (7 ב־1.5MP, 10 ב־1MP, 15 ב־0.8MP). המילה r34l1sm נוספת לבד ברמות עם People. בפרומפט: אור רך, פנים גדולות בפריים, בלי glow/flawless/wet skin ובלי הוראות שליליות.</p>
            </>}
            {!ltxReady && mode !== 'reference' && <p className="setting-note">LTX 2.5 ייפתח כשקבצי המודל של LTX-2.5 נמצאים בתיקיית המודלים</p>}
            {mode === 'reference' && !ltxReferenceReady && <p className="setting-note">LTX רפרנס ייפתח כשקבצי ה־Ingredients IC-LoRA וה־upscaler של LTX 2.5 או 2.3 נמצאים בתיקיית המודלים</p>}
            {effectiveEngine === 'ltx' && <>
              {ltxReference ? <>
                <div className="setting-title turbo-profile-title"><span>מודל רפרנס</span><small>שני המתכונים שעבדו בבדיקות</small></div>
                <div className="turbo-profile-toggle">
                  <button type="button" className={effectiveLtxReferenceModel === '2.5' ? 'active' : ''} aria-pressed={effectiveLtxReferenceModel === '2.5'} disabled={!ltx25ReferenceReady} onClick={() => setPreferences(current => ({ ...current, ltxReferenceModel: '2.5' }))}><strong dir="ltr">LTX 2.5</strong><small>אותו מודל כמו שאר LTX · ≈3.5–5 דק׳ ל־5 שנ׳</small></button>
                  <button type="button" className={effectiveLtxReferenceModel === '2.3' ? 'active' : ''} aria-pressed={effectiveLtxReferenceModel === '2.3'} disabled={!ltx23ReferenceReady} onClick={() => setPreferences(current => ({ ...current, ltxReferenceModel: '2.3' }))}><strong dir="ltr">LTX 2.3</strong><small>מודל נפרד · כ־43GB RAM · ≈4 דק׳ ל־5 שנ׳</small></button>
                </div>
              </> : <>
                <div className="setting-title turbo-profile-title"><span>איכות LTX</span><small>מעבר אחד ברזולוציה מלאה</small></div>
                <div className="turbo-profile-toggle">
                  <button type="button" className={preferences.ltxQuality === 'balanced' ? 'active' : ''} aria-pressed={preferences.ltxQuality === 'balanced'} onClick={() => setPreferences(current => ({ ...current, ltxQuality: 'balanced' }))}><strong dir="ltr">Balanced · {LTX_SIZES.balanced[preferences.aspect].join('×')}</strong><small>הסנכרון הטוב ביותר · ≈3–5 דק׳ ל־5 שנ׳</small></button>
                  <button type="button" className={preferences.ltxQuality === 'high' ? 'active' : ''} aria-pressed={preferences.ltxQuality === 'high'} onClick={() => setPreferences(current => ({ ...current, ltxQuality: 'high' }))}><strong dir="ltr">High · {LTX_SIZES.high[preferences.aspect].join('×')}</strong><small>חד יותר, תנועת פה מעט קטנה יותר · ≈4–9 דק׳</small></button>
                </div>
              </>}
              {LTX_RECIPE_MODES.includes(mode) && <>
                <div className="setting-title turbo-profile-title"><span>מתכון LTX</span><small>של האפליקציה או התבנית הרשמית של ComfyUI</small></div>
                <div className="turbo-profile-toggle">
                  <button type="button" className={preferences.ltxRecipe === 'app' ? 'active' : ''} aria-pressed={preferences.ltxRecipe === 'app'} onClick={() => setPreferences(current => ({ ...current, ltxRecipe: 'app' }))}>אפליקציה</button>
                  <button type="button" className={preferences.ltxRecipe === 'official' ? 'active' : ''} aria-pressed={preferences.ltxRecipe === 'official'} onClick={() => setPreferences(current => ({ ...current, ltxRecipe: 'official' }))}>רשמי</button>
                </div>
              </>}
              {ltxVideoOptions && <>
                <div className="setting-title turbo-profile-title"><span>תיקונים אופציונליים</span><small>כבויים כברירת מחדל</small></div>
                <label className="seed-checkbox"><input type="checkbox" checked={preferences.ltxSharpDecode} onChange={event => setPreferences(current => ({ ...current, ltxSharpDecode: event.target.checked }))} /><span>פענוח חד</span><small>בלי טשטוש קצר כל 2 שניות</small></label>
                <label className="seed-checkbox"><input type="checkbox" checked={preferences.ltxCalmSampler} onChange={event => setPreferences(current => ({ ...current, ltxCalmSampler: event.target.checked }))} /><span>סמפלר רגוע</span><small>פחות ריצוד בפרטים</small></label>
              </>}
              {mode === 'lip_sync'
                ? <p className="setting-note">לסנכרון שפתיים טוב: פריים פותח שבו הפנים ממלאות את רוב התמונה, ופרומפט שמתאר את אותו קדרור ומצלמה סטטית. 8 סטפים קבועים · 1–10 שניות · האודיו נשמר כמו שהוא.</p>
                : mode === 'reference'
                ? <p className="setting-note">LTX רפרנס (Ingredients): תמונת רפרנס אחת בלבד — דף שמרכז דמויות, אביזרים ולוקיישן. תארי בפרומפט כל פריט לפי המיקום שלו בדף, ואת הסצנה, התנועה והסאונד. לרוחב בלבד · 1536×896 · עד 5 שניות.</p>
                : <p className="setting-note">LTX מייצר וידאו וסאונד יחד. תארי בפרומפט גם את התנועה, המצלמה והסאונד. 8 סטפים קבועים · 1–10 שניות{mode === 'frames' || mode === 'closing' ? ' · הפריים הסוגר נעול על הפריים האחרון' : ''}.</p>}
            </>}
            {mode === 'reference' && !referenceTurboReady && <p className="setting-note">Ref2VA Turbo יופיע אחרי הורדת ה־LoRA הייעודית</p>}
            {mode === 'reference' && referenceTurboReady && <p className="setting-note">Ref2VA Turbo משתמש ב־4 סטפים וב־LoRA ייעודית</p>}
            {mode === 'lip_sync' && effectiveEngine !== 'ltx' && <p className="setting-note">דיבוב משתמש ב־Native AudioLock · {effectiveEngine === 'fused_sla' ? 'Fused SLA INT8' : effectiveEngine === 'turbo' ? `Turbo ${preferences.turboProfile.toUpperCase()}` : 'Standard'} · 32B כדי לשמור את האודיו שהועלה מדויק.</p>}
            {!spectrumReady && <p className="setting-note">Spectrum יופיע אחרי שה־ComfyUI עם התוסף יופעל מחדש</p>}
            {effectiveEngine === 'fused_sla' && <p className="setting-note">Fused INT8 · SLA sparse attention · low VRAM chunking · 4 steps recommended; 8 is slower and can sharpen detail</p>}
            {effectiveEngine === 'fused_sla' && <div className="fused-workflow-picker">
              <div className="setting-title"><span>Fused workflow</span><small>{fusedWorkflowLabel(effectiveFusedWorkflow)}</small></div>
              <div className="fused-workflow-toggle">
                {(['direct', 'i2v_fl2v', 'ref2va', 'ref2va_multiref', 'derope', 'dyrope'] as FusedWorkflow[]).map(workflow => {
                  const modeAllowed = mode === 'lip_sync' ? workflow === 'direct' : mode === 'reference' ? workflow === 'ref2va' || workflow === 'ref2va_multiref' : (workflow !== 'ref2va' && workflow !== 'ref2va_multiref') && !(mode === 'text' && workflow === 'i2v_fl2v')
                  const ready = fusedWorkflowReady(workflow)
                  return <button key={workflow} type="button" className={effectiveFusedWorkflow === workflow ? 'active' : ''} aria-pressed={effectiveFusedWorkflow === workflow} disabled={!modeAllowed || !ready} onClick={() => selectFusedWorkflow(workflow)}>
                    <strong>{fusedWorkflowLabel(workflow)}</strong><small>{workflow === 'direct' ? '01 · 4–8 steps' : workflow === 'i2v_fl2v' ? '04 · opening/closing frame' : workflow === 'ref2va' ? '05 · one reference image' : workflow === 'ref2va_multiref' ? '05 · 9 images · 3 videos · audio' : workflow === 'derope' ? '02 · two-pass recovery' : '03 · temporal adapter'}</small>
                  </button>
                })}
              </div>
              {effectiveFusedWorkflow !== 'direct' && <p className="setting-note">Official workflow · {fusedWorkflowHasFixedSteps ? 'fixed 4 steps' : '4–8 steps'} · higher VRAM/time than Direct SLA</p>}
            </div>}
            {effectiveEngine === 'turbo' && mode !== 'reference' && <>
              <div className="setting-title turbo-profile-title"><span>Turbo LoRA</span><small>בחירת אופי התוצאה</small></div>
              <div className="turbo-profile-toggle">
                <button type="button" className={preferences.turboProfile === 'v1' ? 'active' : ''} aria-pressed={preferences.turboProfile === 'v1'} onClick={() => selectTurboProfile('v1')}><strong>v1 · 850</strong><small>יציב יותר בתנועה מהירה</small></button>
                <button type="button" className={preferences.turboProfile === 'v4' ? 'active' : ''} aria-pressed={preferences.turboProfile === 'v4'} disabled={!turboV4Ready} onClick={() => selectTurboProfile('v4')}><strong>v4 · 600</strong><small>פנים ופרטים טובים יותר</small></button>
              </div>
              {!turboV4Ready && <p className="setting-note">Turbo v4 ייפתח אחרי הורדת המודל ובדיקת checksum</p>}
              {preferences.turboProfile === 'v4' && generationSteps === 4 && <p className="setting-note">בתנועה מהירה v4 על 4 סטפים עלול למרוח; 6–8 סטפים מומלצים</p>}
            </>}
            {allowedAttentionModes.length > 1 && <>
              <div className="setting-title turbo-profile-title"><span>האצת Attention</span><small>לפי עבודה, בלי להפעיל מחדש את ComfyUI</small></div>
              <div className="turbo-profile-toggle attention-toggle">
                {allowedAttentionModes.map(attention => (
                  <button key={attention} type="button" className={effectiveAttention === attention ? 'active' : ''} aria-pressed={effectiveAttention === attention} onClick={() => setPreferences(current => ({ ...current, attentionMode: attention }))}>
                    <strong dir="ltr">{attentionLabel(attention)}</strong>
                    <small>{attention === 'int8' ? (effectiveEngine === 'singularity' ? '≈16% מהיר מ־Sage · אותה תמונה' : effectiveEngine === 'ltx' ? '≈30–40% מהיר יותר · אותה תמונה' : '≈50% מהיר יותר · אותה תמונה') : attention === 'standard' ? 'כמו היום' : attention === 'sage' ? (effectiveEngine === 'fused_sla' ? 'ניסיוני ב־Fused SLA' : '≈25–35% מהיר יותר · אותה תמונה') : attention === 'sla' ? '≈55–75% מהיר יותר · שינוי קל בתמונה' : 'הכי מהיר · שינוי קל בתמונה'}</small>
                  </button>
                ))}
              </div>
              {effectiveAttention === 'int8' && <p className="setting-note">Int8 = ה־attention המובנה של ComfyUI ב־int8; נבדק במעבדה עם אותם seeds: אותה תמונה ואותו זיכרון.{effectiveEngine === 'turbo' ? ' ב־Turbo גם הפענוח עובר ל־VAE ב־int8 (פי 2 מהיר יותר).' : ''}</p>}
              {effectiveEngine === 'fused_sla' && effectiveAttention === 'sage' && <p className="setting-note">ב־Fused SLA המהירות עם Sage לא עקבית ב־1.5MP; בדקי מול רגיל</p>}
            </>}
          </div>

          {effectiveEngine !== 'ltx' && <div className="setting-block">
            <div className="setting-title"><span>Text Encoder</span><small>זיכרון מול דיוק</small></div>
            <div className="encoder-toggle">
              <button type="button" className={effectiveEncoder === 'native' ? 'active' : ''} aria-pressed={effectiveEncoder === 'native'} onClick={() => selectEncoder('native')}>
                <BrainCircuit size={17} /><span><strong>32B מקורי</strong><small>דיוק מלא</small></span>
              </button>
              <button type="button" className={effectiveEncoder === 'clipproj' ? 'active' : ''} aria-pressed={effectiveEncoder === 'clipproj'} disabled={mode === 'lip_sync' || effectiveEngine === 'fused_sla' || !clipprojReady} onClick={() => selectEncoder('clipproj')}>
                <Sparkles size={17} /><span><strong>ClipProj 4B</strong><small>חסכוני · ניסיוני</small></span>
              </button>
            </div>
            {!clipprojReady && <p className="setting-note">ClipProj ייפתח אחרי סיום ההתקנה והפעלה מחדש של ComfyUI</p>}
            {effectiveEncoder === 'clipproj' && mode === 'reference' && <p className="setting-note">ברפרנס ClipProj משתמש במצב resident ולכן העומס על 8GB עשוי להיות גבוה</p>}
          </div>}

          {effectiveEngine !== 'ltx' && <div className="setting-block">
            <div className="setting-title"><span>סטפים</span><small>{stepRange.recommended} מומלץ</small></div>
            <div className="stepper">
              <button type="button" aria-label="הפחתת סטפים" onClick={() => setGenerationSteps(generationSteps - 1)} disabled={generationSteps === stepRange.min}><Minus size={16} /></button>
              <div><strong>{generationSteps}</strong><span>סטפים</span></div>
              <button type="button" aria-label="הוספת סטפים" onClick={() => setGenerationSteps(generationSteps + 1)} disabled={generationSteps === stepRange.max}><Plus size={16} /></button>
            </div>
            <input className="steps-range" dir="ltr" type="range" min={stepRange.min} max={stepRange.max} step="1" value={generationSteps} onChange={event => setGenerationSteps(Number(event.target.value))} aria-label="מספר סטפים" />
            <div className="range-labels"><span>{stepRange.min}</span><span>{stepRange.max}</span></div>
          </div>}

          <div className="setting-block audio-setting-block">
            <div className="setting-title"><span>אודיו</span><small>ערוץ שמע בתוצאה</small></div>
            {mode === 'lip_sync' ? <div className="audio-output-toggle fixed-audio"><AudioLines size={17} /><span>האודיו שהועלה</span><small>יישמר בתוצאה</small></div> : <label className="audio-output-toggle"><input type="checkbox" checked={!noAudio} onChange={event => setNoAudio(!event.target.checked)} /><span>{noAudio ? 'ללא אודיו' : 'כולל אודיו'}</span><small>{noAudio ? 'MP4 ללא ערוץ שמע' : effectiveEngine === 'ltx' ? 'LTX ייצור וימזג אודיו' : 'H3 ייצור וימזג אודיו'}</small></label>}
          </div>

          <div className="setting-block audio-setting-block">
            <div className="setting-title"><span>חוקי זליגה</span><small>ביטול עבודה תקועה</small></div>
            <label className="audio-output-toggle"><input type="checkbox" checked={noLimits} onChange={event => setNoLimits(event.target.checked)} /><span>{noLimits ? 'ללא מגבלות — תן לזה לרוץ' : 'חוקי הזליגה פעילים'}</span><small>{noLimits ? 'העבודה לא תבוטל גם אם תזלוג ל־RAM; הכרטיס יראה שהיא זולגת' : 'צעד שנתקע מעבר למגבלה מבוטל, ו־ComfyUI מופעל מחדש'}</small></label>
          </div>

          <div className="setting-block resolution-block">
            <div className="setting-title"><span>רזולוציה</span><small>כפולות 32 שמתאימות ל־H3</small></div>
            <div className="aspect-grid">{aspectOptions.map(aspect => <button type="button" key={aspect} className={(ltxReference ? aspect === '16:9' : preferences.aspect === aspect) ? 'active' : ''} disabled={ltxReference && aspect !== '16:9'} onClick={() => setPreferences(current => ({ ...current, aspect }))}>{aspect}</button>)}</div>
            {effectiveEngine !== 'ltx' && <label className="numeric-control"><span>Megapixels</span><input dir="ltr" type="number" min="0.1" max="2" step="0.01" value={preferences.megapixels} onChange={event => setPreferences(current => ({ ...current, megapixels: Math.max(0.1, Math.min(2, Number(event.target.value) || 0.1)) }))} /><small>טווח 0.1–2.0 · H3 מעגל לכפולות 32</small></label>}
            <div className="calculated-resolution">{calculatedResolution.id} · {(calculatedResolution.width * calculatedResolution.height / 1_000_000).toFixed(2)} MP בפועל</div>
            <div className="seed-control">
              <label className="seed-checkbox"><input type="checkbox" checked={seedEnabled} onChange={event => setSeedEnabled(event.target.checked)} /><span>הזנת Seed ידנית</span><small>כבוי = אקראי</small></label>
              {seedEnabled && <input className="seed-input" dir="ltr" type="text" inputMode="numeric" pattern="[0-9]*" value={seedInput} placeholder="למשל 123456789" onChange={event => setSeedInput(event.target.value.replace(/[^0-9]/g, '').slice(0, 20))} />}
            </div>
          </div>
        </div>

        <div className="generation-summary">
          <div className="profile-summary"><b dir="ltr">{ltxReference ? `LTX ${effectiveLtxReferenceModel} Ref` : engineLabel(effectiveEngine)}</b>{effectiveEngine === 'turbo' && mode !== 'reference' && <><i>·</i><b dir="ltr">{preferences.turboProfile.toUpperCase()}</b></>}<i>·</i><b dir="ltr">{effectiveEngine === 'ltx' ? 'Gemma 12B' : encoderLabel(effectiveEncoder)}</b><i>·</i><b>{generationSteps} סטפים</b><i>·</i><b dir="ltr">{calculatedResolution.id}</b></div>
          <small>{loadLevel === 'normal' ? 'מוכן ליצירה' : 'לפני השליחה יוצג אישור עומס'}</small>
        </div>
      </div>

      <div className="final-row">
        <label className="duration-input"><span>משך בשניות</span><input dir="ltr" type="number" min="0.5" max="60" step="0.1" value={duration} onChange={event => { const value = Math.max(0.5, Math.min(60, Number(event.target.value) || 0.5)); setDuration(value) }} /><small>{effectiveEngine === 'ltx' ? (mode === 'lip_sync' ? 'LTX 2.5 · 1–10 שניות · האודיו ייחתך לאורך הזה' : ltxReference ? `LTX ${effectiveLtxReferenceModel} רפרנס · 1–${LTX_REFERENCE_MAX_SECONDS} שניות` : 'LTX 2.5 · 1–10 שניות') : mode === 'lip_sync' ? 'האודיו ייחתך או יושלם בשקט לאורך הזה' : 'H3 מעגל אוטומטית לפריים הקרוב'}</small></label>
        <button className="create-button" onClick={() => { void submit() }} disabled={sending || isRecording} aria-busy={sending}><span>{sending ? 'שולח…' : connected ? `צור רצף של ${paragraphCount} שוטים` : batch ? `הוסף ${paragraphCount} לתור` : 'צור וידאו'}</span>{sending ? <LoaderCircle className="spin" size={19} /> : connected ? <Route size={18} /> : <Send size={18} />}</button>
      </div>
      {mode === 'reference' && !referenceReady && <p className="quiet-warning">מודל הרפרנס עדיין בהתקנה. פריימים וטקסט זמינים כרגיל.</p>}
    </section>

    <section className="queue-section">
      <div className="section-heading"><div><span>התור שלך</span><h2>{active.length || activeSequences.length ? 'היצירה בתנועה' : queued.length || queuedSequences.length ? 'ממתין ליצירה' : 'הכול שקט כרגע'}</h2></div><span className="queue-count">{active.length + queued.length + activeSequences.length + queuedSequences.length}</span></div>
      <MainSectionError message={mainErrors.queue} onDismiss={() => clearMainError('queue')} />
      {!active.length && !queued.length && !activeSequences.length && !queuedSequences.length && <div className="empty"><div><Play size={22} /></div><p>הסרטון הבא שלך מתחיל בפרומפט למעלה</p></div>}
      {(!!active.length || !!activeSequences.length) && <div className="queue-cards-grid">
        {activeSequences.map(sequence => <SequenceCard key={sequence.id} sequence={sequence} assignment={assignmentFor('sequence',sequence.id)} csrf={csrf} onCancel={() => mutate(`/api/sequences/${sequence.id}/cancel`)} />)}
        {active.map(j => <JobCard key={j.id} job={j} assignment={assignmentFor('job',j.id)} csrf={csrf} onCancel={() => mutate(`/api/jobs/${j.id}/cancel`)} />)}
      </div>}
      {!!queuedTasks.length && <section className="asset-result-container queue-folder">
        <div className="asset-container-head">
          <button type="button" className="asset-container-toggle" onClick={toggleQueue} aria-expanded={!queueCollapsed}>
            {queueCollapsed ? <ChevronLeft size={17}/> : <ChevronDown size={17}/>}
            <Folder size={17}/><strong>ממתינים בתור</strong><span>{queuedTasks.length} {queuedTasks.length === 1 ? 'עבודה' : 'עבודות'}</span>
          </button>
        </div>
        {!queueCollapsed && <div className="asset-container-content cards queue-cards-grid">
          {queuedTasks.map(task => task.kind === 'sequence'
            ? <SequenceCard key={task.sequence.id} sequence={task.sequence} assignment={assignmentFor('sequence',task.sequence.id)} csrf={csrf} onCancel={() => mutate(`/api/sequences/${task.sequence.id}/cancel`)} />
            : <JobCard key={task.job.id} job={task.job} assignment={assignmentFor('job',task.job.id)} csrf={csrf} index={queued.indexOf(task.job)} total={queued.length} onUp={() => move(task.job.id, -1)} onDown={() => move(task.job.id, 1)} onDelete={() => { void deleteGeneratedAsset('job',task.job.id,task.job.prompt.slice(0,80)) }} />)}
        </div>}
      </section>}
    </section>

    {(!!history.length || !!sequenceHistory.length) && <section className="results-section" ref={resultsSectionRef}>
      <div className="section-heading"><div><span>תוצאות</span><h2>הסרטונים האחרונים</h2></div><div className="section-heading-actions"><span className="selection-hint">{bulkMode ? 'בחר נכסים להעברה או מחיקה' : 'בחר לפי סדר לחיבור'}</span>{!bulkMode && <button type="button" className="bulk-mode-toggle" onClick={() => setPostSheet({ operation: 'upscale' })}><Upload size={14} /> עיבוד וידאו חיצוני</button>}{!bulkMode && <button type="button" className="bulk-mode-toggle" onClick={() => setSwapSheet({})}><Users size={14} /> החלפת דמות</button>}{!bulkMode && <button type="button" className="bulk-mode-toggle" onClick={() => setEditSheet({})}><Wand2 size={14} /> עריכת וידאו</button>}{!bulkMode && <button type="button" className="bulk-mode-toggle" onClick={toggleBulkMode}><Check size={14} /> בחירה מרובה</button>}</div></div>
      <MainSectionError message={mainErrors.library} onDismiss={() => clearMainError('library')} />
      <div className="results-find">
        <label><Search size={16} /><input type="search" dir="auto" value={findText} onChange={event => setFindText(event.target.value)} placeholder="חיפוש: כל חלק ממזהה, שם קובץ, תיקייה או מילים" aria-label="Find results" /></label>
        {!!findText && <button type="button" onClick={() => setFindText('')} aria-label="Clear search"><X size={15} /></button>}
        {!!findQuery && <span className="results-find-count" role="status">{findLoading && foundJobs === null ? 'מחפש…' : `${foundResultAssets.length} נמצאו${foundActiveCount ? ` · ${foundActiveCount} בתור או רצים למעלה` : ''}`}</span>}
      </div>
      {!!findQuery && !findLoading && foundJobs !== null && !foundResultAssets.length && <div className="empty"><div><Search size={22}/></div><p>{foundActiveCount ? 'The matching jobs are still queued or running (see above).' : 'No result matches this search.'}</p></div>}
      {!!selectedResults.length && <div className="join-dock">
        <div className="join-dock-head"><div><Combine size={18} /><span><strong>{selectedResults.length} קטעים נבחרו</strong><small>זה יהיה סדר החיבור</small></span></div><button type="button" onClick={() => setSelectedResults([])}>נקה</button></div>
        <div className="join-order">{selectedResults.map((reference, index) => <div className="join-chip" key={reference}><b>{index + 1}</b><span>{selectedResultLabel(reference)}</span><button type="button" onClick={() => moveSelectedResult(index, -1)} disabled={index === 0}><ArrowUp size={14} /></button><button type="button" onClick={() => moveSelectedResult(index, 1)} disabled={index === selectedResults.length - 1}><ArrowDown size={14} /></button><button type="button" onClick={() => toggleResult(reference)}><X size={14} /></button></div>)}</div>
        <button type="button" className="join-button" disabled={selectedResults.length < 2 || joining} onClick={() => { void joinSelected() }}>{joining ? <LoaderCircle className="spin" size={17} /> : <Combine size={17} />} {joining ? 'מוסיף לתור…' : 'חבר לסרטון אחד'}</button>
      </div>}
      {bulkMode && <div className="bulk-dock">
        <div className="bulk-dock-head"><div><Check size={18} /><span><strong>{bulkSelected.length} נכסים נבחרו</strong><small>הפעולה תבוצע על כל הנכסים שנבחרו</small></span></div><div className="bulk-dock-head-actions"><button type="button" className="bulk-dock-select-all" disabled={!bulkSourceProject || !bulkCandidates.length} onClick={selectAllBulkVisible}><Check size={14} /> {allBulkVisibleSelected ? 'בטל בחירת הכול' : 'בחר הכול'}</button><button type="button" className="bulk-dock-done" onClick={toggleBulkMode}><Check size={14} /> סיום בחירה</button></div></div>
        <div className="bulk-dock-controls">
          <label><span>מפרויקט</span><select value={bulkSourceProject} onChange={event => { setBulkSourceProject(event.target.value); setBulkSourceFolder('') }}><option value="">בחר פרויקט…</option><option value="all">כל הפרויקטים ביחד</option><option value="unassigned">ללא פרויקט</option>{library.projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
          <label><span>מתיקייה</span><select value={bulkSourceFolder} disabled={!bulkSourceProject || ['all', 'unassigned'].includes(bulkSourceProject)} onChange={event => setBulkSourceFolder(event.target.value)}><option value="">כל התיקיות בפרויקט</option><option value="root">שורש הפרויקט</option>{library.projects.find(project => project.id === bulkSourceProject)?.folders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}</select></label>
          <label><span>העבר לפרויקט</span><select value={bulkProject} onChange={event => { setBulkProject(event.target.value); setBulkFolder('') }}><option value="">ללא פרויקט · פלט ComfyUI</option>{library.projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
          <label><span>תיקייה</span><select value={bulkFolder} disabled={!bulkProject} onChange={event => setBulkFolder(event.target.value)}><option value="">שורש הפרויקט</option>{library.projects.find(project => project.id === bulkProject)?.folders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}</select></label>
          <button type="button" className="bulk-move-button" disabled={!bulkSelected.length || bulkBusy || bulkHasUnmovableSelection} title={bulkHasUnmovableSelection ? 'העברה זמינה רק לנכסים שהסתיימו בהצלחה' : undefined} onClick={() => { void moveBulkAssets() }}>{bulkBusy ? <LoaderCircle className="spin" size={15} /> : <Move size={15} />} העבר</button>
          <button type="button" className="bulk-delete-button" disabled={!bulkSelected.length || bulkBusy} onClick={() => { void deleteBulkAssets() }}>{bulkBusy ? <LoaderCircle className="spin" size={15} /> : <Trash2 size={15} />} מחק</button>
        </div>
        {bulkHasUnmovableSelection && <small className="bulk-dock-note">נכסים שנכשלו או בוטלו ניתנים למחיקה בלבד; הסר אותם מהבחירה כדי להעביר את השאר.</small>}
      </div>}
      <div className="asset-results-tree">
        {(() => {
          const unassigned = displayedResultAssets.filter(asset => !assignmentFor(asset.kind, asset.id))
          const selectedProjects = libraryProject === 'all' || findQuery ? library.projects : library.projects.filter(project => project.id === libraryProject)
          return <>
            {(libraryProject === 'all' || libraryProject === 'unassigned' || !!findQuery) && !!unassigned.length && renderAssetContainer('unassigned', 'ללא פרויקט', unassigned, 'unassigned')}
            {(libraryProject !== 'unassigned' || !!findQuery) && selectedProjects.map(project => {
              const assets = displayedResultAssets.filter(asset => assignmentFor(asset.kind, asset.id)?.project_id === project.id)
              if (findQuery) return assets.length ? renderProjectResults(project, assets) : null
              return assets.length || libraryProject === project.id || (libraryProject === 'all' && project.folders.length) ? renderProjectResults(project, assets) : null
            })}
          </>
        })()}
      </div>
      {!findQuery && !bulkMode && jobs.length < jobsTotal && <button type="button" className="history-load-more" onClick={() => { const next = Math.min(jobsTotal, loadedJobsLimitRef.current + 24); setLoadedJobsLimit(next); void load(true, next) }}>Load 24 more · {jobsTotal - jobs.length} remaining</button>}
      {!findQuery && !visibleSequenceHistory.length && !visibleHistory.length && <div className="empty"><div><Folder size={22}/></div><p>No generated videos are stored in this location.</p></div>}
    </section>}
    <footer>H3 עובד מקומית · החיבור זמין רק ברשת הפרטית שלך</footer>

    {confirming && <div className="dialog-backdrop" onMouseDown={() => setConfirming(false)}>
      <section className="workload-dialog" role="dialog" aria-modal="true" aria-labelledby="workload-title" onMouseDown={event => event.stopPropagation()}>
        <div className="dialog-icon"><ShieldAlert size={22} /></div>
        <span className="dialog-eyebrow">בדיקה לפני התור</span>
        <h2 id="workload-title">{relativeLoad >= 2 ? 'ההגדרה הזו כבדה' : 'זה תור ארוך'}</h2>
        <p>המחשב עשוי לעבוד זמן רב ולהשתמש בהרבה זיכרון. אפשר להמשיך, או לחזור ולהוריד סטפים, משך או רזולוציה.</p>
        <div className="dialog-specs">
          <span>{engineLabel(effectiveEngine)}</span>
          {effectiveEngine === 'turbo' && mode !== 'reference' && <span>{preferences.turboProfile.toUpperCase()}</span>}
          <span>{encoderLabel(effectiveEncoder)}</span>
          <span>{generationSteps} סטפים</span>
          <span>{calculatedResolution.id}</span><span>{effectiveEngine === 'singularity' && longTakeParts > 1 ? `${longTakeParts} × ${LONG_TAKE_PART_FRAMES[longTakePartSeconds]} frames` : `${h3Frames} frames`}</span>
          {effectiveEngine === 'singularity' && longTakeParts > 1 && longTakeMinutes(longTakeParts, longTakePartSeconds, skinMegapixels, effectiveAttention) !== null && <span dir="ltr">≈ {formatMinutes(longTakeMinutes(longTakeParts, longTakePartSeconds, skinMegapixels, effectiveAttention) as number)}</span>}
          <span>{duration} שנ׳</span>
          {batch && <span>{paragraphCount} משימות</span>}
        </div>
        <div className="dialog-actions">
          <button type="button" onClick={() => setConfirming(false)}>חזרה להגדרות</button>
          <button type="button" className="confirm" autoFocus onClick={() => { void submit(true) }}>הוסף בכל זאת</button>
        </div>
      </section>
    </div>}
    {editingAsset && <div className="dialog-backdrop asset-dialog-backdrop" onMouseDown={() => setEditingAsset(null)}><section className="asset-dialog" role="dialog" aria-modal="true" aria-labelledby="asset-dialog-title" onMouseDown={event => event.stopPropagation()}><MainSectionError message={mainErrors.asset} className="asset-modal-error" onDismiss={() => clearMainError('asset')} /><div className="asset-dialog-head"><div><span>ארגון קובץ</span><h2 id="asset-dialog-title">העברה או שינוי שם</h2></div><button onClick={() => setEditingAsset(null)} aria-label="סגירה"><X size={17}/></button></div><p>{editingAsset.label}</p><label><span>פרויקט</span><select value={editProject} onChange={event => { setEditProject(event.target.value); setEditFolder('') }}><option value="">ללא פרויקט · חזרה לפלט של ComfyUI</option>{library.projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><label><span>תיקייה</span><select value={editFolder} disabled={!editProject} onChange={event => setEditFolder(event.target.value)}><option value="">שורש הפרויקט</option>{library.projects.find(project => project.id === editProject)?.folders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}</select></label><label><span>שם הקובץ</span><div className="asset-filename"><input value={editFilename} disabled={!editProject} onChange={event => setEditFilename(event.target.value)} placeholder="השארת שם הקובץ הנוכחי"/><b>.mp4</b></div></label><small>העברה או שינוי שם כאן משנים את הקובץ בפועל ושומרים על הקישור ב־Studio.</small><div className="asset-dialog-actions"><button onClick={() => setEditingAsset(null)}>ביטול</button><button className="confirm" onClick={() => { void saveAssetLocation() }}><Move size={15}/> שמירת שינויים</button></div></section></div>}
    </>}
    <FeedbackToast feedback={feedback.feedback} onDismiss={feedback.dismiss} />
    <AppModal modal={appModal.modal} value={appModal.value} onValueChange={appModal.setValue} onResolve={appModal.resolveModal} />
    {swapSheet && <SwapSheet jobId={swapSheet.jobId} csrf={csrf} onClose={() => setSwapSheet(null)}
      onQueued={() => { feedback.notify('success', 'ההחלפה נוספה לתור'); void load(true) }} />}
    {editSheet && <VideoEditSheet job={editSheet.job && { id: editSheet.job.id, width: editSheet.job.width, height: editSheet.job.height, duration: editSheet.job.duration, video_url: editSheet.job.video_url }} csrf={csrf}
      onClose={() => setEditSheet(null)} onQueued={() => { setEditSheet(null); feedback.notify('success', 'העריכה נוספה לתור'); void load(true) }} />}
    {postSheet && <PostProcessSheet job={postSheet.job && { id: postSheet.job.id, width: postSheet.job.width, height: postSheet.job.height, duration: postSheet.job.duration, method: postSheet.job.engine === 'post' ? postSheet.job.workflow_variant || undefined : undefined }} operation={postSheet.operation} csrf={csrf} visualEnhancer={visualEnhancerReady}
      onClose={() => setPostSheet(null)} onQueued={() => { setPostSheet(null); feedback.notify('success', 'נוספה עבודת עיבוד לתור'); void load(true) }} />}
  </main>
}

type MainErrorScope = 'recording' | 'library' | 'asset' | 'settings' | 'system' | 'generation' | 'queue'

function MainSectionError({ message, onDismiss, className = '' }: { message?: string; onDismiss: () => void; className?: string }) {
  if (!message) return null
  return <div className={`error-banner section-error ${className}`} role="alert"><span>{message}</span><button type="button" onClick={onDismiss} aria-label="Dismiss error"><X size={14} /></button></div>
}

function LastFrameControl({ sourceType, sourceId, csrf, videoUrl }: { sourceType: 'job' | 'sequence'; sourceId: string; csrf?: string; videoUrl?: string }) {
  const [frameUrl, setFrameUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!videoUrl) return null

  const extract = async () => {
    if (!csrf || busy) return
    setBusy(true)
    setError('')
    try {
      const collection = sourceType === 'job' ? 'jobs' : 'sequences'
      const response = await fetch(`/api/${collection}/${sourceId}/last-frame`, {
        method: 'POST',
        headers: { 'X-CSRF-Token': csrf },
      })
      const payload = await response.json().catch(() => ({})) as { image_url?: string; detail?: string }
      if (!response.ok || !payload.image_url) throw new Error(payload.detail || 'Last frame extraction failed')
      setFrameUrl(`${payload.image_url}?v=${Date.now()}`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Last frame extraction failed')
    } finally {
      setBusy(false)
    }
  }

  return <div className="last-frame-control">
    <button type="button" onClick={() => { void extract() }} disabled={!csrf || busy} title="Extract the final decoded frame from this video">
      {busy ? <LoaderCircle className="spin" size={14} /> : <ImageIcon size={14} />}
      {busy ? 'Extracting…' : 'Extract last frame'}
    </button>
    {frameUrl && <a className="last-frame-preview" href={frameUrl} download={`${sourceType}_${sourceId}_last_frame.png`} title="Open or download extracted last frame">
      <img src={frameUrl} alt="Extracted last frame" />
      <span>Last frame · open/download</span>
    </a>}
    {error && <small className="last-frame-error" role="alert">{error}</small>}
  </div>
}

// What went into a job, from its stored source files.
function jobInputsLabel(assets: JobSourceAsset[] | undefined): string {
  const count = (kind: string) => (assets || []).filter(asset => asset.kind === kind).length
  const parts = [
    count('reference image') ? `${count('reference image')} ref image${count('reference image') > 1 ? 's' : ''}` : '',
    count('reference video') ? `${count('reference video')} ref video` : '',
    count('reference audio') ? 'ref audio' : '',
    count('image') || count('opening frame') ? 'opening frame' : '',
    count('closing frame') ? 'closing frame' : '',
    count('audio') ? 'lip-sync audio' : '',
  ].filter(Boolean)
  return parts.length ? parts.join(' + ') : 'text only'
}

// Issue #43: "3 shots · cuts at 7.3 s, 14.6 s": each shot was smoothed on its own (no ghost frame at a cut).
function postCutsLabel(options: PostOptions): string {
  const cuts = options.cuts || []
  const at = cuts.map(frame => `${(frame / (options.source_fps || 24)).toFixed(1)} s`).join(', ')
  return `${cuts.length + 1} shots · ${cuts.length === 1 ? 'cut' : 'cuts'} at ${at}`
}

// Issue #93: the stored Singularity options for a rerun, over the defaults. Picture roles and crops live in their
// own form state and come back with the pictures (rerunReferenceRoles).
function rerunSkinOptions(json: string | null | undefined): SkinOptions {
  let stored: Partial<SkinOptions> = {}
  try { stored = JSON.parse(json || '{}') || {} } catch { stored = {} }
  const { ref_roles: _roles, ref_crops: _crops, ...rest } = stored
  return { ...SKIN_OPTION_DEFAULTS, ...rest }
}

// Issue #93: the job's picture roles, for the pictures a rerun reloads. Crop marks are not brought back: the stored
// pictures are already the cropped ones, and a second crop would cut into the crop.
function rerunReferenceRoles(json: string | null | undefined): ReferenceRole[] | null {
  try { const roles = JSON.parse(json || '{}')?.ref_roles; return Array.isArray(roles) && roles.length ? roles : null } catch { return null }
}

function skinIsBase(job: { skin_options_json?: string | null }): boolean {
  try { return JSON.parse(job.skin_options_json || '{}')?.model === 'base' } catch { return false }
}

// Character swap jobs (engine "swap"): what really runs, from the swap options the bridge stored with the job
function swapDisplay(job: Job) {
  if (job.engine !== 'swap') return
  const card = job.swap_options?.card
  const video = job.metrics?.ffprobe?.streams?.find(stream => stream.codec_type === 'video')
  return { kind: card?.kind || 'Character swap', tags: card?.tags || [],
    size: video?.width && video?.height ? `${video.width}×${video.height}` : undefined }
}

function swapPrompt(job: Job) {
  const set = job.swap_options?.graph?.set || {}
  const add = job.swap_options?.graph?.add || {}
  // chained Viggle windows: node 11 is window 1, w<k>_cond are the rest; all of them are shown in order
  const more = Object.keys(add).filter(id => /^w\d+_cond$/.test(id))
    .sort((a, b) => parseInt(a.slice(1)) - parseInt(b.slice(1))).map(id => add[id]?.inputs?.prompt)
  const first = set['11.prompt'] ?? set['reference_conditioning.prompt']
  const text = more.length && typeof first === 'string' ? [first, ...more].map((p, i) => `[Window ${i + 1}]\n${p}`).join('\n\n') : first
  return typeof text === 'string' && text.trim() ? text : undefined
}

function JobCard({ job, assignment, csrf, index, total, selectedOrder, onSelect, onManage, onUp, onDown, onDelete, onCancel, onRerun, onUseSeed, onPostProcess, onSwap, onEdit, rerunLoading, bulkMode, bulkSelected, onToggleBulk }: { job: Job; assignment?: AssetAssignment; csrf?: string; index?: number; total?: number; selectedOrder?: number; onSelect?: () => void; onManage?: () => void; onUp?: () => void; onDown?: () => void; onDelete?: () => void; onCancel?: () => void; onRerun?: () => void; onUseSeed?: () => void; onPostProcess?: (operation: PostSheetOperation) => void; onSwap?: () => void; onEdit?: () => void; rerunLoading?: boolean; bulkMode?: boolean; bulkSelected?: boolean; onToggleBulk?: () => void }) {
  const labels: Record<Status, string> = { queued: 'ממתין', starting: 'מפעיל מנוע', running: 'יוצר עכשיו', verifying: 'בודק וידאו', completed: 'מוכן', failed: 'נכשל', canceled: 'בוטל' }
  const swap = swapDisplay(job)
  const shownPrompt = swapPrompt(job) || job.prompt
  const swapWindows = job.swap_options?.windows || 0
  const swapWindow = swapWindows > 1 ? `${Math.max(1, job.runtime?.swap?.window_now || 1)}/${swapWindows}` : ''
  // Context-Loop long take: the step counter restarts every part, so the card names the part and plays the saved ones
  const longTake = job.runtime?.long_take && job.runtime.long_take.parts > 1 ? job.runtime.long_take : undefined
  const longTakeSaved = Math.min(longTake?.parts || 0, longTake?.saved || 0)
  const longTakePart = longTake ? `${Math.min(longTake.parts, longTakeSaved + 1)}/${longTake.parts}` : ''
  const phaseLabels: Record<Phase, string> = { queued: 'ממתין', starting: 'מפעיל מנוע', sampling: 'יוצר פריימים', processing: 'מעבד וידאו', verifying: 'בודק וידאו', completed: 'מוכן', failed: 'נכשל', canceled: 'בוטל' }
  const active = ['starting', 'running', 'verifying'].includes(job.status)
  const engine = job.engine || (job.mode === 'reference' ? 'standard' : 'turbo')
  const steps = job.steps || (engine === 'turbo' || engine === 'fused_sla' ? 4 : engine === 'spectrum' ? 16 : 20)
  const width = job.width || 736
  const height = job.height || 416
  const megapixels = job.megapixels
  const [now, setNow] = useState(() => Date.now())
  const [promptExpanded, setPromptExpanded] = useState(false)
  const [promptCopied, setPromptCopied] = useState(false)
  const [advancedOpen, setAdvancedOpen] = useState(false)
  // The job list leaves out the full run details (issue #76); the panel loads them for this job when it opens
  const [runDetails, setRunDetails] = useState<RuntimeMetadata | null | undefined>(undefined)
  useEffect(() => {
    if (!advancedOpen || !job.runtime_details) return
    let alive = true
    fetch(`/api/jobs/${job.id}`, { cache: 'no-store' })
      .then(response => response.ok ? response.json() : null)
      .then(data => { if (alive) setRunDetails(data?.runtime ?? null) })
      .catch(() => { if (alive) setRunDetails(current => current ?? null) })
    return () => { alive = false }
  }, [advancedOpen, job.id, job.runtime_details, job.status, job.step])
  const panelRuntime: RuntimeMetadata | null | undefined = job.runtime_details ? runDetails : (job.runtime ?? null)
  const [openPart, setOpenPart] = useState<number | null>(null)
  const [assembling, setAssembling] = useState(false)
  const [assembleError, setAssembleError] = useState('')
  useEffect(() => {
    if (!active) return
    setNow(Date.now())
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [active])

  const phase = job.phase || job.status
  const hasStepProgress = phase === 'sampling' && (job.total_steps || 0) > 0
  const percent = Math.round(Math.max(0, Math.min(1, job.progress || 0)) * 100)
  const elapsedSeconds = job.started_at
    ? Math.max(0, (now - Date.parse(job.started_at)) / 1000)
    : undefined
  const share = async () => {
    if (!job.video_url) return
    const url = new URL(job.video_url, location.href).href
    if (navigator.share) await navigator.share({ title: 'H3 Video', url })
    else await copyTextToClipboard(url)
  }
  const copyPrompt = async () => {
    try {
      await copyTextToClipboard(shownPrompt)
      setPromptCopied(true)
      window.setTimeout(() => setPromptCopied(false), 1600)
    } catch {
      setPromptCopied(false)
    }
  }
  return <article className={`job-card ${job.status} ${selectedOrder ? 'result-selected' : ''} ${bulkSelected ? 'bulk-selected' : ''}`}>
    {bulkMode && onToggleBulk && <button type="button" className={`bulk-card-select ${bulkSelected ? 'active' : ''}`} onClick={onToggleBulk} aria-pressed={bulkSelected} aria-label={bulkSelected ? 'הסר מהבחירה' : 'בחר נכס'}><Check size={16} /></button>}
    {selectedOrder && <span className="selection-order">{selectedOrder}</span>}
    {job.video_url && <video src={job.video_url} controls preload="none" playsInline style={{ aspectRatio: `${width}/${height}` }} />}
    <div className="job-body">
      <div className="job-head"><span className="status"><i />{labels[job.status]}</span><span>{swap ? <bdi>{swap.kind}</bdi> : <>{job.duration} שנ׳ · {modeLabel(job.mode)}</>}</span></div>
      {(assignment || job.video_filename) && <div className="asset-location" dir="ltr"><Folder size={13}/><span>{assignment ? `${assignment.project_name}${assignment.folder_name ? ` / ${assignment.folder_name}` : ''}` : 'ComfyUI output'}</span><b>{assignment?.filename || job.video_filename}</b></div>}
      <div className={`prompt-card ${promptExpanded ? 'expanded' : ''}`}>{shownPrompt !== job.prompt && <p className="swap-prompt-label" dir="ltr">{job.prompt}</p>}<p dir="auto">{shownPrompt}</p></div>
      <div className="prompt-actions"><button type="button" onClick={() => setPromptExpanded(current => !current)}>{promptExpanded ? 'הסתר פרומפט' : 'הצג פרומפט מלא'}</button><button type="button" onClick={() => { void copyPrompt() }}><Copy size={14} /> {promptCopied ? 'הועתק' : 'העתק'}</button></div>
      {swap ? <div className="job-config" dir="ltr">{swap.tags.map(tag => <span key={tag}>{tag}</span>)}{swap.size && <span>{swap.size}</span>}<span className="job-seed">Seed {job.seed}</span></div>
      : engine === 'post' && job.mode === 'edit' ? <div className="job-config"><span>{modeLabel(job.mode)}</span><span dir="ltr">{job.post_options?.task_label}</span><span dir="ltr">{width}×{height}</span>{job.post_options && <span dir="ltr">{job.post_options.frames} frames · {job.post_options.seconds} s</span>}{job.post_options?.pad_frames ? <span>{job.post_options.pad_frames} פריימים אחרונים הוחזקו</span> : null}{job.post_options?.task === 'words' ? <><span dir="ltr">Singularity + People + Turbo v4 · int8 · Dual-Clock</span><span dir="ltr">strength {job.post_options.words?.strength} · line at {job.post_options.words?.line_start} s</span><span dir="ltr">“{job.post_options.words?.line}”</span></> : <span dir="ltr">Ref2VA · DMAD 4-step</span>}{job.seed && <span className="job-seed" dir="ltr">Seed {job.seed}</span>}</div>
      : engine === 'post' ? <div className="job-config"><span>{modeLabel(job.mode)}</span><span dir="ltr">{POST_METHOD_LABELS[job.workflow_variant || ''] || job.workflow_variant}</span>{job.post_options && <span dir="ltr">{job.post_options.source_width}×{job.post_options.source_height} → {width}×{height}</span>}{job.post_options && <span dir="ltr">{job.post_options.source_fps} → {job.post_options.fps} fps</span>}{job.post_options && <span dir="ltr">{job.post_options.out_frames ?? job.post_options.frames} frames</span>}{job.post_options?.detail_label && <span dir="ltr">{job.post_options.detail_label}</span>}{job.post_options?.trimmed_frames ? <span>{job.post_options.trimmed_frames} פריימים נחתכו בסוף</span> : null}{job.post_options?.cuts?.length ? <span dir="ltr">{postCutsLabel(job.post_options)}</span> : null}</div>
      : <div className="job-config">{engine !== 'singularity' && engine !== 'pika' && <span>{engine === 'ltx' && job.ltx_reference_model ? `LTX ${job.ltx_reference_model} · רפרנס` : engineLabel(engine)}</span>}{engine === 'ltx' && job.ltx_recipe === 'official' && <span className="job-loras" dir="ltr">Official ComfyUI template ({job.mode === 'frames' ? 'video_ltx2_5_flf2v' : 'video_ltx2_5_i2v'})</span>}{engine === 'ltx' && Boolean(job.ltx_sharp_decode) && <span>פענוח חד</span>}{engine === 'ltx' && Boolean(job.ltx_calm_sampler) && <span>סמפלר רגוע</span>}{engine === 'fused_sla' && <span>{fusedWorkflowLabel(job.workflow_variant)}</span>}{engine === 'pika' && pikaSetupParts(job).map(part => <span key={part} className="job-setup" dir="ltr">{part}</span>)}{engine === 'singularity' && <span className="job-setup job-tier" dir="ltr">{skinJobTag(job)}</span>}{engine === 'singularity' && skinSetupParts(job).map(part => <span key={part} className="job-setup" dir="ltr">{part}</span>)}{(engine === 'singularity' || engine === 'pika' || engine === 'ltx' || engine === 'omni') && <span className="job-inputs" dir="ltr">{job.mode} · {jobInputsLabel(job.source_assets)}</span>}{engine === 'turbo' && <span>{(job.turbo_profile || 'v1').toUpperCase()}</span>}{job.attention_mode && job.attention_mode !== 'standard' && <span dir="ltr">{attentionLabel(job.attention_mode)}</span>}<span>{engine === 'ltx' ? 'Gemma 12B' : encoderLabel(job.encoder || 'native')}</span>{engine !== 'singularity' && <span>{steps} סטפים</span>}<span>{width}×{height}</span>{megapixels !== undefined && <span>{megapixels.toFixed(2)} MP</span>}{job.seed && <span className="job-seed" dir="ltr">Seed {job.seed}</span>}{job.no_limits && <span dir="ltr">No limits</span>}</div>}
      {active && <div className="progress-shell">
        <div className={`progress ${hasStepProgress ? 'determinate' : 'indeterminate'}`} role="progressbar"
          aria-label="התקדמות יצירת הווידאו" aria-valuemin={hasStepProgress ? 0 : undefined}
          aria-valuemax={hasStepProgress ? 100 : undefined} aria-valuenow={hasStepProgress ? percent : undefined}>
          <span style={hasStepProgress ? { width: `${percent}%` } : undefined} />
        </div>
        <div className="progress-meta">
          {swap ? (phase === 'sampling' ? <span dir="ltr">{`Swapping${swapWindow ? ` · window ${swapWindow}` : ''}${hasStepProgress ? ` · step ${job.step || 0}/${job.total_steps}` : ''}`}</span>
            : <span>{phaseLabels[phase as Phase] || labels[job.status]}{swapWindow && active ? <bdi dir="ltr"> · window {swapWindow}</bdi> : ''}</span>)
          : <span>{phaseLabels[phase as Phase] || labels[job.status]}{longTakePart && phase === 'sampling' ? <> · חלק <bdi dir="ltr">{longTakePart}</bdi></> : ''}{hasStepProgress ? ` · ${percent}% · שלב ${job.step || 0}/${job.total_steps}` : ''}{job.runtime?.spill?.active ? <b className="job-spill"> · זולג ל־RAM (GPU מורעב)</b> : ''}</span>}
          <span>{elapsedSeconds !== undefined ? `עבר ${formatDuration(elapsedSeconds)}` : ''}{job.eta_seconds !== null && job.eta_seconds !== undefined ? ` · נשאר ~${formatDuration(job.eta_seconds)}` : ''}</span>
        </div>
      </div>}
      {longTake && longTakeSaved > 0 && <div className="long-take-parts" dir="ltr">
        <span>Parts</span>
        {Array.from({ length: longTakeSaved }, (_, index) => index + 1).map(part => <button type="button" key={part}
          className={openPart === part ? 'active' : ''} aria-pressed={openPart === part}
          onClick={() => setOpenPart(current => current === part ? null : part)}><Play size={11} /> {part}</button>)}
        {active && longTakeSaved < longTake.parts && <small>{longTakeSaved}/{longTake.parts} saved</small>}
        {/* Context-Loop's own assembly did not finish (power cut, cancel after the last part, refused checkpoint):
            join the saved parts so the card becomes a normal video with upscale / smoothing */}
        {!job.video_url && ['failed', 'canceled'].includes(job.status) && longTakeSaved === longTake.parts && <button type="button"
          className="long-take-assemble" disabled={assembling} onClick={async () => {
            setAssembling(true); setAssembleError('')
            try {
              const response = await fetch(`/api/jobs/${job.id}/assemble-parts`, { method: 'POST', headers: { 'X-CSRF-Token': csrf || '' } })
              if (!response.ok) setAssembleError((await response.json().catch(() => null))?.detail || `Error ${response.status}`)
            } catch { setAssembleError('No connection') } finally { setAssembling(false) }
          }}><Combine size={12} /> {assembling ? 'Joining…' : `Join all ${longTake.parts} parts`}</button>}
        {assembleError && <small className="long-take-assemble-error">{assembleError}</small>}
      </div>}
      {longTake && openPart && openPart <= longTakeSaved && <video key={openPart} className="long-take-part-video"
        src={`/api/jobs/${job.id}/parts/${openPart}`} controls autoPlay playsInline preload="metadata" />}
      {job.error && <div className="job-error">{job.error}</div>}
      <button className="advanced-log-toggle" type="button" onClick={() => setAdvancedOpen(current => !current)} aria-expanded={advancedOpen}><Terminal size={13} /> {advancedOpen ? 'הסתר פרטי ריצה' : 'פרטי ריצה מתקדמים'}</button>
      {advancedOpen && <div className="advanced-log" dir="ltr">
        {panelRuntime === undefined && <p>טוען פרטי ריצה…</p>}
        {panelRuntime === null && <p>אין נתוני runtime שמורים עבור עבודה זו.</p>}
        {panelRuntime && <>
          <div className="advanced-log-summary"><b>{panelRuntime.comfy?.version || 'ComfyUI לא ידוע'}</b><span>{panelRuntime.comfy?.pytorch || 'PyTorch לא ידוע'}</span><span>CUDA {panelRuntime.comfy?.cuda || 'לא ידוע'}</span><span>{panelRuntime.comfy?.commit?.commit?.slice(0, 12) || 'commit לא ידוע'}</span></div>
          <dl><dt>ComfyUI root</dt><dd>{panelRuntime.comfy?.root || '—'}</dd><dt>ComfyUI Python</dt><dd>{panelRuntime.comfy?.python || '—'}</dd><dt>Bridge Python</dt><dd>{panelRuntime.bridge?.python || '—'}</dd><dt>Command line</dt><dd>{panelRuntime.comfy?.command_line || '—'}</dd><dt>Workflow</dt><dd>{panelRuntime.workflow?.builder || '—'} · {panelRuntime.workflow?.node_count ?? '—'} nodes</dd><dt>Prompt ID</dt><dd>{panelRuntime.comfy?.prompt_id || '—'}</dd></dl>
          {panelRuntime.workflow?.nodes && <details open><summary>Nodes and values ({panelRuntime.workflow.nodes.length})</summary>{panelRuntime.workflow.nodes_note && <p className="node-note">{panelRuntime.workflow.nodes_note}</p>}<table className="node-values"><tbody>{panelRuntime.workflow.nodes.map(node => <tr key={node.id}><td>#{node.id}</td><td><b>{node.class_type}</b></td><td>{Object.entries(node.inputs).map(([key, value]) => <div key={key}><span>{key}</span> {nodeValueText(value)}</div>)}</td></tr>)}</tbody></table></details>}
          <details><summary>Full runtime JSON</summary><pre>{JSON.stringify(panelRuntime, null, 2)}</pre></details>
        </>}
      </div>}
      <div className="job-actions">
        {job.status === 'queued' && <><button onClick={onUp} disabled={index === 0}><ArrowUp size={17} /></button><button onClick={onDown} disabled={index === (total || 0) - 1}><ArrowDown size={17} /></button></>}
        {job.video_url && <><a href={job.video_url} download><Download size={17} /> הורדה</a><button onClick={share}><Link2 size={17} /> שיתוף</button></>}
        {job.status === 'completed' && <LastFrameControl sourceType="job" sourceId={job.id} csrf={csrf} videoUrl={job.video_url} />}
        {onPostProcess && <button className="post-button" onClick={() => onPostProcess('interpolate')}><Gauge size={15} /> החלקת תנועה</button>}
        {onPostProcess && <button className="post-button" onClick={() => onPostProcess('upscale')}><Sparkles size={15} /> הגדלה</button>}
        {onPostProcess && canAddH3Detail(job) && <button className="post-button" onClick={() => onPostProcess('detail')}><Sparkles size={15} /> פרטים H3</button>}
        {onSwap && <button className="post-button" onClick={onSwap}><Users size={15} /> החלפת דמות</button>}
        {onEdit && <button className="post-button" onClick={onEdit}><Wand2 size={15} /> עריכה</button>}
        {onSelect && <button className={`select-result ${selectedOrder ? 'active' : ''}`} onClick={onSelect}><Check size={16} /> {selectedOrder ? `נבחר ${selectedOrder}` : 'בחר לחיבור'}</button>}
        {onManage && <button onClick={onManage}><Folder size={16}/> ארגון</button>}
        {onUseSeed && job.seed && <button className="seed-button" onClick={onUseSeed}><Zap size={15} /> השתמש ב־Seed</button>}
        {onRerun && <button className="rerun-button" onClick={onRerun} disabled={rerunLoading}>{rerunLoading ? <LoaderCircle className="spin" size={15} /> : <RefreshCw size={15} />} {rerunLoading ? 'טוען…' : 'הרצה מחדש'}</button>}
        {onCancel && <button className="danger cancel-action" onClick={onCancel}>ביטול</button>}
        {onDelete && <button className="trash" onClick={onDelete} aria-label="מחיקה"><Trash2 size={17} /></button>}
        {job.metrics?.generation_seconds && <span className="elapsed">נוצר תוך {formatDuration(job.metrics.generation_seconds)}</span>}
      </div>
    </div>
  </article>
}

function SequenceCard({ sequence, assignment, csrf, selectedOrder, onSelect, onManage, onDelete, onCancel, bulkMode, bulkSelected, onToggleBulk }: { sequence: Sequence; assignment?: AssetAssignment; csrf?: string; selectedOrder?: number; onSelect?: () => void; onManage?: () => void; onDelete?: () => void; onCancel?: () => void; bulkMode?: boolean; bulkSelected?: boolean; onToggleBulk?: () => void }) {
  const labels: Record<Status, string> = { queued: 'ממתין', starting: 'מתחיל', running: 'יוצר רצף', verifying: 'מחבר וידאו', completed: 'מוכן', failed: 'נכשל', canceled: 'בוטל' }
  const active = ['starting', 'running', 'verifying'].includes(sequence.status)
  const percent = Math.round(Math.max(0, Math.min(1, sequence.progress || 0)) * 100)
  const width = sequence.width || 736
  const height = sequence.height || 416
  const share = async () => {
    if (!sequence.video_url) return
    const url = new URL(sequence.video_url, location.href).href
    if (navigator.share) await navigator.share({ title: 'H3 Long Video', url })
    else await copyTextToClipboard(url)
  }
  return <article className={`job-card sequence-card ${sequence.status} ${selectedOrder ? 'result-selected' : ''} ${bulkSelected ? 'bulk-selected' : ''}`}>
    {bulkMode && onToggleBulk && <button type="button" className={`bulk-card-select ${bulkSelected ? 'active' : ''}`} onClick={onToggleBulk} aria-pressed={bulkSelected} aria-label={bulkSelected ? 'הסר מהבחירה' : 'בחר נכס'}><Check size={16} /></button>}
    {selectedOrder && <span className="selection-order">{selectedOrder}</span>}
    {sequence.video_url && <video src={sequence.video_url} controls preload="none" playsInline style={{ aspectRatio: `${width}/${height}` }} />}
    <div className="job-body">
      <div className="job-head"><span className="status"><i />{labels[sequence.status]}</span><span>{sequence.kind === 'connected' ? 'רצף פרומפטים' : 'חיבור מההיסטוריה'}</span></div>
      {assignment && <div className="asset-location" dir="ltr"><Folder size={13}/><span>{assignment.project_name}{assignment.folder_name ? ` / ${assignment.folder_name}` : ''}</span><b>{assignment.filename}</b></div>}
      <div className="sequence-title"><Route size={17} /><p>{sequence.title}</p></div>
      <div className="job-config"><span>{sequence.total_items} קטעים</span>{sequence.engine && <span>{engineLabel(sequence.engine)}</span>}{sequence.encoder && <span>{encoderLabel(sequence.encoder)}</span>}{sequence.duration && <span>{sequence.duration} שנ׳ לשוט</span>}</div>
      {(active || sequence.status === 'queued') && <div className="progress-shell">
        <div className="progress determinate" role="progressbar" aria-label="התקדמות הרצף" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}><span style={{ width: `${percent}%` }} /></div>
        <div className="progress-meta"><span>{sequence.phase === 'assembling' ? 'מחבר את הקטעים' : sequence.current_item ? `שוט ${sequence.current_item}/${sequence.total_items}` : 'ממתין להתחלה'} · {percent}%</span>{sequence.eta_seconds !== null && sequence.eta_seconds !== undefined && <span>נשאר ~{formatDuration(sequence.eta_seconds)}</span>}</div>
      </div>}
      {sequence.error && <div className="job-error">{sequence.error}</div>}
      <div className="job-actions">
        {sequence.video_url && <><a href={sequence.video_url} download><Download size={17} /> הורדה</a><button onClick={share}><Link2 size={17} /> שיתוף</button></>}
        {sequence.status === 'completed' && <LastFrameControl sourceType="sequence" sourceId={sequence.id} csrf={csrf} videoUrl={sequence.video_url} />}
        {onSelect && <button className={`select-result ${selectedOrder ? 'active' : ''}`} onClick={onSelect}><Check size={16} /> {selectedOrder ? `נבחר ${selectedOrder}` : 'בחר לחיבור'}</button>}
        {onManage && <button onClick={onManage}><Folder size={16}/> ארגון</button>}
        {onCancel && <button className="danger cancel-action" onClick={onCancel}>ביטול</button>}
        {onDelete && <button className="trash" onClick={onDelete} aria-label="מחיקה"><Trash2 size={17} /></button>}
        {sequence.metrics?.assembly_seconds && <span className="elapsed">חובר תוך {formatDuration(sequence.metrics.assembly_seconds)}</span>}
      </div>
    </div>
  </article>
}

function formatDuration(totalSeconds: number) {
  const seconds = Math.max(0, Math.round(totalSeconds))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const remainder = seconds % 60
  if (hours) return `${hours}:${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
  return `${minutes}:${String(remainder).padStart(2, '0')}`
}

function formatClipTime(totalSeconds: number) {
  const value = Math.max(0, totalSeconds)
  const minutes = Math.floor(value / 60)
  const seconds = Math.floor(value % 60)
  const tenths = Math.floor((value - Math.floor(value)) * 10)
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}.${tenths}`
}

function modeLabel(mode: Mode) {
  if (mode === 'text') return 'טקסט'
  if (mode === 'frames') return 'I2V'
  if (mode === 'opening') return 'פריים פותח'
  if (mode === 'closing') return 'פריים סוגר'
  if (mode === 'lip_sync') return 'דיבוב'
  if (mode === 'interpolate') return 'החלקת תנועה'
  if (mode === 'upscale') return 'הגדלה'
  if (mode === 'edit') return 'עריכה'
  return 'רפרנס'
}

const ATTENTION_MODES_BY_ENGINE: Record<Engine, AttentionMode[]> = {
  turbo: ['standard', 'sage', 'sla', 'sage_sla', 'int8'],
  fused_sla: ['standard', 'sage'],
  standard: ['standard'],
  post: ['standard'],
  swap: ['standard'],
  spectrum: ['standard'],
  ltx: ['standard', 'int8'],
  singularity: ['sage', 'standard', 'int8'],
  pika: ['standard', 'sage', 'sla', 'sage_sla'],
  omni: ['standard'],
}

// Mirrors backend/generation.py INT8_ATTENTION_TESTED: int8 is offered only where the lab tested it.
const INT8_MODES_BY_ENGINE: Partial<Record<Engine, string[]>> = {
  turbo: ['opening', 'lip_sync', 'frames'],
  singularity: ['text', 'opening', 'closing', 'frames', 'reference', 'lip_sync'],   // user 2026-11-29: no int8 limit on Singularity
  ltx: ['lip_sync', 'opening', 'frames'],
}

// Mirrors backend/generation.py SKIN_* and PIKA_MODES; LTX_RECIPE_MODES mirrors the official templates in backend/config.py.
const PIKA_MODES: string[] = ['text', 'opening', 'frames', 'lip_sync', 'reference']
// Mirrors backend/generation.py PIKA_TURBO4_MODES and PIKA_TURBO4_MAX_DURATION (what the lab tested).
const PIKA_TURBO_MODES: string[] = ['opening', 'frames', 'lip_sync']
const PIKA_TURBO_MAX_SECONDS = 5
const LTX_RECIPE_MODES: string[] = ['opening', 'frames']
const SKIN_TIERS: SkinTier[] = ['skin_god', 'skin_balanced', 'skin_max', 'skin_app']
const SKIN_SIZES: Record<SkinMegapixels, Record<'9:16' | '16:9', [number, number]>> = {
  0.8: { '9:16': [672, 1184], '16:9': [1184, 672] },
  1: { '9:16': [768, 1344], '16:9': [1344, 768] },
  1.5: { '9:16': [928, 1632], '16:9': [1632, 928] },
}
const SKIN_DURATION: [number, number] = [2, 7]   // Pika, and the Singularity minimum
// Issue #97: the longest single Singularity job per size, as measured (long-take parts with the memory nodes).
const SKIN_MAX_SECONDS: Record<SkinMegapixels, number> = { 1.5: 7, 1: 10, 0.8: 15 }
const LONG_TAKE_PART_SECONDS: LongTakePartSeconds = 5
// Issue #88: the modes a long take runs in, and Context-Loop's Frame Index Switch limit (8 end images).
const LONG_TAKE_MODES: Mode[] = ['reference', 'text', 'opening', 'frames', 'lip_sync']
const LONG_TAKE_END_FRAMES_MAX = 8
// Mirrors backend long_take_frames / long_take_delivered_frames: frames of part 1, of later parts, and carried frames.
const LONG_TAKE_FIRST_FRAMES: Record<LongTakePartSeconds, number> = { 5: 124, 7: 175, 10: 243, 15: 362 }
const LONG_TAKE_LATER_FRAMES: Record<LongTakePartSeconds, Record<LongTakeContinuity, number>> = { 5: { visual: 141, hard: 158 }, 7: { visual: 175, hard: 175 }, 10: { visual: 260, hard: 260 }, 15: { visual: 362, hard: 362 } }
const LONG_TAKE_CARRIED: Record<LongTakeContinuity, number> = { visual: 22, hard: 39 }

const PART_CUT_LABEL: Record<PartCut, string> = { continue: 'המשך', cut: 'חיתוך', cutback: 'חזרה לרחב' }

// Mirrors backend long_take_wide: part 1 is wide, a cut leaves it, continue keeps it, a cut back returns.
function longTakeWide(cuts: PartCut[]): boolean {
  return cuts.reduce((wide, cut, index) => cut === 'cutback' ? true : cut === 'cut' && index > 0 ? false : wide, true)
}

function longTakeDeliveredSeconds(parts: number, continuity: LongTakeContinuity, seconds: LongTakePartSeconds, cuts: PartCut[] = []): number {
  // a cut part (issue #91) carries nothing, so it delivers a first part's full length
  let frames = LONG_TAKE_FIRST_FRAMES[seconds]
  for (let index = 1; index < parts; index++) frames += (cuts[index] ?? 'continue') === 'continue' ? LONG_TAKE_LATER_FRAMES[seconds][continuity] - LONG_TAKE_CARRIED[continuity] : LONG_TAKE_FIRST_FRAMES[seconds]
  return Math.round(frames / 24 * 1000) / 1000
}
// Frames each long-take part renders (backend LONG_TAKE_PART_FRAMES, later parts; Hard picture 5 s parts 158).
const LONG_TAKE_PART_FRAMES: Record<LongTakePartSeconds, number> = { 5: 141, 7: 175, 10: 260, 15: 362 }
// Issue #86: minutes per long-take part, from the measured runs (God, int8; small pictures where noted):
// 5 s 1 MP 2 parts 612 s (lab b08f8802); 5 s 1.5 MP 3 parts 29 min (lab 2026-11-20); 7 s 1 MP 4 parts 30.3 min
// (app test 13aa2cfa, small pictures); 7 s 1.5 MP 9 parts ~2.3 h (lab h60); 10 s 1 MP 3 parts 38 min (lab r10x3);
// 15 s 0.8 MP 2 parts 32 min (lab r15x2_08mp_v2, issue #95).
type SizeKey = '0.8' | '1' | '1.5'
const LONG_TAKE_PART_MINUTES: Record<LongTakePartSeconds, Partial<Record<SizeKey, number>>> = { 5: { '1': 5, '1.5': 10 }, 7: { '1': 7.5, '1.5': 15 }, 10: { '1': 13 }, 15: { '0.8': 16 } }
const sizeKey = (megapixels: number): SizeKey => megapixels < 0.9 ? '0.8' : megapixels > 1 ? '1.5' : '1'
// Issue #95: 15 s parts run at 0.8 MP with Hard picture, up to 6 parts (90 s).
const LONG_TAKE_15S_MAX_PARTS = 6

// Issue #88: the measured runs are int8. Standard attention ran 101.7 s/step against ~47 s with int8 (7 s parts at 1 MP,
// 2026-11-29, first + last test 0d8d4783, healthy 276 W); Sage is ~16 % slower than int8 (the app's attention note).
const LONG_TAKE_ATTENTION_FACTOR: Partial<Record<AttentionMode, number>> = { int8: 1, sage: 1.16, standard: 1.8 }

function longTakeMinutes(parts: number, seconds: LongTakePartSeconds, megapixels: number, attention: AttentionMode = 'int8'): number | null {
  const perPart = LONG_TAKE_PART_MINUTES[seconds][sizeKey(megapixels)]
  return perPart ? parts * perPart * (LONG_TAKE_ATTENTION_FACTOR[attention] ?? 1) : null
}

function formatMinutes(minutes: number): string {
  const rounded = Math.round(minutes)
  return rounded >= 60 ? `${Math.floor(rounded / 60)} h ${rounded % 60} min` : `${rounded} min`
}
// Mirrors backend/generation.py OMNI_SIZES and OMNI_DURATION_RANGE.
const OMNI_SIZES: Record<OmniMegapixels, Record<'9:16' | '16:9', [number, number]>> = {
  0.6: { '9:16': [576, 1024], '16:9': [1024, 576] },
  1: { '9:16': [768, 1344], '16:9': [1344, 768] },
  1.5: { '9:16': [928, 1632], '16:9': [1632, 928] },
}
const OMNI_DURATION: [number, number] = [2, 7]

function clampNumber(value: string, min: number, max: number, fallback: number) {
  const number = Number(value)
  return Number.isFinite(number) ? Math.max(min, Math.min(max, number)) : fallback
}

function isSkinTier(value: unknown): value is SkinTier {
  return value === 'skin_god' || value === 'skin_balanced' || value === 'skin_max' || value === 'skin_app'
}

// What a Singularity-engine job really ran, in plain words: model, speed (turbo) LoRA,
// realism LoRA, sampler. Mirrors skin_loras() and _skin_model() in backend/workflows.py.
function skinSetupParts(job: { workflow_variant?: string; mode?: string; skin_options_json?: string | null; steps?: number }): string[] {
  let options: Partial<SkinOptions> & { scheduler?: string } = {}
  try { options = JSON.parse(job.skin_options_json || '{}') || {} } catch { options = {} }
  const tier = job.workflow_variant || 'skin_god'
  const reference = job.mode === 'reference'
  const model = options.model === 'base' ? `Model: H3 ${reference ? 'Ref2VA' : 'FL2VA'} (no Singularity)`
    : options.model === 'prism' ? 'Model: PRISM (no LoRA, beta57)' : `Model: Singularity ${options.model === 'full' ? '34GB' : '21GB'}`
  const people = options.people_strength ?? 1
  if (tier === 'skin_app') {
    return [model, 'Speed LoRA: app Turbo v4', `Realism LoRA: ${people > 0 ? `People ${people}` : 'none'}`, `Sampler: app Turbo flow, ${job.steps ?? 8} steps`, 'Not Fused']
  }
  const tierSpeed: Record<string, string> = { skin_god: 'Turbo v4 (EMA-600)', skin_balanced: 'Ref2V 8-step', skin_max: 'Ref2V 8-step' }
  const speedNames: Record<string, string> = { ema600: 'Turbo v4 (EMA-600)', ref8: 'Ref2V 8-step', ref_v01: 'app Ref2VA turbo v0.1', pika: `Pika ${reference ? 'Ref2VA' : 'FL2VA'}` }
  const speedKey = options.speed_lora || 'tier'
  const speed = speedKey === 'none' ? '' : speedKey === 'tier' ? tierSpeed[tier] : speedNames[speedKey]
  const realism = tier !== 'skin_max' && people > 0 ? `People ${people}` : 'none'
  const shift = (options.shift_video ?? 12) !== 12 || (options.shift_audio ?? 3) !== 3 ? `, shift ${options.shift_video ?? 12}/${options.shift_audio ?? 3}` : ''
  const tail = options.tail_steps ? `, +${options.tail_steps} tail steps` : ''
  const sampler = options.flow === 'pika' ? `Sampler: Pika, ${job.steps ?? 6} steps`
    : `Sampler: T8 Dual-Clock ${options.scheduler || 'beta'}, ${job.steps ?? 8} steps${shift}${tail}`
  const roles = Array.isArray(options.ref_roles) ? options.ref_roles : []
  const cutList = Array.isArray(options.part_cuts) ? options.part_cuts : []
  const cuts = cutList.some(cut => cut !== 'continue') ? [`Cuts: ${cutList.map((cut, index) => cut === 'continue' ? '' : `part ${index + 1} ${cut === 'cutback' ? 'back to the wide' : 'cut'}`).filter(Boolean).join(', ')}`] : []
  const pictures = roles.some(role => role !== 'full') ? [`Pictures: ${roles.map((role, index) => `${index + 1} ${role}`).join(', ')}`] : []
  const longTake = (options.parts ?? 1) > 1 ? [`Long take: ${options.parts} × ${options.part_seconds ?? LONG_TAKE_PART_SECONDS} s (Context-Loop${options.continuity === 'hard' ? ', Hard picture' : ''}${(options.part_seconds ?? LONG_TAKE_PART_SECONDS) >= 7 ? ', memory nodes' : ''})`] : []
  return [model, `Speed LoRA: ${speed ? `${speed} ${options.speed_strength ?? 1}` : 'none'}`, `Realism LoRA: ${realism}`, sampler, ...longTake, ...cuts, ...pictures, 'Not Fused']
}

// Mirrors long_take_parts() in backend/workflows.py: '---' lines separate parts; without them, blank lines do.
function longTakePromptParts(prompt: string): string[] {
  const text = prompt.replace(/\r\n/g, '\n').trim()
  const lines = text.split('\n')
  if (lines.some(line => line.trim() === '---')) {
    const parts: string[] = []
    let current: string[] = []
    for (const line of lines) {
      if (line.trim() === '---') { parts.push(current.join('\n').trim()); current = [] } else current.push(line)
    }
    parts.push(current.join('\n').trim())
    return parts.filter(Boolean)
  }
  return text.split('\n\n').map(part => part.trim()).filter(Boolean)
}

function pikaSetupParts(job: { mode?: string; steps?: number; workflow_variant?: string }): string[] {
  if (job.workflow_variant === 'turbo4') return ['Model: H3 FL2VA', 'Speed LoRA: Pika Turbo 4-step FL2VA 1', `Sampler: T8 Dual-Clock simple, ${job.steps ?? 4} steps`]
  const base = job.mode === 'reference' ? 'Ref2VA' : 'FL2VA'
  return [`Model: H3 ${base}`, `Speed LoRA: Pika ${base} 1`, `Sampler: Pika, ${job.steps ?? 6} steps`]
}

function skinStackLabel(job: { workflow_variant?: string; mode?: string; skin_options_json?: string | null; steps?: number }): string {
  return skinSetupParts(job).join(' · ')
}

function nodeValueText(value: unknown): string {
  if (value && typeof value === 'object') return Object.entries(value as Record<string, unknown>).map(([key, entry]) => `${key}=${nodeValueText(entry)}`).join(', ')
  return String(value)
}


// Mirrors backend/generation.py LTX_REFERENCE_SIZE / LTX_REFERENCE_MAX_DURATION /
// LTX_OPTION_MODES: reference keeps only the lab-proven landscape 5 s recipe.
const LTX_REFERENCE_SIZE: [number, number] = [1536, 896]
const LTX_REFERENCE_MAX_SECONDS = 5
const LTX_OPTION_MODES: Mode[] = ['text', 'opening', 'closing', 'frames']
// Mirrors backend/generation.py LTX_SIZES: one full-resolution pass per aspect.
const LTX_SIZES: Record<LtxQuality, Record<Aspect, [number, number]>> = {
  balanced: { '9:16': [896, 1600], '16:9': [1600, 896], '1:1': [1216, 1216], '4:3': [1376, 1024], '3:4': [1024, 1376] },
  high: { '9:16': [1056, 1888], '16:9': [1888, 1056], '1:1': [1408, 1408], '4:3': [1632, 1216], '3:4': [1216, 1632] },
}

function ltxQualityForSize(width: number, height: number): LtxQuality {
  return Object.values(LTX_SIZES.high).some(([w, h]) => w === width && h === height) ? 'high' : 'balanced'
}

function isAttentionMode(value: unknown): value is AttentionMode {
  return value === 'standard' || value === 'sage' || value === 'sla' || value === 'sage_sla' || value === 'int8'
}

function attentionLabel(mode: AttentionMode | string) {
  if (mode === 'sage') return 'Sage'
  if (mode === 'sla') return 'Sparse'
  if (mode === 'sage_sla') return 'Sage + Sparse'
  if (mode === 'int8') return 'Int8'
  return 'רגיל'
}

function engineLabel(engine: Engine | string) {
  if (engine === 'post') return 'עיבוד וידאו'
  if (engine === 'ltx') return 'LTX 2.5'
  if (engine === 'turbo') return 'Turbo'
  if (engine === 'spectrum') return 'Spectrum'
  if (engine === 'fused_sla') return 'H3 Fused SLA'
  if (engine === 'singularity') return 'Singularity'
  if (engine === 'pika') return 'Pika'
  if (engine === 'omni') return 'Omni'
  return 'רגיל'
}

function encoderLabel(encoder: Encoder | string) {
  return encoder === 'clipproj' ? 'ClipProj 4B' : '32B מקורי'
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => undefined))
}
