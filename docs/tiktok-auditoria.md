# Auditoria do TikTok: liberar posts públicos (Fase A-3)

> **Atualização de 30/12/2026: não envie este pedido.** As
> [regras do TikTok](https://developers.tiktok.com/doc/content-sharing-guidelines) citam como não aceita "uma
> ferramenta para enviar conteúdo às contas que você ou sua equipe gerencia", que é o caso do AutoClips. Para
> publicar sozinho, use o **Buffer** (veja o README). O texto abaixo só serve se o AutoClips virar, de
> verdade, um serviço aberto ao público.

**Por que isso importa.** Sem a auditoria, o TikTok só aceita post direto pela API em **conta privada** e o
vídeo sai como **"Só eu"**. Por isso, hoje, o vídeo aprovado vai para a **caixa de entrada** do app do TikTok
(rascunho). **Depois da auditoria**, o vídeo que você aprova sai **publicado sozinho** no horário, com a
privacidade que você escolher no "Aprovar", sem privar a conta e sem finalizar rascunho.

As regras podem mudar: confira sempre no portal (developers.tiktok.com → seu app → Content Posting API).

---

## 1. O que o app já cumpre (diretrizes de UX do Content Posting API)

| Exigência do TikTok | Como o AutoClips cumpre |
|---|---|
| Login Kit + Content Posting API (Direct Post) com `video.publish` | ✅ P-2B |
| Mostrar a conta que vai postar (apelido e foto) | ✅ painel de aprovação / "Editar / opções" |
| Consultar `creator_info` antes de postar | ✅ a cada post |
| Respeitar a duração máxima da conta | ✅ verificado antes de enviar |
| **Privacidade escolhida pelo usuário, sem valor padrão**, entre as que a conta aceita | ✅ A-2: o "Aprovar" pede "Quem pode ver" (lista vazia até escolher) |
| Comentários, dueto e costura: o usuário liga/desliga; bloqueados pela conta ficam desligados | ✅ |
| Divulgação de conteúdo comercial ("Sua marca" / "Conteúdo de marca"; marca não pode ser "Só eu") | ✅ |
| Aviso de consentimento (Confirmação de Uso de Música / Política de Conteúdo de Marca) | ✅ |
| Prévia do vídeo antes de postar e legenda editável | ✅ player e "Editar antes de aprovar" no cartão |
| **O usuário confirma cada post** (nada publicado sem ação dele) | ✅ A-1: "Aguardando aprovação" → "Aprovar" |
| Avisar que o post pode levar alguns minutos para aparecer | ✅ |
| Sem marca d'água ou propaganda do app no vídeo | ✅ |
| Site, Política de Privacidade e Termos com URL pública | ✅ item 2 |

**Antes de gravar**, em **⚙ Horários**: desmarque **Comentários** nas interações padrão (Dueto e Costura já
vêm desmarcados). As diretrizes pedem que nenhuma interação venha ligada de fábrica.

## 2. Páginas públicas

| Campo do portal | URL |
|---|---|
| Website | https://joaokelvindev.vercel.app/autoclips |
| Privacy Policy URL | https://joaokelvindev.vercel.app/autoclips/privacidade |
| Terms of Service URL | https://joaokelvindev.vercel.app/autoclips/termos |

Atualizadas em 18/12/2026 (aprovação antes de postar, Kwai, link do celular pela Cloudflare, vozes da
Microsoft). O revisor compara a política com o que aparece no vídeo: ela precisa estar no ar antes do envio.

## 3. Vídeo de demonstração (obrigatório)

**Preparar (5 min):**
1. Deixe a conta do TikTok usada **privada** (TikTok → Perfil → ☰ → Configurações e privacidade →
   Privacidade → "Conta privada"). Sem auditoria, o post direto só funciona assim. Depois volta a pública.
2. Tenha **um vídeo pronto aguardando aprovação** na Agenda (gere um corte ou um vídeo do Studio com o
   agendamento automático ligado), ou agende um à mão.
3. Se a conta já estiver conectada, clique em **Desconectar** para gravar a conexão do zero.
4. Grave a tela inteira com áudio do sistema desligado (Win+G ou OBS), em 1080p, **sem cortes**,
   entre 2 e 5 minutos. Navegador em tela cheia, zoom 100%.

**Roteiro da gravação:**

| # | O que fazer na tela | O que o revisor confere |
|---|---|---|
| 1 | Abrir http://localhost:5173 → **Agenda**. Mostrar o título "Agenda: TikTok e Kwai". | o app real |
| 2 | **Conectar minha conta do TikTok** → tela de autorização do TikTok: rolar devagar mostrando os escopos (`user.info.basic`, `video.upload`, `video.publish`) → **Autorizar** → volta "conectado" com nome e foto. | Login Kit e escopos |
| 3 | Na seção **Aguardando sua aprovação**, dar play na prévia do vídeo por 3–4 s. | prévia antes de postar |
| 4 | **✎ Editar antes de aprovar** → mudar uma palavra da legenda → em **Entrega**, escolher **Post direto** → **Salvar**. | legenda editável |
| 5 | **✓ Aprovar** → no painel: mostrar "Vai postar como …" (conta e foto), abrir a lista **Quem pode ver** (sem auditoria fica travada em "Só eu" — diga/mostre isso), ligar e desligar **Comentários**, abrir **Divulgação de conteúdo comercial** e fechar, passar o mouse no aviso de **Confirmação de Uso de Música**. | privacidade, interações, marca, consentimento |
| 6 | **✓ Confirmar e aprovar** → o cartão vai para "Próximos posts" como **Agendado**. | o usuário confirma o post |
| 7 | No cartão: **↑ Postar agora no TikTok** → status "Publicando no TikTok" → aguarde → **Postado (só eu)**. | envio pela API |
| 8 | Abrir o app do TikTok (celular espelhado ou tiktok.com no navegador) → perfil → mostrar o vídeo publicado com a legenda editada. | resultado final |
| 9 | Voltar à Agenda → **Desconectar** (mostra que o acesso pode ser revogado). | controle do usuário |

## 4. Textos para o formulário (inglês, prontos para colar)

**App description**
> AutoClips is a desktop tool that helps a single creator turn their own long videos (podcasts, lives,
> lessons) and their own stories into short vertical videos with captions. Finished videos are placed in an
> in-app queue as "Awaiting approval". Nothing is posted until the creator reviews the video, edits the
> caption if needed and clicks Approve, choosing the privacy level and interaction settings for that post
> (there is no default privacy value). At the scheduled time the app posts the approved video to the
> creator's own TikTok account through the Content Posting API (Direct Post).

**How the app uses each scope**
> - `user.info.basic`: show the connected account (display name and avatar) inside the app, including on the
>   approval panel ("Posting as …").
> - `video.upload`: fallback — send the approved video to the creator's TikTok inbox as a draft so they can
>   finish it in the TikTok app.
> - `video.publish`: publish the video the creator approved, with the caption, privacy level and interaction
>   settings they chose for that post. Before every post the app queries `creator_info` and only offers the
>   privacy options and interactions that the account allows, and respects the maximum video duration.

**Who uses it / data handling**
> Individual creators managing their own account. The app runs on the creator's computer; access tokens are
> stored locally, are never shared with third parties and are deleted when the creator clicks Disconnect.

**Explicação curta para o campo de observações (se houver)**
> The demo video was recorded before approval, so the account is private and the privacy list is locked to
> "Only me", as required for unaudited clients. After approval the same panel lets the creator pick any
> privacy level allowed by `creator_info`.

## 5. Checklist de envio

- [ ] Política e Termos atualizados no ar (item 2) — abrir os 3 links antes de enviar.
- [ ] Portal → app → **Content Posting API**: **Direct Post** ligado; escopo `video.publish` aprovado no app.
- [ ] **Redirect URI** do Login Kit: `http://127.0.0.1:8000/api/v1/publishing/tiktok/callback/`.
- [ ] Ícone, nome do app e categoria preenchidos; e-mail de contato válido.
- [ ] Campos de URL (item 2) e textos (item 4) colados.
- [ ] Vídeo do item 3 gravado e anexado (MP4, até o limite de tamanho do portal).
- [ ] **Submit for review**. A resposta chega por e-mail. Se pedirem ajustes, traga a mensagem para o
      AutoClips ser corrigido e reenvie.
- [ ] Depois da gravação: voltar a conta do TikTok para **pública**.

## 6. Depois da aprovação

No `.env`, troque e reinicie a API:

```
TIKTOK_APP_AUDITED=true
```

A partir daí: ao **Aprovar**, você escolhe "Quem pode ver" (ex.: **Todo mundo**) e o vídeo **sai publicado
sozinho** no horário. O **Aprovar todos** também pede a privacidade uma vez para o lote. Conta pública,
sem rascunho, sem toque no TikTok. Enquanto isso, mantenha `TIKTOK_APP_AUDITED=false`.

**Kwai:** continua semiautomático (sem API aberta para pessoa física no Brasil): o vídeo aprovado entra
junto, e no horário a Agenda avisa "Hora de postar no Kwai" com o QR para publicar com um toque no celular.
