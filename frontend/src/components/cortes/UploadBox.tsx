import { useRef, useState } from 'react'
import { formatBytes } from '../../lib/format'
import { ApiError, uploadFile } from '../../services/api'
import type { JobView } from '../../types/projects'

const ACCEPT = '.mp4,.m4v,.mov,.mkv,.webm,video/mp4,video/quicktime,video/x-matroska,video/webm'
const EXTENSIONS = ['.mp4', '.m4v', '.mov', '.mkv', '.webm']

interface Props {
  maxSizeMb: number
  // Devolve o projeto que receberá o arquivo (cria um novo ou usa o atual).
  resolveProject: (file: File) => Promise<string>
  onUploaded: (projectId: string) => void
  submitLabel?: string
}

export function RightsCheckbox({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-start gap-2 text-sm text-slate-300">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 h-4 w-4 accent-rose-500"
      />
      <span>
        Confirmo que tenho os direitos ou a autorização necessária para usar e editar este vídeo. Conseguir baixar
        um vídeo não significa ter permissão para usá-lo.
      </span>
    </label>
  )
}

export function UploadBox({ maxSizeMb, resolveProject, onUploaded, submitLabel = 'Enviar e preparar vídeo' }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [rights, setRights] = useState(false)
  const [progress, setProgress] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const ctrl = useRef<AbortController | null>(null)

  const pick = (f: File | undefined) => {
    setError(null)
    if (!f) return
    const ext = f.name.slice(f.name.lastIndexOf('.')).toLowerCase()
    if (!EXTENSIONS.includes(ext)) {
      setError('Formato não aceito. Use MP4, MOV, MKV ou WebM.')
      return
    }
    if (f.size > maxSizeMb * 1024 * 1024) {
      setError(`O arquivo passa de ${maxSizeMb} MB.`)
      return
    }
    setFile(f)
  }

  const submit = async () => {
    if (!file || !rights) return
    setError(null)
    setProgress(0)
    ctrl.current = new AbortController()
    try {
      const projectId = await resolveProject(file)
      const params = new URLSearchParams({ filename: file.name, rights_confirmed: 'true' })
      await uploadFile<JobView>(`/projects/${projectId}/upload?${params}`, file, setProgress, ctrl.current.signal)
      onUploaded(projectId)
    } catch (err) {
      setProgress(null)
      if (err instanceof DOMException && err.name === 'AbortError') {
        setError('Envio cancelado.')
        return
      }
      setError(err instanceof ApiError ? err.message : 'Falha no envio do arquivo.')
    }
  }

  const uploading = progress !== null

  return (
    <div className="space-y-4">
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          pick(e.dataTransfer.files[0])
        }}
        className={`rounded-xl border-2 border-dashed p-6 text-center transition-colors ${
          dragging ? 'border-rose-400 bg-rose-500/5' : 'border-slate-700 bg-slate-900/40'
        }`}
      >
        <input
          ref={input}
          type="file"
          accept={ACCEPT}
          className="sr-only"
          id="video-file"
          onChange={(e) => pick(e.target.files?.[0])}
          disabled={uploading}
        />
        {file ? (
          <div>
            <p className="font-medium break-all text-slate-100">{file.name}</p>
            <p className="text-sm text-slate-400">{formatBytes(file.size)}</p>
            {!uploading && (
              <button
                type="button"
                onClick={() => input.current?.click()}
                className="mt-2 text-sm text-rose-300 hover:text-rose-200"
              >
                Trocar arquivo
              </button>
            )}
          </div>
        ) : (
          <div>
            <p className="text-slate-200">Arraste o vídeo aqui ou</p>
            <label
              htmlFor="video-file"
              className="mt-2 inline-block cursor-pointer rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium hover:bg-slate-700"
            >
              Escolher arquivo
            </label>
            <p className="mt-2 text-xs text-slate-500">MP4, MOV, MKV ou WebM · até {maxSizeMb} MB</p>
          </div>
        )}
      </div>

      <RightsCheckbox checked={rights} onChange={setRights} />

      {uploading && (
        <div>
          <div className="flex justify-between text-xs text-slate-400">
            <span>Enviando…</span>
            <span className="tabular-nums">{progress.toLocaleString('pt-BR')}%</span>
          </div>
          <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-800" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
            <div className="h-full bg-rose-500 transition-[width]" style={{ width: `${progress}%` }} />
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="text-sm text-rose-300">
          {error}
        </p>
      )}

      <div className="flex gap-2">
        <button
          type="button"
          disabled={!file || !rights || uploading}
          onClick={() => void submit()}
          className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-rose-300"
        >
          {submitLabel}
        </button>
        {uploading && (
          <button
            type="button"
            onClick={() => ctrl.current?.abort()}
            className="rounded-lg px-3 py-2 text-sm text-slate-400 hover:text-white"
          >
            Cancelar envio
          </button>
        )}
      </div>
    </div>
  )
}
