import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, apiDelete, apiGet, apiPost, apiSend } from '../services/api'
import {
  ConsentNote,
  DELIVERY_OPTIONS,
  DirectPostOptions,
  optionsSummary,
} from '../components/agenda/DirectPostOptions'
import { BufferOptions, BufferPanel } from '../components/agenda/BufferPanel'
import { KwaiPanel, SharePanel } from '../components/agenda/KwaiParts'
import { YouTubeCard } from '../components/agenda/YouTubeCard'
import { YouTubePanel } from '../components/agenda/YouTubePanel'
import type {
  BufferView,
  Delivery,
  KwaiConfig,
  KwaiProfile,
  PostList,
  PostOptions,
  PublishingSettings,
  ScheduledPost,
  TikTokAccount,
  TikTokAccountSummary,
  TikTokCreator,
} from '../types/publishing'
import { PhonePublish } from '../components/PhonePublish'

const STATUS_CLS: Record<string, string> = {
  pending: 'bg-rose-500/15 text-rose-200 border-rose-400/50',
  scheduled: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  due: 'bg-amber-500/20 text-amber-200 border-amber-400/50',
  publishing: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
  sent: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
  published: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  failed: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  cancelled: 'bg-slate-700/40 text-slate-400 border-slate-600',
  queued: 'bg-emerald-500/15 text-emerald-200 border-emerald-500/40',
  phone: 'bg-fuchsia-500/15 text-fuchsia-200 border-fuchsia-400/40',
}

/** Baixar o MP4 (o endereço do Studio já traz "?download=true"). */
const mp4Url = (url: string) => `${url}${url.includes('?') ? '&' : '?'}kind=video`

const btn = 'rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-rose-400'

