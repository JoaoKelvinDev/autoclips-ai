# Auditoria do TikTok: liberar posts públicos

Enquanto o app não passa pela auditoria do TikTok, todo post direto feito pela API sai como **"Só eu"**
(privado). Este guia junta o que o TikTok costuma pedir e o que o AutoClips já cumpre. As regras podem
mudar: confira sempre no portal (developers.tiktok.com → seu app → Content Posting API).

## 1. O que o app precisa ter antes de pedir

| Item | Situação |
|---|---|
| Login Kit + Content Posting API (Direct Post) com `video.publish` | ✅ feito (P-2B) |
| Mostrar a conta que vai postar (apelido e foto) antes de postar | ✅ cartão "Editar / opções" |
| Respeitar a duração máxima da conta (`max_video_post_duration_sec`) | ✅ verificado antes de cada post |
| Privacidade escolhida pelo usuário entre as opções que a conta aceita | ✅ lista vem do `creator_info` |
| Comentários, dueto e costura: o usuário liga ou desliga; os que a conta bloqueia ficam desligados | ✅ |
| Divulgação de conteúdo comercial ("Sua marca" / "Conteúdo de marca") | ✅ |
| Aviso de consentimento (Confirmação de Uso de Música e Política de Conteúdo de Marca) | ✅ |
| Prévia do vídeo antes de postar | ✅ player no cartão da Agenda |
| Avisar que o post pode levar alguns minutos para aparecer | ✅ |
| Sem marca d'água ou propaganda do app no vídeo | ✅ os cortes não levam marca |
| Site, Política de Privacidade e Termos de Uso com URL pública | ❌ **falta** (ver item 2) |

**Dois ajustes recomendados só para a gravação do vídeo da auditoria**, porque as diretrizes pedem que nada
venha marcado de fábrica:
- Em **⚙ Horários**, desmarque **Comentários** nas interações padrão (deixe Dueto e Costura desmarcados).
- No post usado na demonstração, escolha a privacidade manualmente na lista.

## 2. Páginas públicas que faltam

O portal pede URLs públicas para:
- **Site do app** (pode ser uma página simples explicando o AutoClips);
- **Política de Privacidade**: o que o app guarda (tokens do TikTok no computador do usuário, vídeos locais)
  e o que envia (só o vídeo e a legenda escolhidos, para a API oficial do TikTok);
- **Termos de Uso**.

Sugestão: publicar essas três páginas no site profissional que você já tem na Vercel (por exemplo
`/autoclips`, `/autoclips/privacidade`, `/autoclips/termos`). O domínio precisa ser verificado no portal
(o TikTok mostra um arquivo ou um registro DNS para isso).

## 3. Vídeo de demonstração (obrigatório)

Grave a tela (sem cortes, 2 a 5 min) mostrando o fluxo completo, **no ambiente de produção**, com a conta
real:

1. Abrir o AutoClips → **Agenda** → **Conectar minha conta do TikTok** → tela de autorização do TikTok
   (mostrando os escopos) → volta conectado.
2. Abrir um projeto em **Cortes** → **Agendar no TikTok**.
3. Na Agenda, **✎ Editar / opções** no post: mostrar a conta, escolher a privacidade, ligar e desligar as
   interações, abrir a divulgação comercial, ler o aviso de consentimento e salvar.
4. **↑ Postar agora no TikTok** → status "Publicando no TikTok" → "Postado".
5. Abrir o app do TikTok e mostrar o vídeo publicado com a legenda.

## 4. Textos para o formulário (em inglês)

**App description**
> AutoClips is a desktop tool that helps a single creator turn their own long videos (podcasts, lives,
> lessons) into short vertical clips with captions. The creator reviews each clip, writes or edits the
> caption, picks the privacy level and interaction settings, and schedules it. At the scheduled time the
> app posts the video to the creator's own TikTok account through the Content Posting API (Direct Post).
> Nothing is posted without the creator's explicit choice for that clip.

**How the app uses each scope**
> - `user.info.basic`: show the connected account (display name and avatar) inside the app.
> - `video.upload`: optional fallback — send the clip to the creator's TikTok inbox as a draft so they can
>   finish it in the TikTok app.
> - `video.publish`: publish the clip the creator scheduled, with the caption, privacy level and
>   interaction settings they chose. Before every post the app queries `creator_info` and only offers the
>   privacy options and interactions that the account allows.

**Who uses it**
> Individual creators managing their own account. The app runs on the creator's computer; access tokens
> are stored locally and are never shared with third parties.

## 5. Depois da aprovação

No arquivo `.env`, troque:

```
TIKTOK_APP_AUDITED=true
```

e reinicie a API. A partir daí, a privacidade escolhida em cada post (por exemplo "Todo mundo") passa a
valer. Enquanto isso, mantenha `TIKTOK_APP_AUDITED=false`: o app força "Só eu" para não ter posts
recusados pelo TikTok.
