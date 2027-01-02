import { useCallback, useEffect, useState } from 'react'
import { ApiError, apiGet, apiPost, apiSend } from '../../services/api'
import type { YouTubeSettings, YouTubeView } from '../../types/publishing'

const btn = 'rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-rose-400'
const link = 'underline hover:text-slate-200'
const code = 'rounded bg-slate-950 px-1 text-slate-200'

const PRIVACY: Record<string, string> = { unlisted: 'não listado', public: 'público', private: 'privado' }

interface StudioVideo {
  id: string
  title: string
  has_video: boolean
}

const DAYS = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']

/** Horários do YouTube, separados dos do TikTok. */
function Hours() {
  const [max, setMax] = useState(1)
  const [text, setText] = useState<Record<string, string> | null>(null)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    apiGet<YouTubeSettings>('/publishing/youtube/settings')
      .then((s) => {
        setMax(s.max_per_day)
        setText(Object.fromEntries(Object.entries(s.windows).map(([k, v]) => [k, v.join(', ')])))
      })
      .catch(() => undefined)
  }, [])

  if (!text) return null
  const save = async () => {
    try {
      await apiSend('PUT', '/publishing/youtube/settings', {
        windows: Object.fromEntries(Object.entries(text).map(([k, v]) => [k, v.split(/[\s,;]+/).filter(Boolean)])),
        max_per_day: max,
      })
      setMsg({ ok: true, text: 'Salvo. Vale para os próximos agendamentos.' })
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiError ? err.message : 'Não foi possível salvar.' })
    }
  }
  const input = 'mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100'
  return (
    <details className="text-xs text-slate-400">
      <summary className="cursor-pointer hover:text-slate-200">Horários do YouTube</summary>
      <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {DAYS.map((day, i) => (
          <label key={day}>
            {day}
            <input
              value={text[String(i)] ?? ''}
              onChange={(e) => setText({ ...text, [String(i)]: e.target.value })}
              placeholder="ex.: 12:00, 19:00"
              className={input}
            />
          </label>
        ))}
        <label>
          Máximo por dia
          <input type="number" min={1} max={10} value={max} onChange={(e) => setMax(Number(e.target.value))} className={input} />
        </label>
      </div>
      <div className="mt-2 flex items-center gap-3">
        <button type="button" onClick={() => void save()} className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}>
          Salvar horários
        </button>
        {msg && (
          <span role={msg.ok ? 'status' : 'alert'} className={msg.ok ? 'text-emerald-300' : 'text-rose-300'}>
            {msg.text}
          </span>
        )}
      </div>
    </details>
  )
}