function PostCard({
  post,
  onChanged,
  connected,
  creator,
  accounts,
  alsoIn,
  kwaiProfiles,
  kwaiFree,
  youtubeFree,
}: {
  post: ScheduledPost
  onChanged: () => void
  connected: boolean
  creator: TikTokCreator | null
  accounts: TikTokAccountSummary[]
  /** Contas onde este corte ainda não está agendado (botão “Agendar também em…”). */
  alsoIn: TikTokAccountSummary[]
  kwaiProfiles: KwaiProfile[]
  /** Perfis do Kwai onde este vídeo ainda não está (botão “Também no Kwai”). */
  kwaiFree: KwaiProfile[]
  /** Dá para agendar este vídeo no YouTube (botão “Também no YouTube”)? */
  youtubeFree: boolean
}) {
  const isKwai = post.platform === 'kwai'
  const [sharing, setSharing] = useState(false)
  const [editing, setEditing] = useState(false)
  const [account, setAccount] = useState(post.account_id ?? '')
  const [delivery, setDelivery] = useState<Delivery>(post.delivery)
  const [options, setOptions] = useState<PostOptions>(post.post_options)
  const [caption, setCaption] = useState(post.caption)
  const [tags, setTags] = useState(post.hashtags.join(' '))
  const [when, setWhen] = useState(post.local_time)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState<string | null>(null)
  const open = ['scheduled', 'due', 'failed', 'queued'].includes(post.status)
  const pending = post.status === 'pending'
  // vai como post direto? Sem auditoria, o automático manda para a caixa de entrada (conta pública ok)
  const viaBuffer = post.send_via === 'buffer'
  const bufferFor = (d: Delivery) =>
    d === post.delivery ? viaBuffer : post.buffer_channel !== null && (d === 'auto' || d === 'buffer')
  const direct = (d: Delivery) =>
    !bufferFor(d) && creator !== null && (d === 'direct' || (d === 'auto' && creator.audited))
  const willDirect = direct(post.delivery)
  // A-2: aprovar um post direto exige escolher quem pode ver (regra do TikTok: sem valor padrão)
  const [approving, setApproving] = useState(false)
  const [approveOpts, setApproveOpts] = useState<PostOptions>({ ...post.post_options, privacy_level: undefined })

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await fn()
      setEditing(false)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível salvar.')
    } finally {
      setBusy(false)
    }
  }

  const save = () =>
    run(() =>
      apiSend('PATCH', `/publishing/posts/${post.id}`, {
        caption,
        hashtags: tags.split(/[\s,]+/).filter(Boolean),
        scheduled_at: when !== post.local_time || !['scheduled', 'pending'].includes(post.status) ? when : undefined,
        delivery: isKwai ? undefined : delivery,
        options: isKwai
          ? undefined
          : direct(delivery)
            ? options
            : bufferFor(delivery)
              ? {
                  ai_generated: options.ai_generated,
                  brand_organic: options.brand_organic,
                  brand_content: options.brand_content,
                }
              : undefined,
        account_id: account && account !== post.account_id ? account : undefined,
      }),
    )

  const copy = async (what: 'caption' | 'title' = 'caption') => {
    const text = what === 'title' ? (post.kwai_title ?? '') : isKwai ? (post.kwai_text ?? '') : post.full_caption
    await navigator.clipboard.writeText(text)
    setCopied(what)
    window.setTimeout(() => setCopied(null), 1500)
  }
  const youtubeButton = youtubeFree && (
    <button
      type="button"
      disabled={busy}
      title="Cria um post deste vídeo no YouTube Shorts, no próximo horário livre do canal"
      onClick={() => void run(() => apiPost(`/publishing/youtube/animations/${post.animation_id}`, {}))}
      className={`${btn} bg-slate-800 text-red-300 hover:bg-slate-700`}
    >
      + Também no YouTube
    </button>
  )
  const copyLabel = (what: 'caption' | 'title', label: string) => (copied === what ? '✓ Copiado' : label)

  return (
    <article
      className={`flex gap-4 rounded-xl border p-4 ${
        pending
          ? 'border-rose-400/50 bg-rose-500/5'
          : post.status === 'due'
          ? isKwai
            ? 'border-orange-400/60 bg-orange-500/5'
            : 'border-amber-400/60 bg-amber-500/5'
          : 'border-slate-800 bg-slate-900/40'
      }`}
    >
      <video
        src={post.video_url}
        poster={post.cover_url ?? undefined}
        controls
        preload={post.cover_url ? 'none' : 'metadata'}
        className="h-48 shrink-0 rounded-lg bg-black object-cover"
        style={{ width: '6.75rem' }}
        title={post.cover_url ? 'A capa abre o vídeo e aparece na grade do seu perfil' : undefined}
      />
      {(open || post.status === 'phone') && (
        <div className="hidden shrink-0 sm:block" title="Publicar este vídeo pelo celular">
          <PhonePublish
            compact
            kind={post.kind}
            id={(post.kind === 'studio' ? post.animation_id : post.clip_id) ?? ''}
          />
        </div>
      )}
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${STATUS_CLS[post.status] ?? ''}`}>
            {post.status === 'due' ? '🔔 ' : ''}
            {post.status_label}
          </span>
          <span className="text-sm font-semibold text-slate-100">{post.local_label}</span>
          <span className={`text-xs ${isKwai ? 'font-medium text-orange-300' : 'text-slate-500'}`}>
            {post.platform_label}
            {(isKwai || accounts.length > 1) && post.account_name && (
              <>
                {' '}
                · <b className="font-medium text-slate-300">{post.account_name}</b>
              </>
            )}
          </span>
        </div>
        <p className="truncate text-xs text-slate-400">
          <Link
            to={post.kind === 'studio' ? `/studio/${post.animation_id}` : `/cortes/${post.project_id}`}
            className="hover:text-slate-200 hover:underline"
          >
            {post.project_title}
          </Link>{' '}
          · {post.kind === 'studio' ? 'vídeo do Studio' : `corte #${post.clip_rank}`} ·{' '}
          {post.duration_seconds ? `${Math.round(post.duration_seconds)} s` : ''}
        </p>

        {editing ? (
          <div className="space-y-2 text-xs text-slate-400">
            <label className="block">
              Legenda
              <textarea
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
                rows={3}
                maxLength={2200}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
              />
            </label>
            <label className="block">
              Hashtags (separe por espaço)
              <input
                value={tags}
                onChange={(e) => setTags(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
              />
            </label>
            {isKwai && kwaiProfiles.length > 1 && (
              <label className="block">
                Perfil do Kwai
                <select
                  value={account}
                  onChange={(e) => setAccount(e.target.value)}
                  className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
                >
                  {kwaiProfiles.map((k) => (
                    <option key={k.id} value={k.id}>
                      {k.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {!isKwai && accounts.length > 1 && (
              <label className="block">
                Postar na conta
                <select
                  value={account}
                  onChange={(e) => setAccount(e.target.value)}
                  className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
                >
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.display_name ?? 'Conta do TikTok'}
                      {a.is_default ? ' (padrão)' : ''}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {!isKwai && !account.startsWith('buffer:') && (
            <label className="block">
              Como postar
              <select
                value={delivery}
                onChange={(e) => setDelivery(e.target.value as Delivery)}
                className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
              >
                {DELIVERY_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label} — {o.hint}
                  </option>
                ))}
              </select>
            </label>
            )}
            {!isKwai && direct(delivery) && creator && <DirectPostOptions creator={creator} options={options} onChange={setOptions} />}
            {!isKwai && bufferFor(delivery) && (
              <BufferOptions options={options} onChange={(patch) => setOptions({ ...options, ...patch })} />
            )}
            {!isKwai && delivery === 'buffer' && !bufferFor(delivery) && (
              <p className="text-amber-300">O Buffer ainda não está pronto para esta conta: veja o painel do Buffer acima.</p>
            )}
            {!isKwai && delivery === 'direct' && !creator && (
              <p className="text-amber-300">Post direto ainda não liberado na conta: veja o aviso no painel do TikTok acima.</p>
            )}
            <label className="block">
              Data e hora
              <input
                type="datetime-local"
                value={when}
                onChange={(e) => setWhen(e.target.value)}
                className="mt-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
              />
            </label>
            <div className="flex gap-2">
              <button type="button" disabled={busy} onClick={() => void save()} className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}>
                Salvar
              </button>
              <button type="button" onClick={() => setEditing(false)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
                Desistir
              </button>
            </div>
          </div>
        ) : (
          <>
            {isKwai && post.kwai_title && (
              <p className="text-sm font-semibold text-slate-100">
                <span className="mr-1 text-xs font-normal text-slate-500">Título:</span>
                {post.kwai_title}
              </p>
            )}
            <p className="text-sm whitespace-pre-wrap text-slate-200">
              {(isKwai ? post.kwai_text : post.full_caption) || <em className="text-slate-500">(sem legenda)</em>}
            </p>
          </>
        )}

        {!editing && open && connected && !isKwai && (
          <div className="space-y-1 text-xs text-slate-400">
            <p>
              {viaBuffer
                ? `📤 ${post.status === 'queued' ? 'O Buffer publica' : 'Vai pelo Buffer'} em ${post.buffer_channel ?? 'seu perfil'}, público`
                : willDirect
                  ? '📤 Post direto'
                  : '📥 Rascunho no app'}
              {viaBuffer && post.post_options.ai_generated && ' · com o aviso “feito com IA”'}
              {willDirect && <> · {optionsSummary(post.post_options, creator)}</>}
            </p>
            {(willDirect || viaBuffer) && <ConsentNote brand={Boolean(post.post_options.brand_content)} />}
          </div>
        )}
        {post.status === 'sent' && post.mode === 'direct' && (
          <p className="rounded-lg bg-violet-500/10 px-3 py-2 text-xs text-violet-200">
            Vídeo enviado. O TikTok está processando; em alguns minutos ele aparece no seu perfil.
          </p>
        )}
        {post.status === 'published' && post.post_url && (
          <a href={post.post_url} target="_blank" rel="noreferrer" className="text-xs text-emerald-300 underline">
            Ver o post no TikTok
          </a>
        )}
        {post.status === 'sent' && post.mode !== 'direct' && (
          <p className="rounded-lg bg-violet-500/10 px-3 py-2 text-xs text-violet-200">
            O vídeo chegou na caixa de entrada do seu TikTok. Abra a notificação no app, cole a legenda (botão
            abaixo), escolha “Todos” em quem pode ver e publique.
          </p>
        )}
        {post.status === 'phone' && (
          <div className="space-y-2 rounded-lg bg-fuchsia-500/10 px-3 py-2 text-xs text-fuchsia-100">
            <p>
              📱 Você abriu este vídeo no celular para publicar em <b>{post.account_name ?? post.platform_label}</b>. Ele
              saiu da fila. Publicou?
            </p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/phone/confirm`, {}))}
                className={`${btn} bg-emerald-600 text-white hover:bg-emerald-500`}
              >
                ✓ Sim, publiquei
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/phone/undo`, {}))}
                className={`${btn} bg-slate-800 hover:bg-slate-700`}
              >
                Não, voltar para a agenda
              </button>
            </div>
          </div>
        )}
        {post.last_error && (
          <p className={`text-xs ${['scheduled', 'pending', 'queued'].includes(post.status) ? 'text-amber-300' : 'text-rose-300'}`}>
            {post.last_error}
          </p>
        )}
        {error && (
          <p role="alert" className="text-xs text-rose-300">
            {error}
          </p>
        )}

        {!editing && pending && viaBuffer && (
          <div className="space-y-1">
            <p className="text-xs text-emerald-200">
              Ao aprovar, este vídeo sai <b>público</b> em <b>{post.buffer_channel}</b> no horário acima, pelo Buffer
              {post.post_options.ai_generated ? ', com o aviso “feito com IA”' : ''}. Comentários, dueto e costura seguem o
              padrão do seu perfil.
            </p>
            <ConsentNote brand={Boolean(post.post_options.brand_content)} />
          </div>
        )}
        {pending && !isKwai && !viaBuffer && !willDirect && connected && (
          <p className="text-[11px] text-slate-500">
            Aprovado, vai para a caixa de entrada do TikTok (rascunho) e você termina por lá. Para sair publicado
            sozinho, conecte o Buffer acima.
          </p>
        )}
        {!editing && pending && approving && creator && (
          <div className="space-y-2">
            <DirectPostOptions creator={creator} options={approveOpts} onChange={setApproveOpts} />
            <div className="flex gap-2">
              <button
                type="button"
                disabled={busy || (creator.audited && !approveOpts.privacy_level)}
                onClick={() =>
                  void run(() =>
                    apiPost(`/publishing/posts/${post.id}/approve`, {
                      // sem auditoria o TikTok só aceita “Só eu” (a lista aparece travada nessa opção)
                      options: creator.audited ? approveOpts : { ...approveOpts, privacy_level: 'SELF_ONLY' },
                    }),
                  ).then(() =>
                    setApproving(false),
                  )
                }
                className={`${btn} bg-emerald-600 text-white hover:bg-emerald-500`}
              >
                ✓ Confirmar e aprovar
              </button>
              <button type="button" onClick={() => setApproving(false)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
                Voltar
              </button>
            </div>
          </div>
        )}
        {!editing && pending && !approving && (
          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="button"
              disabled={busy || approving}
              onClick={() =>
                !isKwai && willDirect && creator
                  ? setApproving(true)
                  : void run(() => apiPost(`/publishing/posts/${post.id}/approve`, {}))
              }
              className={`${btn} bg-emerald-600 text-white hover:bg-emerald-500`}
            >
              ✓ Aprovar
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                if (window.confirm('Recusar este vídeo? Ele sai da agenda de todas as contas do TikTok e do Kwai.'))
                  void run(() => apiPost(`/publishing/posts/${post.id}/reject`, {}))
              }}
              className={`${btn} bg-slate-800 text-rose-300 hover:bg-slate-700`}
            >
              ✕ Recusar
            </button>
            <button type="button" onClick={() => setEditing(true)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
              ✎ Editar antes de aprovar
            </button>
            {youtubeButton}
          </div>
        )}
        {!editing && !pending && (
          <div className="flex flex-wrap gap-2 pt-1">
            {post.status === 'due' && isKwai && (
              <>
                <button type="button" onClick={() => void copy('title')} className={`${btn} bg-orange-500 text-slate-900 hover:bg-orange-400`}>
                  {copyLabel('title', 'Copiar título')}
                </button>
                <button type="button" onClick={() => void copy()} className={`${btn} bg-orange-500 text-slate-900 hover:bg-orange-400`}>
                  {copyLabel('caption', 'Copiar legenda')}
                </button>
                <a href={mp4Url(post.download_url)} className={`${btn} bg-orange-500 text-slate-900 hover:bg-orange-400`}>
                  Baixar MP4
                </a>
              </>
            )}
            {post.status === 'due' && !isKwai && (
              <>
                <button type="button" onClick={() => void copy()} className={`${btn} bg-amber-500 text-slate-900 hover:bg-amber-400`}>
                  {copyLabel('caption', 'Copiar legenda')}
                </button>
                <a href={mp4Url(post.download_url)} className={`${btn} bg-amber-500 text-slate-900 hover:bg-amber-400`}>
                  Baixar MP4
                </a>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/published`, {}))}
                  className={`${btn} bg-emerald-600 text-white hover:bg-emerald-500`}
                >
                  ✓ Já postei
                </button>
              </>
            )}
            {isKwai && open && (
              <button type="button" onClick={() => setSharing((v) => !v)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
                {sharing ? 'Fechar celular' : '📱 Abrir no celular'}
              </button>
            )}
            {isKwai && post.status === 'due' && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/published`, {}))}
                className={`${btn} bg-emerald-600 text-white hover:bg-emerald-500`}
              >
                ✓ Já publiquei no Kwai
              </button>
            )}
            {connected && open && !isKwai && (
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  if (viaBuffer && !window.confirm(`Publicar agora, público, em ${post.buffer_channel ?? 'seu perfil'}?`)) return
                  void run(() => apiPost(`/publishing/posts/${post.id}/send`, {}))
                }}
                className={`${btn} bg-violet-600 text-white hover:bg-violet-500`}
              >
                {willDirect || viaBuffer ? '↑ Postar agora no TikTok' : '↑ Enviar agora ao TikTok'}
              </button>
            )}
            {post.status === 'sent' && post.mode !== 'direct' && (
              <>
                <button type="button" onClick={() => void copy()} className={`${btn} bg-violet-500 text-white hover:bg-violet-400`}>
                  {copyLabel('caption', 'Copiar legenda')}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/published`, {}))}
                  className={`${btn} bg-emerald-600 text-white hover:bg-emerald-500`}
                >
                  ✓ Já publiquei
                </button>
              </>
            )}
            {post.status !== 'due' && open && (
              <button type="button" onClick={() => void copy()} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
                {copyLabel('caption', 'Copiar legenda')}
              </button>
            )}
            {open && (
              <button type="button" onClick={() => setEditing(true)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
                ✎ Editar / opções
              </button>
            )}
            {open &&
              alsoIn.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  disabled={busy}
                  title="Cria outro post deste corte nessa conta, num horário livre diferente"
                  onClick={() =>
                    void run(() =>
                      post.kind === 'studio'
                        ? apiPost(`/publishing/animations/${post.animation_id}`, { account_id: a.id })
                        : apiPost('/publishing/posts', { clip_id: post.clip_id, account_id: a.id }),
                    )
                  }
                  className={`${btn} bg-slate-800 hover:bg-slate-700`}
                >
                  + Agendar também em {a.display_name ?? 'outra conta'}
                </button>
              ))}
            {open &&
              !isKwai &&
              kwaiFree.map((k) => (
                <button
                  key={k.id}
                  type="button"
                  disabled={busy}
                  title="Cria o mesmo post no Kwai, no mesmo horário (você posta pelo app do Kwai)"
                  onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/kwai`, { profile_id: k.id }))}
                  className={`${btn} bg-slate-800 text-orange-300 hover:bg-slate-700`}
                >
                  + Também no Kwai{kwaiProfiles.length > 1 ? ` (${k.name})` : ''}
                </button>
              ))}
            {youtubeButton}
            {open && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/cancel`, {}))}
                className={`${btn} bg-slate-800 text-rose-300 hover:bg-slate-700`}
              >
                Tirar da agenda
              </button>
            )}
            {!open && !['publishing', 'sent', 'phone'].includes(post.status) && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => apiDelete(`/publishing/posts/${post.id}`))}
                className={`${btn} bg-slate-800 text-slate-400 hover:bg-slate-700`}
              >
                Apagar do histórico
              </button>
            )}
          </div>
        )}
        {sharing && <SharePanel postId={post.id} />}
      </div>
    </article>
  )
}

function SettingsPanel({ accounts, onSaved }: { accounts: TikTokAccountSummary[]; onSaved: () => void }) {
  const [s, setS] = useState<PublishingSettings | null>(null)
  const [text, setText] = useState<Record<string, string>>({})
  const [tags, setTags] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiGet<PublishingSettings>('/publishing/settings')
      .then((res) => {
        setS(res)
        setText(Object.fromEntries(Object.entries(res.windows).map(([k, v]) => [k, v.join(', ')])))
        setTags(res.default_hashtags.join(' '))
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : 'Não foi possível carregar.'))
  }, [])

  if (!s) return error ? <p className="text-sm text-rose-300">{error}</p> : null

  const save = async () => {
    setError(null)
    setMsg(null)
    try {
      const windows = Object.fromEntries(
        Object.entries(text).map(([k, v]) => [k, v.split(/[\s,;]+/).filter(Boolean)]),
      )
      await apiSend('PUT', '/publishing/settings', {
        timezone: s.timezone,
        windows,
        max_per_day: s.max_per_day,
        min_gap_minutes: s.min_gap_minutes,
        default_hashtags: tags.split(/[\s,]+/).filter(Boolean),
        post_defaults: s.post_defaults,
        auto_schedule: s.auto_schedule,
        auto_accounts: s.auto_accounts,
        require_approval: s.require_approval ?? true,
      })
      setMsg('Horários salvos. Valem para os próximos agendamentos.')
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível salvar.')
    }
  }

  // sem escolha, o automático agenda só na conta padrão
  const chosen = accounts.filter((a) => s.auto_accounts.includes(a.id)).map((a) => a.id)
  const autoIds = chosen.length > 0 ? chosen : accounts.filter((a) => a.is_default).map((a) => a.id)

  const input = 'mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100'
  return (
    <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-xs text-slate-400">
      <p>
        Horários de referência para o público brasileiro no TikTok (fuso: Brasília). Ajuste à vontade; na próxima etapa o
        app aprende com os resultados dos seus próprios posts.
      </p>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {s.weekdays.map((day, i) => (
          <label key={day}>
            {day}
            <input
              value={text[String(i)] ?? ''}
              onChange={(e) => setText({ ...text, [String(i)]: e.target.value })}
              placeholder="ex.: 12:00, 18:30"
              className={input}
            />
          </label>
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <label>
          Máximo de posts por dia
          <input
            type="number"
            min={1}
            max={10}
            value={s.max_per_day}
            onChange={(e) => setS({ ...s, max_per_day: Number(e.target.value) })}
            className={input}
          />
        </label>
        <label>
          Intervalo mínimo entre posts (min)
          <input
            type="number"
            min={0}
            max={720}
            step={15}
            value={s.min_gap_minutes}
            onChange={(e) => setS({ ...s, min_gap_minutes: Number(e.target.value) })}
            className={input}
          />
        </label>
        <label>
          Hashtags fixas
          <input value={tags} onChange={(e) => setTags(e.target.value)} className={input} />
        </label>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label>
          Como postar (padrão dos novos posts)
          <select
            value={s.post_defaults.delivery}
            onChange={(e) => setS({ ...s, post_defaults: { ...s.post_defaults, delivery: e.target.value as Delivery } })}
            className={input}
          >
            {DELIVERY_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label} — {o.hint}
              </option>
            ))}
          </select>
        </label>
        <fieldset className="flex flex-wrap items-end gap-x-4 gap-y-1 pb-1.5">
          <legend className="mb-1">Interações liberadas no post direto</legend>
          {(
            [
              ['allow_comment', 'Comentários'],
              ['allow_duet', 'Dueto'],
              ['allow_stitch', 'Costura'],
            ] as const
          ).map(([k, label]) => (
            <label key={k} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={s.post_defaults[k]}
                onChange={(e) => setS({ ...s, post_defaults: { ...s.post_defaults, [k]: e.target.checked } })}
                className="accent-rose-600"
              />
              {label}
            </label>
          ))}
        </fieldset>
      </div>
      <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <legend className="mb-1">Agendar sozinho quando o vídeo fica pronto (precisa do TikTok conectado)</legend>
        {(
          [
            ['clips', 'Cortes'],
            ['studio', 'Vídeos do Studio IA'],
          ] as const
        ).map(([k, label]) => (
          <label key={k} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={s.auto_schedule?.[k] ?? true}
              onChange={(e) =>
                setS({
                  ...s,
                  auto_schedule: { ...(s.auto_schedule ?? { clips: true, studio: true }), [k]: e.target.checked },
                })
              }
              className="accent-rose-600"
            />
            {label}
          </label>
        ))}
      </fieldset>
      {accounts.length > 1 && (
        <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <legend className="mb-1">Em quais contas (o mesmo vídeo sai em horários diferentes)</legend>
          {accounts.map((a) => (
            <label key={a.id} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={autoIds.includes(a.id)}
                disabled={autoIds.length === 1 && autoIds[0] === a.id}
                onChange={(e) =>
                  setS({
                    ...s,
                    auto_accounts: e.target.checked ? [...autoIds, a.id] : autoIds.filter((id) => id !== a.id),
                  })
                }
                className="accent-rose-600"
              />
              {a.display_name ?? 'Conta do TikTok'}
            </label>
          ))}
        </fieldset>
      )}
      <label className="flex items-start gap-2">
        <input
          type="checkbox"
          checked={s.require_approval ?? true}
          onChange={(e) => setS({ ...s, require_approval: e.target.checked })}
          className="mt-0.5 accent-rose-600"
        />
        <span>
          Pedir minha aprovação antes de postar o que foi agendado sozinho
          <span className="block text-slate-500">
            Desligado, os vídeos prontos saem no horário sem passar por você. Pelo Buffer a aprovação é sempre pedida.
          </span>
        </span>
      </label>
      <div className="flex items-center gap-3">
        <button type="button" onClick={() => void save()} className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}>
          Salvar horários
        </button>
        {msg && <span className="text-emerald-300">{msg}</span>}
        {error && (
          <span role="alert" className="text-rose-300">
            {error}
          </span>
        )}
      </div>
    </div>
  )
}

function TikTokPanel({
  onChanged,
  onAccounts,
  viaBuffer,
}: {
  onChanged: () => void
  onAccounts: (a: TikTokAccountSummary[]) => void
  viaBuffer: boolean
}) {
  const [acc, setAcc] = useState<TikTokAccount | null>(null)
  const [error, setError] = useState<string | null>(null)
  // login em andamento na outra aba: guarda como estava, para saber quando terminou
  const [waiting, setWaiting] = useState<string | null>(null)

  const snapshot = (res: TikTokAccount) =>
    res.accounts.map((a) => `${a.id}:${a.missing_scopes.join(',')}:${a.connected_at}`).join('|')

  const load = useCallback(
    () =>
      apiGet<TikTokAccount>('/publishing/tiktok')
        .then((res) => {
          setAcc(res)
          onAccounts(res.accounts)
          return res
        })
        .catch((err: unknown) => {
          setError(err instanceof ApiError ? err.message : 'Não foi possível ver a conta do TikTok.')
          return null
        }),
    [onAccounts],
  )

  useEffect(() => {
    void load()
  }, [load])

  // Enquanto o login acontece na outra aba, confere a cada 3 s se uma conta entrou ou foi renovada.
  useEffect(() => {
    if (waiting === null) return
    const timer = window.setInterval(() => {
      void load().then((res) => {
        if (res && snapshot(res) !== waiting) {
          setWaiting(null)
          onChanged()
        }
      })
    }, 3000)
    return () => window.clearInterval(timer)
  }, [waiting, load, onChanged])

  const connect = async (add: boolean) => {
    setError(null)
    try {
      const { url } = await apiPost<{ url: string }>(`/publishing/tiktok/connect${add ? '?add=true' : ''}`, {})
      window.open(url, '_blank', 'noopener')
      setWaiting(acc ? snapshot(acc) : '')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível iniciar o login.')
    }
  }

  const act = async (path: string, confirmText?: string) => {
    if (confirmText && !window.confirm(confirmText)) return
    setError(null)
    try {
      const res = await apiPost<TikTokAccount>(path, {})
      setAcc(res)
      onAccounts(res.accounts)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível salvar.')
    }
  }

  if (!acc) return error ? <p className="text-sm text-rose-300">{error}</p> : null

  if (acc.accounts.length > 0) {
    const many = acc.accounts.length > 1
    return (
      <div className="space-y-2 rounded-xl border border-emerald-500/30 bg-emerald-500/5 px-4 py-3 text-sm">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-emerald-300">● TikTok conectado {many ? `(${acc.accounts.length} contas)` : ''}</span>
          <span className="text-xs text-slate-400">
            {viaBuffer
              ? 'Os vídeos aprovados saem pelo Buffer. Esta conexão fica de reserva, para enviar rascunhos.'
              : acc.mode === 'direct'
              ? acc.audited
                ? 'Na hora marcada o vídeo é publicado direto no perfil, com a legenda.'
                : 'Na hora marcada o vídeo chega na caixa de entrada do seu app TikTok: toque em Publicar e escolha “Todos”. A conta pode ser pública. Para sair publicado sozinho, conecte o Buffer abaixo.'
              : 'Na hora marcada o vídeo chega como rascunho no TikTok; você cola a legenda e publica.'}
          </span>
          <button
            type="button"
            onClick={() => void connect(true)}
            className={`${btn} ml-auto bg-rose-600 text-white hover:bg-rose-500`}
            title="O TikTok vai perguntar qual conta usar: entre com a outra conta"
          >
            + Adicionar conta
          </button>
        </div>
        <ul className="divide-y divide-emerald-500/10">
          {acc.accounts.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-3 py-2">
              {a.avatar_url ? (
                <img src={a.avatar_url} alt="" className="h-8 w-8 rounded-full" referrerPolicy="no-referrer" />
              ) : (
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-800 text-xs">♪</span>
              )}
              <span className="font-medium text-slate-100">{a.display_name ?? 'Conta do TikTok'}</span>
              {many &&
                (a.is_default ? (
                  <span className="rounded-full border border-emerald-500/40 px-2 py-0.5 text-[11px] text-emerald-300">
                    padrão
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => void act(`/publishing/tiktok/accounts/${encodeURIComponent(a.id)}/default`)}
                    className={`${btn} bg-slate-800 text-slate-300 hover:bg-slate-700`}
                  >
                    Tornar padrão
                  </button>
                ))}
              <span className="text-xs text-slate-400">{a.mode === 'direct' && !viaBuffer ? '📤 post direto' : '📥 rascunho'}</span>
              {a.last_error && <span className="text-xs text-rose-300">{a.last_error}</span>}
              {a.missing_scopes.includes('video.publish') && (
                <button type="button" onClick={() => void connect(true)} className={`${btn} bg-amber-500 text-slate-900 hover:bg-amber-400`}>
                  Reconectar (liberar post direto)
                </button>
              )}
              <button
                type="button"
                onClick={() =>
                  void act(
                    `/publishing/tiktok/disconnect?account=${encodeURIComponent(a.id)}`,
                    `Desconectar ${a.display_name ?? 'esta conta'}? Os posts agendados nela ficam esperando você escolher outra conta.`,
                  )
                }
                className={`${btn} ml-auto bg-slate-800 text-slate-300 hover:bg-slate-700`}
              >
                Desconectar
              </button>
            </li>
          ))}
        </ul>
        {many && (
          <p className="text-[11px] text-slate-500">
            Novos posts vão para a conta padrão. Em cada post dá para trocar a conta (✎ Editar) ou agendar o mesmo corte
            também em outra conta; cada conta tem a própria fila de horários.
          </p>
        )}
        {waiting !== null && (
          <p className="text-xs text-sky-300">
            Aguardando você autorizar na aba do TikTok… Para adicionar outra conta, troque de conta na tela de login do
            TikTok.
          </p>
        )}
        {error && (
          <p role="alert" className="text-xs text-rose-300">
            {error}
          </p>
        )}
      </div>
    )
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs text-slate-400">
      <p className="text-sm font-medium text-slate-100">Conectar o TikTok (post automático)</p>
      {!acc.configured ? (
        <p className="text-amber-300">Faltam as chaves do app no arquivo .env (TIKTOK_CLIENT_KEY e TIKTOK_CLIENT_SECRET).</p>
      ) : (
        <>
          <p>
            Antes do primeiro login, confira no portal developers.tiktok.com (no seu app): plataforma <b>Desktop</b>,
            produtos <b>Login Kit</b> e <b>Content Posting API</b> (com <b>Direct Post</b> ligado), escopos{' '}
            <b>user.info.basic</b>, <b>video.upload</b> e <b>video.publish</b>, e este endereço de retorno no Login Kit:
          </p>
          <code className="block rounded bg-slate-950 px-2 py-1 text-slate-200 select-all">{acc.redirect_uri}</code>
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => void connect(false)} className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}>
              Conectar minha conta do TikTok
            </button>
            {waiting !== null && <span className="text-sky-300">Aguardando você autorizar na aba do TikTok…</span>}
          </div>
        </>
      )}
      {error && (
        <p role="alert" className="text-rose-300">
          {error}
        </p>
      )}
    </div>
  )
}

export function AgendaPage() {
  const [data, setData] = useState<PostList | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [showDone, setShowDone] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const [key, setKey] = useState(0)
  const [logins, setAccounts] = useState<TikTokAccountSummary[]>([])
  const [bufferOnly, setBufferOnly] = useState<BufferView['own_accounts']>([])
  // contas com login do TikTok + canais que publicam só pelo Buffer
  const accounts: TikTokAccountSummary[] = [
    ...logins,
    ...bufferOnly.map((a) => ({
      id: a.id,
      display_name: a.name,
      avatar_url: null,
      connected_at: null,
      is_default: false,
      mode: 'buffer',
      missing_scopes: [],
      last_error: null,
    })),
  ]
  const [creators, setCreators] = useState<Record<string, TikTokCreator>>({})
  const [kwaiCfg, setKwaiCfg] = useState<KwaiConfig | null>(null)
  const onKwai = useCallback((cfg: KwaiConfig) => {
    setKwaiCfg(cfg)
    setKey((k) => k + 1)
  }, [])
  const reload = useCallback(() => setKey((k) => k + 1), [])
  const [youtubeOn, setYoutubeOn] = useState(false)
  const onYouTube = useCallback((connected: boolean) => {
    setYoutubeOn(connected)
    setKey((k) => k + 1)
  }, [])
  const [bufferOn, setBufferOn] = useState(false)
  const onBuffer = useCallback((v: BufferView) => {
    setBufferOn(v.active)
    setBufferOnly(v.own_accounts)
    setKey((k) => k + 1)
  }, [])
  // post sem conta escolhida = conta padrão
  const creatorOf = (p: ScheduledPost): TikTokCreator | null =>
    creators[p.account_id ?? accounts.find((a) => a.is_default)?.id ?? ''] ?? null

  // Opções de cada conta para o post direto (só existem com o Direct Post liberado na conta)
  const directIds = accounts.filter((a) => a.mode === 'direct').map((a) => a.id).join(',')
  useEffect(() => {
    const ids = directIds ? directIds.split(',') : []
    void Promise.all(
      ids.map((id) =>
        apiGet<TikTokCreator>(`/publishing/tiktok/creator?account=${encodeURIComponent(id)}`)
          .then((c) => [id, c] as const)
          .catch(() => null),
      ),
    ).then((pairs) => setCreators(Object.fromEntries(pairs.filter((x) => x !== null))))
  }, [directIds, key])

  useEffect(() => {
    const ctrl = new AbortController()
    const load = () =>
      apiGet<PostList>(`/publishing/posts?include_done=${showDone}`, ctrl.signal)
        .then((res) => {
          setData(res)
          setError(null)
        })
        .catch((err: unknown) => {
          if (err instanceof DOMException && err.name === 'AbortError') return
          setError(err instanceof ApiError ? err.message : 'Não foi possível carregar a agenda.')
        })
    void load()
    const timer = window.setInterval(() => void load(), 30_000)
    return () => {
      ctrl.abort()
      window.clearInterval(timer)
    }
  }, [showDone, key])

  const due = data?.items.filter((p) => p.status === 'due') ?? []
  // A aprovação vale para o vídeo todo: mostra o post do TikTok; o gêmeo do Kwai vai junto.
  const pendingPosts = data?.items.filter((p) => p.status === 'pending' && p.platform !== 'kwai') ?? []
  const pendingKwai = (p: ScheduledPost) =>
    (data?.items ?? []).filter(
      (x) =>
        p.platform === 'tiktok' &&
        x.status === 'pending' &&
        x.platform === 'kwai' &&
        (p.kind === 'studio' ? x.animation_id === p.animation_id : x.clip_id === p.clip_id),
    ).length
  // o mesmo vídeo esperando em outras contas do TikTok: um “Aprovar” vale para todas
  const pendingTwins = (p: ScheduledPost) =>
    pendingPosts.filter(
      (x) => x.id !== p.id && x.platform === 'tiktok' && p.platform === 'tiktok' && (p.kind === 'studio' ? x.animation_id === p.animation_id : x.clip_id === p.clip_id),
    )
  const [approving, setApproving] = useState(false)
  const [bulkPrivacy, setBulkPrivacy] = useState('')
  // depois da auditoria, os posts aprovados saem públicos direto: a privacidade é escolhida aqui
  const bulkCreator =
    pendingPosts.filter((p) => p.platform === 'tiktok').map(creatorOf).find((c) => c?.audited) ?? null
  const approveAll = async () => {
    setApproving(true)
    try {
      await apiPost('/publishing/posts/approve', {
        ids: pendingPosts.map((p) => p.id),
        options: bulkCreator ? { privacy_level: bulkPrivacy } : undefined,
      })
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível aprovar.')
    } finally {
      setApproving(false)
    }
  }
  const card = (p: ScheduledPost) => {
    if (p.platform === 'youtube')
      return <YouTubeCard key={`${p.id}-${p.status}-${p.local_time}`} post={p} onChanged={reload} />
    const taken = new Set(
      (data?.items ?? [])
        .filter(
          (x) =>
            (p.kind === 'studio' ? x.animation_id === p.animation_id : x.clip_id === p.clip_id) &&
            ['pending', 'scheduled', 'due', 'publishing', 'phone', 'queued'].includes(x.status),
        )
        .map((x) => x.account_id),
    )
    const profiles = kwaiCfg?.profiles ?? []
    return (
      <PostCard
        key={`${p.id}-${p.status}-${p.local_time}-${p.account_id}`}
        post={p}
        onChanged={reload}
        connected={(data?.connected ?? false) && !p.account_missing}
        creator={creatorOf(p)}
        accounts={accounts}
        alsoIn={accounts.length > 1 && p.platform !== 'kwai' ? accounts.filter((a) => !taken.has(a.id)) : []}
        kwaiProfiles={profiles}
        kwaiFree={p.platform === 'kwai' ? [] : profiles.filter((k) => !taken.has(k.id))}
        youtubeFree={
          youtubeOn &&
          p.platform === 'tiktok' &&
          p.kind === 'studio' &&
          p.status !== 'cancelled' &&
          !(data?.items ?? []).some((x) => x.platform === 'youtube' && x.animation_id === p.animation_id && x.status !== 'cancelled')
        }
      />
    )
  }
  const rest = data?.items.filter((p) => p.status !== 'due' && p.status !== 'pending') ?? []

  return (
    <section className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Agenda: TikTok, Kwai e YouTube</h1>
          <p className="mt-1 text-sm text-slate-400">
            Vídeos agendados nos horários de maior engajamento.{' '}
            {bufferOn
              ? 'No TikTok, o que você aprova sai sozinho pelo Buffer;'
              : 'Na hora marcada o AutoClips envia ao TikTok (deixe o app aberto) e,'}{' '}
            no YouTube, o canal publica sozinho no horário; no Kwai, o app avisa com <strong className="text-orange-300">“Hora de postar no Kwai”</strong> e tudo
            pronto. Se algo não puder ir sozinho, aparece <strong className="text-amber-300">“Hora de postar”</strong>.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => setShowSettings((v) => !v)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
            {showSettings ? 'Fechar horários' : '⚙ Horários'}
          </button>
          <label className="flex items-center gap-2 text-xs text-slate-400">
            <input type="checkbox" checked={showDone} onChange={(e) => setShowDone(e.target.checked)} className="accent-rose-600" />
            Mostrar concluídos
          </label>
        </div>
      </div>

      <TikTokPanel onChanged={reload} onAccounts={setAccounts} viaBuffer={bufferOn} />
      <BufferPanel onChanged={onBuffer} />
      <KwaiPanel onChanged={onKwai} />
      <YouTubePanel onChanged={onYouTube} />

      {showSettings && <SettingsPanel accounts={accounts} onSaved={reload} />}
      {error && (
        <p role="alert" className="text-sm text-rose-300">
          {error}
        </p>
      )}

      {pendingPosts.length > 0 && (
        <div className="space-y-3" aria-labelledby="aprovar-titulo">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="aprovar-titulo" className="text-lg font-semibold text-rose-200">
              Aguardando sua aprovação ({pendingPosts.length})
            </h2>
            {pendingPosts.length > 1 && (
              <div className="flex items-center gap-2">
                {bulkCreator && (
                  <select
                    value={bulkPrivacy}
                    onChange={(e) => setBulkPrivacy(e.target.value)}
                    aria-label="Quem pode ver os vídeos aprovados"
                    className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs"
                  >
                    <option value="">Quem pode ver…</option>
                    {bulkCreator.privacy_options.map((o) => (
                      <option key={o} value={o}>
                        {bulkCreator.privacy_labels[o] ?? o}
                      </option>
                    ))}
                  </select>
                )}
                <button
                  type="button"
                  disabled={approving || (!!bulkCreator && !bulkPrivacy)}
                  onClick={() => void approveAll()}
                  className={`${btn} bg-emerald-600 text-white hover:bg-emerald-500`}
                >
                  ✓ Aprovar todos
                </button>
              </div>
            )}
          </div>
          <p className="text-xs text-slate-400">
            Nada é postado sem o seu “Aprovar”. Aprovado, o vídeo sai sozinho no horário marcado (no Kwai você recebe o
            aviso para publicar). Se o horário passar enquanto espera, ele vai para o próximo horário livre.
          </p>
          {pendingPosts.map((p) => (
            <div key={p.id} className="space-y-1">
              {card(p)}
              {pendingTwins(p).length > 0 && (
                <p className="pl-1 text-xs text-sky-300">
                  Aprovar ou recusar vale também para{' '}
                  {pendingTwins(p)
                    .map((x) => x.account_name ?? 'a outra conta')
                    .join(', ')}
                  . Para tirar só de uma conta, aprove e use “Tirar da agenda” nela.
                </p>
              )}
              {pendingKwai(p) > 0 && <p className="pl-1 text-xs text-orange-300">+ Kwai no mesmo horário</p>}
            </div>
          ))}
        </div>
      )}

      {due.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-lg font-semibold text-amber-300">🔔 Hora de postar ({due.length})</h2>
          {due.map(card)}
        </div>
      )}

      <div className="space-y-3">
        <h2 className="text-lg font-semibold">Próximos posts</h2>
        {data && rest.length === 0 && (
          <p className="text-sm text-slate-400">
            Nada agendado. Abra um projeto no <Link to="/cortes" className="text-rose-300 hover:underline">Motor de Cortes</Link>{' '}
            e use “Agendar no TikTok”.
            {data.next_slots.length > 0 && (
              <> Próximos horários livres: {data.next_slots.map((s) => new Date(s).toLocaleString('pt-BR', { weekday: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' })).join(' · ')}.</>
            )}
          </p>
        )}
        {rest.map(card)}
      </div>
    </section>
  )
}
