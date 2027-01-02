import { useState } from 'react'
import { ApiError, apiDelete, apiPost, apiSend } from '../../services/api'
import type {
  Delivery,
  KwaiProfile,
  PostOptions,
  ScheduledPost,
  TikTokAccountSummary,
  TikTokCreator,
} from '../../types/publishing'
import { BufferOptions } from './BufferPanel'
import { ConsentNote, DELIVERY_OPTIONS, DirectPostOptions, optionsSummary } from './DirectPostOptions'
import { btn } from './ui'

/** Baixar o MP4 (o endereço do Studio já traz "?download=true"). */
const mp4Url = (url: string) => `${url}${url.includes('?') ? '&' : '?'}kind=video`

/** Um post do TikTok ou do Kwai dentro do painel do vídeo: textos, opções e ações. */
export function PostCard({
  post,
  onChanged,
  connected,
  creator,
  accounts,
  kwaiProfiles,
  note,
}: {
  post: ScheduledPost
  onChanged: () => void
  connected: boolean
  creator: TikTokCreator | null
  accounts: TikTokAccountSummary[]
  kwaiProfiles: KwaiProfile[]
  /** Aviso ao lado do “Aprovar” (ex.: vale também para as outras contas). */
  note?: string | null
}) {
  const isKwai = post.platform === 'kwai'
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
  const copyLabel = (what: 'caption' | 'title', label: string) => (copied === what ? 'Copiado' : label)

  return (
    <div className="space-y-3">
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
              <p className="text-amber-300">O Buffer ainda não está pronto para esta conta: veja o Buffer em “Contas e horários”.</p>
            )}
            {!isKwai && delivery === 'direct' && !creator && (
              <p className="text-amber-300">Post direto ainda não liberado na conta: veja o TikTok em “Contas e horários”.</p>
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
                ? `${post.status === 'queued' ? 'O Buffer publica' : 'Vai pelo Buffer'} em ${post.buffer_channel ?? 'seu perfil'}, público`
                : willDirect
                  ? 'Post direto'
                  : 'Rascunho no app'}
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
              Você abriu este vídeo no celular para publicar em <b>{post.account_name ?? post.platform_label}</b>. Ele
              saiu da fila. Publicou?
            </p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/phone/confirm`, {}))}
                className={`${btn} bg-emerald-400 text-slate-950 hover:bg-emerald-300`}
              >
                Sim, publiquei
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
            sozinho, conecte o Buffer em “Contas e horários”.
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
                className={`${btn} bg-emerald-400 text-slate-950 hover:bg-emerald-300`}
              >
                Confirmar e aprovar
              </button>
              <button type="button" onClick={() => setApproving(false)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
                Voltar
              </button>
            </div>
          </div>
        )}
        {!editing && pending && note && <p className="text-xs text-slate-400">{note}</p>}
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
              className={`${btn} bg-emerald-400 text-slate-950 hover:bg-emerald-300`}
            >
              Aprovar
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                if (window.confirm('Recusar? Saem da agenda os posts deste vídeo no TikTok e no Kwai que ainda esperam aprovação.'))
                  void run(() => apiPost(`/publishing/posts/${post.id}/reject`, {}))
              }}
              className={`${btn} bg-slate-800 text-rose-300 hover:bg-slate-700`}
            >
              Recusar
            </button>
            <button type="button" onClick={() => setEditing(true)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
              Editar antes de aprovar
            </button>
          </div>
        )}
        {!editing && !pending && (
          <div className="flex flex-wrap gap-2 pt-1">
            {post.status === 'due' && isKwai && (
              <>
                <button type="button" onClick={() => void copy('title')} className={`${btn} bg-slate-800 text-slate-100 hover:bg-slate-700`}>
                  {copyLabel('title', 'Copiar título')}
                </button>
                <button type="button" onClick={() => void copy()} className={`${btn} bg-slate-800 text-slate-100 hover:bg-slate-700`}>
                  {copyLabel('caption', 'Copiar legenda')}
                </button>
                <a href={mp4Url(post.download_url)} className={`${btn} bg-slate-800 text-slate-100 hover:bg-slate-700`}>
                  Baixar MP4
                </a>
              </>
            )}
            {post.status === 'due' && !isKwai && (
              <>
                <button type="button" onClick={() => void copy()} className={`${btn} bg-slate-800 text-slate-100 hover:bg-slate-700`}>
                  {copyLabel('caption', 'Copiar legenda')}
                </button>
                <a href={mp4Url(post.download_url)} className={`${btn} bg-slate-800 text-slate-100 hover:bg-slate-700`}>
                  Baixar MP4
                </a>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/published`, {}))}
                  className={`${btn} bg-emerald-400 text-slate-950 hover:bg-emerald-300`}
                >
                  Já postei
                </button>
              </>
            )}
            {isKwai && post.status === 'due' && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/published`, {}))}
                className={`${btn} bg-emerald-400 text-slate-950 hover:bg-emerald-300`}
              >
                Já publiquei no Kwai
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
                className={`${btn} bg-slate-800 text-slate-100 hover:bg-slate-700`}
              >
                {willDirect || viaBuffer ? 'Postar agora no TikTok' : 'Enviar agora ao TikTok'}
              </button>
            )}
            {post.status === 'sent' && post.mode !== 'direct' && (
              <>
                <button type="button" onClick={() => void copy()} className={`${btn} bg-slate-800 text-slate-100 hover:bg-slate-700`}>
                  {copyLabel('caption', 'Copiar legenda')}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(() => apiPost(`/publishing/posts/${post.id}/published`, {}))}
                  className={`${btn} bg-emerald-400 text-slate-950 hover:bg-emerald-300`}
                >
                  Já publiquei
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
                Editar / opções
              </button>
            )}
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
    </div>
  )
}