/** YouTube Shorts: conecta o canal, guarda os horários e envia um vídeo de teste não listado. */
export function YouTubePanel({ onChanged }: { onChanged: (connected: boolean) => void }) {
  const [view, setView] = useState<YouTubeView | null>(null)
  const [videos, setVideos] = useState<StudioVideo[]>([])
  const [chosen, setChosen] = useState('')
  const [waiting, setWaiting] = useState<string | null>(null)
  const [busy, setBusy] = useState<'send' | 'check' | 'other' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(
    () =>
      apiGet<YouTubeView>('/publishing/youtube')
        .then((res) => {
          setView(res)
          return res
        })
        .catch(() => null),
    [],
  )

  useEffect(() => {
    void load()
  }, [load])

  const connected = view?.connected ?? false
  const channelId = view?.channel?.id
  useEffect(() => {
    onChanged(connected)
  }, [connected, channelId, onChanged])
  useEffect(() => {
    if (!connected) return
    apiGet<{ items: StudioVideo[] }>('/animations?page_size=100')
      .then((res) => setVideos(res.items.filter((v) => v.has_video)))
      .catch(() => undefined)
  }, [connected])

  // Enquanto o login acontece na outra aba, confere a cada 3 s se o canal entrou.
  useEffect(() => {
    if (waiting === null) return
    const timer = window.setInterval(() => {
      void load().then((res) => {
        if (res?.connected && (res.connected_at ?? '') !== waiting) setWaiting(null)
      })
    }, 3000)
    return () => window.clearInterval(timer)
  }, [waiting, load])

  const run = async (kind: 'send' | 'check' | 'other', fn: () => Promise<void>) => {
    setBusy(kind)
    setError(null)
    try {
      await fn()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível falar com o YouTube.')
    } finally {
      setBusy(null)
    }
  }
  const connect = () =>
    run('other', async () => {
      const { url } = await apiPost<{ url: string }>('/publishing/youtube/connect', {})
      window.open(url, '_blank', 'noopener')
      setWaiting(view?.connected_at ?? '')
    })
  const post = (kind: 'send' | 'check' | 'other', path: string, body: object = {}) =>
    run(kind, async () => setView(await apiPost<YouTubeView>(path, body)))

  if (!view) return null
  const alert = error ?? view.last_error
  const notes = (
    <>
      {waiting !== null && <p className="text-xs text-sky-300">Aguardando você autorizar na aba do Google…</p>}
      {alert && (
        <p role="alert" className="text-xs text-rose-300">
          {alert}
        </p>
      )}
    </>
  )

  if (!view.connected) {
    return (
      <details open={Boolean(alert) || waiting !== null} className="rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3 text-xs text-slate-400">
        <summary className="cursor-pointer text-sm font-medium text-slate-100">Conectar o YouTube Shorts (grátis)</summary>
        <div className="mt-3 space-y-3">
          {!view.configured && (
            <ol className="list-decimal space-y-1 pl-5">
              <li>
                No{' '}
                <a href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noreferrer" className={link}>
                  Google Cloud
                </a>
                , escolha o projeto da sua chave do YouTube e confira se a <b>YouTube Data API v3</b> está ativada.
              </li>
              <li>
                Em{' '}
                <a href="https://console.cloud.google.com/auth/overview" target="_blank" rel="noreferrer" className={link}>
                  Google Auth Platform
                </a>
                , preencha o nome do app e o seu e-mail, com público <b>Externo</b>.
              </li>
              <li>
                Em{' '}
                <a href="https://console.cloud.google.com/auth/audience" target="_blank" rel="noreferrer" className={link}>
                  Público-alvo
                </a>
                , clique em <b>Publicar app</b>. Sem isso, o login vence a cada 7 dias.
              </li>
              <li>
                Em{' '}
                <a href="https://console.cloud.google.com/auth/clients" target="_blank" rel="noreferrer" className={link}>
                  Clientes
                </a>
                , crie um cliente do tipo <b>App para computador</b>.
              </li>
              <li>
                Cole o ID e a chave secreta no arquivo <b>.env</b> do projeto, nas linhas{' '}
                <code className={code}>YOUTUBE_CLIENT_ID=</code> e <code className={code}>YOUTUBE_CLIENT_SECRET=</code>, e salve.
              </li>
            </ol>
          )}
          <p>
            No login, escolha o canal. O Google vai avisar que o app não foi verificado, porque ele é só seu: clique em{' '}
            <b>Avançado</b> e depois em <b>Acessar</b>.
          </p>
          <button type="button" disabled={busy !== null} onClick={() => void connect()} className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}>
            Conectar meu canal
          </button>
          {notes}
        </div>
      </details>
    )
  }

  const test = view.test
  return (
    <div className="space-y-3 rounded-xl border border-emerald-500/30 bg-emerald-500/5 px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-emerald-300">● YouTube conectado</span>
        {view.channel?.avatar_url && (
          <img src={view.channel.avatar_url} alt="" className="h-8 w-8 rounded-full" referrerPolicy="no-referrer" />
        )}
        <span className="font-medium text-slate-100">{view.channel?.title ?? 'Meu canal'}</span>
        {view.channel?.handle && <span className="text-xs text-slate-400">{view.channel.handle}</span>}
        <div className="ml-auto flex gap-2">
          <button type="button" disabled={busy !== null} onClick={() => void connect()} className={`${btn} bg-slate-800 text-slate-300 hover:bg-slate-700`}>
            Trocar canal
          </button>
          <button
            type="button"
            disabled={busy !== null}
            onClick={() => {
              if (window.confirm('Desconectar o canal do YouTube?')) void post('other', '/publishing/youtube/disconnect')
            }}
            className={`${btn} bg-slate-800 text-slate-300 hover:bg-slate-700`}
          >
            Desconectar
          </button>
        </div>
      </div>

      <p className="text-xs text-slate-400">
        Na Agenda, abra um vídeo do Studio e escolha “YouTube Shorts”. Aprovado, ele vai para o canal como privado e o YouTube publica
        no horário, mesmo com o PC desligado.
      </p>
      <Hours />
      <details className="text-xs text-slate-400">
        <summary className="mb-2 cursor-pointer hover:text-slate-200">Vídeo de teste</summary>
      {test ? (
        <div className="space-y-1 text-xs text-slate-400">
          <p>
            Teste:{' '}
            <a href={test.url} target="_blank" rel="noreferrer" className={`${link} text-slate-200`}>
              {test.title}
            </a>
            {test.privacy && <> · {PRIVACY[test.privacy] ?? test.privacy}</>}
            {test.upload_status === 'processed' && ' · processado'}
            {test.upload_status === 'uploaded' && ' · o YouTube ainda está processando'}
          </p>
          {test.problem && <p className="text-amber-300">{test.problem}</p>}
          <button
            type="button"
            disabled={busy !== null}
            onClick={() => void post('check', '/publishing/youtube/test/check')}
            className={`${btn} bg-slate-800 text-slate-300 hover:bg-slate-700`}
          >
            {busy === 'check' ? 'Conferindo…' : 'Conferir no YouTube'}
          </button>
        </div>
      ) : (
        <div className="flex flex-wrap items-end gap-2">
          <label className="min-w-0 flex-1 text-xs text-slate-400">
            Vídeo de teste (não listado: só quem tem o link vê)
            <select
              value={chosen}
              disabled={busy !== null}
              onChange={(e) => setChosen(e.target.value)}
              className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
            >
              <option value="">Escolha um vídeo do Studio…</option>
              {videos.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.title}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            disabled={busy !== null || !chosen}
            onClick={() => void post('send', '/publishing/youtube/test', { animation_id: chosen })}
            className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}
          >
            {busy === 'send' ? 'Enviando…' : 'Enviar teste'}
          </button>
        </div>
      )}
      </details>
      {notes}
    </div>
  )
}
