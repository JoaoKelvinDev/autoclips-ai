# AutoClips AI

Central de descoberta e produção de vídeos: **Radar de Tendências** (vídeos e notícias em alta),
**Motor de Cortes** (cortes verticais legendados) e **Studio IA** (vídeos animados explicativos).

Especificação completa: [`AUTOCLIPS_AI_SPEC.md`](AUTOCLIPS_AI_SPEC.md).

## Princípio: 100% gratuito por padrão

Tudo roda localmente com ferramentas open source. Nenhuma chave paga é necessária.

| Necessidade | Solução gratuita usada |
|---|---|
| Banco | SQLite (local) ou PostgreSQL (Docker) |
| Fila de jobs | Worker em thread (local) ou Celery + Redis (Docker) |
| Vídeo/áudio | FFmpeg / ffprobe |
| Transcrição | faster-whisper rodando na CPU |
| Seleção de cortes | Heurística local (Ollama opcional, também local) |
| Tendências de vídeo | YouTube Data API (chave gratuita com quota diária) |
| Notícias | GDELT / RSS (sem chave) |
| Narração | Piper TTS (offline) |

Integrações pagas (Gemini, OpenAI, Veo, NewsAPI) existem apenas como adaptadores opcionais,
**desligadas** por padrão (`ANIMATION_ALLOW_PAID_GENERATION=false`).

## Estado atual

| Fase | Conteúdo | Status |
|---|---|---|
| 0 | Fundação: API, frontend, banco, fila, health checks | ✅ concluída |
| 0.5 | Radar de Tendências (YouTube) | ✅ concluída |
| 0.6 | Radar de Notícias | ✅ concluída |
| 0.7A | Studio — fontes, roteiro, aprovação e storyboard | ✅ concluída |
| 0.7B | Studio — narração, personagens 2D e render do vídeo | ✅ concluída |
| 0.8 | Provedores generativos opcionais | pendente |
| 1 | Motor de Cortes — entrada do vídeo (upload/link, validação, metadados) | ✅ concluída |
| 2 | Motor de Cortes — transcrição local com timestamps por palavra | ✅ concluída |
| 3 | Motor de Cortes — escolha dos melhores trechos | ✅ concluída |
| 4 | Motor de Cortes — vídeos 9:16 com legenda, prontos para postar | ✅ concluída |
| 5 | Motor de Cortes — revisão e edição dos cortes | ✅ concluída (MVP do Motor de Cortes) |
| 6 | Lives em andamento | futuro |

## Requisitos

- Python 3.11+ e [uv](https://docs.astral.sh/uv/)
- Node.js 20+
- FFmpeg e ffprobe no `PATH` (Windows: `winget install Gyan.FFmpeg`)
- Opcional: Docker Desktop (modo com PostgreSQL + Redis + Celery)

## Como rodar (modo local, sem Docker)

```bash
cp .env.example .env          # preencha YOUTUBE_DATA_API_KEY para o Radar

# API (terminal 1)
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000

# Frontend (terminal 2)
cd frontend
npm install
npm run dev
```

Abra http://localhost:5173 — abre no **Radar de Tendências**; a página **Status do sistema** mostra a verificação real da API,
banco, armazenamento, fila e FFmpeg. Documentação interativa da API: http://localhost:8000/docs.

## Como rodar (Docker, opcional)

```bash
docker compose up --build
```

Sobe PostgreSQL, Redis, API, worker Celery e frontend.

## Radar de Tendências (Fase 0.5)

Precisa de uma chave **gratuita** da YouTube Data API v3 (Google Cloud → APIs e serviços →
ativar "YouTube Data API v3" → Credenciais → Chave de API) em `YOUTUBE_DATA_API_KEY`.
Sem chave, a fonte aparece como "Precisa de chave" e nada é inventado.

- **Gráfico Populares** (região e, opcionalmente, categoria): 1 unidade de quota por atualização.
- **Busca por tema**: 101 unidades (search.list + videos.list agrupado). Quota gratuita: 10.000/dia.
- Cache de `TREND_CACHE_TTL_MINUTES` (60), cooldown manual de `TREND_MANUAL_REFRESH_COOLDOWN_MINUTES` (5)
  e controle local de quota (estimativa; a fonte da verdade é o console do Google).
- A cada coleta é gravado um snapshot das métricas. Com duas coletas (≥15 min) aparece o
  **crescimento observado** (views/hora). A atualização automática (`TREND_AUTO_REFRESH_ENABLED`,
  a cada `TREND_REFRESH_INTERVAL_MINUTES`) só reatualiza consultas do gráfico vistas nas últimas 24h.
- Score interno 0–100, relativo à consulta, com explicação dos sinais usados; não é métrica oficial.
- TikTok e Instagram aparecem como "Acesso pendente", com link para a página oficial externa.
- **Gerar cortes** leva o vídeo ao Motor de Cortes (pré-preenchido); nada é baixado.

## Radar de Notícias (Fase 0.6)

Aba **Notícias** do Radar (`/radar?aba=noticias`). Sem chave e sem custo.

- **Fontes:** feeds RSS públicos de 8 veículos (Agência Brasil, g1, Folha, BBC News Brasil, CNN Brasil,
  Poder360, UOL, Estadão) + **GDELT DOC API** opcional (`NEWS_GDELT_ENABLED`). O GDELT exige no máximo
  1 consulta a cada 5 s e às vezes recusa acesso (HTTP 429): nesse caso a fonte entra em espera por 15 min
  e a coleta segue com o RSS (estado “parcial”).
- Exibimos apenas metadados do feed (manchete, veículo, data, link e trecho curto). **Revise os termos de
  uso de cada veículo antes de uso comercial** — a tela indica “termos não revisados”.
- Deduplicação por URL canônica (sem `utm_*` etc.); republicações do mesmo texto não contam como veículo
  independente.
- Agrupamento por assunto com heurística local de termos das manchetes (janela de 48 h). Agrupou errado?
  “Separar: não é o mesmo assunto” cria um assunto próprio para a matéria.
- **Resumo extrativo**: usa só manchetes reais, com atribuição ao veículo e rótulo “confirmado por 2+
  veículos” ou “um único veículo”. Não lê matérias completas nem cria fatos.
- Score de cobertura 0–100 (atenção editorial, não veracidade nem audiência): aceleração em 3 h, número de
  veículos, recência e persistência entre coletas, com explicação em números verificáveis.
- Coleta automática a cada `NEWS_REFRESH_INTERVAL_MINUTES` (depois da primeira abertura da aba);
  matérias ficam guardadas por `NEWS_RETENTION_DAYS` dias.
- **Criar vídeo animado** leva o assunto e as fontes ao Studio IA (rascunho; nada é gerado).

Endpoints: `GET /api/v1/trends/news`, `POST /api/v1/trends/news/refresh`, `GET /api/v1/trends/news/{id}`,
`POST /api/v1/trends/news/articles/{id}/detach`.

### Endpoints do Radar de vídeos

`GET /api/v1/trends/sources`, `GET /api/v1/trends/videos`, `POST /api/v1/trends/refresh`,
`GET /api/v1/trends/videos/{id}`.

## Motor de Cortes — Fase 1 (entrada do vídeo)

Página `/cortes`: **Enviar arquivo** (padrão) ou **Colar link**. Antes de qualquer processamento é
obrigatório confirmar que você tem direito de usar o vídeo.

- **Upload:** MP4, MOV, MKV ou WebM até `MAX_UPLOAD_SIZE_MB`. O envio é em streaming
  (`PUT /api/v1/projects/{id}/upload`), com SHA-256 e checagem do formato real pelos primeiros bytes.
- **Link direto de arquivo** (`https://.../video.mp4`): ligado (`SOURCE_DIRECT_URL_ENABLED`), com
  proteção contra endereços internos (SSRF) revalidada a cada redirecionamento.
- **Links do YouTube (yt-dlp): desligados por padrão.** Baixar vídeos de terceiros pode violar os termos
  da plataforma; use só com vídeos seus ou autorizados. Para ligar:
  `uv sync --extra links` e `SOURCE_YTDLP_ENABLED=true` no `.env`. Sem isso, o vídeo vindo do Radar pode
  receber o arquivo por upload no mesmo projeto.
- Depois do envio, o worker roda o ffprobe (duração, resolução, FPS, codecs, áudio, rotação), aplica os
  limites (`MAX_SOURCE_DURATION_MINUTES`, `SOURCE_MAX_DIMENSION`) e gera a miniatura. Há progresso real
  no download, cancelamento e exclusão do projeto com limpeza dos arquivos.
- Arquivos ficam em `storage/projects/<id>/` (privado, fora do Git); a API nunca devolve caminhos locais.

Endpoints: `GET /sources/capabilities`, `POST /sources/validate`, `POST /projects`, `GET /projects`,
`GET|DELETE /projects/{id}`, `PUT /projects/{id}/upload`, `POST /projects/{id}/ingest`,
`GET /projects/{id}/thumbnail`, `GET /projects/{id}/source`, `GET /jobs/{id}`, `POST /jobs/{id}/cancel`,
`POST /trends/videos/{id}/create-project`.

## Motor de Cortes — Fase 2 (transcrição local)

No projeto pronto, **Transcrever** (idioma automático ou fixo). Roda no worker com
[faster-whisper](https://github.com/SYSTRAN/faster-whisper), grátis e offline após o primeiro uso:

- Áudio extraído com FFmpeg (WAV mono 16 kHz); o original não é alterado.
- Modelo `WHISPER_MODEL` (padrão `small`, ~500 MB baixados uma vez para `storage/models/whisper`).
  `base`/`tiny` usam menos RAM; `medium`/`large-v3` são mais precisos e bem mais lentos na CPU.
- `WHISPER_DEVICE=auto` tenta GPU NVIDIA e, se faltarem as bibliotecas CUDA (cuBLAS/cuDNN), volta
  sozinho para CPU int8. `WHISPER_CPU_THREADS` (4) limita o uso do processador e
  `WHISPER_UNLOAD_AFTER_JOB=true` libera a memória do modelo ao terminar.
- VAD (pula trechos sem fala) e timestamps por palavra; progresso real e cancelamento.
- A tela mostra a transcrição sincronizada com o vídeo (clique para ir ao trecho, palavra atual
  destacada) e exporta **SRT, VTT e TXT**.
- Referência medida neste PC (i5-13420H, CPU int8): 23 s de fala em ~13 s, incluindo carregar o modelo.

Endpoints: `POST /projects/{id}/process`, `GET /projects/{id}/transcript`,
`GET /projects/{id}/transcript/export?format=srt|vtt|txt`.

## Motor de Cortes — Fase 3 (melhores trechos)

Ao terminar a transcrição, o mesmo processamento escolhe os melhores trechos. Dá para refazer com outro
**tipo de corte** (equilibrado, educativo, histórias, humor, opinião, momentos fortes), quantidade e
durações mínima/ideal/máxima, sem transcrever de novo.

- **Heurística local (padrão, grátis):** frases por pontuação e pausas → candidatos dentro das durações →
  sinais 0–1 (gancho, entende-se sem contexto, ideia completa, informação concreta, reação, fluidez e
  aderência ao tipo de corte) com os pesos da spec (`app/services/selection/lexicon.py`).
- Penaliza começo que depende de contexto (“isso”, “voltando ao que eu disse”), dois assuntos no mesmo
  trecho, despedida/chamada do canal e enrolação no fim. Sem sobreposição nem repetição; início e fim
  ajustados às palavras (nunca corta palavra no meio).
- Cada corte traz título tirado da própria fala, justificativa, pontos de atenção e a pontuação por sinal.
- **IA opcional (Gemini):** `SCORING_PROVIDER=gemini` + `GEMINI_API_KEY` (camada gratuita da API do
  Google AI Studio; o plano Gemini do app **não** inclui API). Envia só o texto dos melhores candidatos;
  na camada gratuita o Google pode usar os dados para melhorar seus produtos. Qualquer falha volta para a
  heurística. Os limites de tempo sempre vêm da transcrição real.
- Validado com um podcast de teste real (Whisper): escolhe pergunta+resposta, história e resumo, e
  descarta introdução enrolada, trecho dependente de contexto e despedida (`tests/fixtures`).

Endpoints: `POST /projects/{id}/select`, `GET /projects/{id}/clips`, `GET /clips/{id}`.

## Motor de Cortes — Fase 4 (vídeos prontos para postar)

Na lista de cortes, **Gerar vídeos de todos os cortes** (ou **Gerar só este**). Para cada corte:

- **MP4** H.264 + AAC 48 kHz, 1080×1920 (9:16; também 1:1 e 16:9), 30 fps, `+faststart`.
- **Enquadramento:** fundo desfocado (padrão, não corta ninguém), corte central ou vídeo inteiro.
- **Legenda gravada** no vídeo, sincronizada pelas palavras do Whisper, na zona segura (acima dos botões
  do TikTok/Reels/Shorts):
  - *Dinâmica* — 2–4 palavras em maiúsculas, a palavra falada em amarelo;
  - *Destaque* — 1–2 palavras grandes em amarelo com contorno preto;
  - *Simples* — branca, até 2 linhas; ou *sem legenda*.
- Volume normalizado para redes sociais (-14 LUFS), opcional.
- Também gera **SRT** (download) e **ASS** (estilo). Checklist por plataforma (duração e formato).
- Fonte **Poppins** (licença OFL, `backend/assets/fonts/OFL.txt`) — nada proprietário.
- Medido neste PC (i5-13420H, CPU): ~11–14 s para renderizar 25 s de corte (`VIDEO_RENDER_THREADS=4`).
- Fluxo completo testado: envio → transcrição real → seleção → 3 cortes gerados em ~50 s no total.

Endpoints: `POST /projects/{id}/render`, `POST /clips/{id}/render`, `GET /clips/{id}/video`,
`GET /clips/{id}/download?kind=video|srt|ass`.

## Motor de Cortes — Fase 5 (revisão e edição)

Em cada corte, **✎ Editar**:

- **Início e fim:** ±0,5 s, digitando ou “Usar posição do player”; os limites se encaixam nas palavras
  (nunca cortam palavra no meio) e respeitam 3 s–3 min. “Ouvir novo trecho” toca o intervalo no original.
- **Título** do corte.
- **Legenda em blocos:** corrija palavras e pontuação (o tempo é redistribuído dentro do bloco); apagar um
  bloco deixa aquele trecho sem legenda. A legenda corrigida vira a fonte do SRT/ASS/MP4 e é mantida
  quando você estende o corte. “Desfazer correções” volta à transcrição.
- **Avaliação** (útil, faz sentido sozinho, completo, legenda correta, enquadramento bom + observação),
  resumida em `GET /api/v1/quality/reviews` para calibrar os pesos da seleção (spec §17.4).
- **Excluir corte** e **+ Criar corte manual** (escolhendo o trecho no player).
- Corte editado depois de gerado aparece como “Editado — gere de novo”; **Gerar de novo** refaz só ele.

Endpoints: `PATCH|DELETE /clips/{id}`, `GET|PUT|DELETE /clips/{id}/captions`, `PUT /clips/{id}/review`,
`POST /projects/{id}/clips`, `GET /quality/reviews`.

## Studio de animação — Fase 0.7A (roteiro e storyboard)

`/studio`: novo vídeo animado a partir de **notícia** (botão “Criar vídeo animado” no Radar), **vídeo do
Radar** (“Criar animação sobre este vídeo”), **link** (só metadados públicos: título, descrição, site), **texto**
próprio ou **tema**.

1. **Fontes** registradas (notícia: um veículo por fonte, republicações descartadas, só a manchete).
2. **Roteiro** em blocos (gancho, contexto, explicação, por que importa, fechamento), cada afirmação ligada
   às fontes com rótulo (confirmado por 2+ fontes / fonte única / sem fonte / texto do usuário):
   - *Local (padrão, sem IA):* só manchetes reais com atribuição (“Segundo a CNN Brasil: …”) ou o seu texto;
     tema sozinho gera um esqueleto para você escrever;
   - *Gemini (opcional):* `SCRIPT_PROVIDER=gemini` + `GEMINI_API_KEY`; usa só as fontes, IDs validados,
     afirmação sem fonte vira alerta; em falha volta ao local.
3. **Aprovação** obrigatória (`ANIMATION_REQUIRE_SCRIPT_APPROVAL=true`); editar desfaz a aprovação.
4. **Storyboard**: cenas de até ~7 s com layout, personagem, objeto, palavra forte na tela (“40 ANOS”,
   “80%”, “E VOCÊ?”), transição e tela final de fontes; tudo editável; validações de duração (§24.6).
- Assuntos sensíveis (morte, violência, desastre…) recebem aviso de revisão redobrada.
- Custo estimado: zero (modo local); geração paga desligada (`ANIMATION_ALLOW_PAID_GENERATION=false`).

Endpoints: `POST|GET /animations`, `GET|DELETE /animations/{id}`, `POST|PATCH /animations/{id}/script`,
`POST /animations/{id}/script/approve`, `POST /animations/{id}/storyboard`,
`PATCH /animations/{id}/scenes/{scene_id}`, `POST /animations/{id}/estimate-cost`,
`POST /trends/news/{cluster_id}/create-animation`, `GET /animations/options`.

## Studio de animação — Fase 0.7B (vídeo)

Tudo local e gratuito, sem API paga:

- **Narração:** [Piper TTS](https://github.com/rhasspy/piper), voz `pt_BR-faber-medium` (`PIPER_VOICE`),
  baixada uma vez (~60 MB) para `storage/models/piper`. `PIPER_LENGTH_SCALE` ajusta o ritmo (>1 = mais devagar).
- **Arte própria** (`backend/app/studio_art`): 5 personagens e 27 objetos em SVG, estilo cartoon 2D chapado
  com contorno escuro, rasterizados com resvg. Desenhos originais, sem personagens de terceiros.
- **Compositor** (Pillow): fundo azul-marinho com pontos, chão em elipse, layouts (abertura, personagem +
  objeto, número em destaque, objeto em destaque, tela de fontes), entradas pop/slide/zoom, flutuação e boca
  mexendo durante a fala.
- **Render** (FFmpeg): uma cena por segmento (quadros pelo stdin + WAV + legenda ASS palavra por palavra),
  junção com áudio normalizado a -14 LUFS, MP4 1080×1920. A duração de cada cena vem do áudio real.
  Cache por cena: depois de editar uma cena, só ela é refeita.
- Termina sempre com a **tela de fontes** e o aviso “Conteúdo ilustrativo/animado”.

**Fase 0.7C (Studio mais variado):** storyboard sem repetir palavra de tela, personagem ou objeto em sequência; 10 personagens e 42 objetos; **cenários por assunto** (tecnologia, dinheiro, saúde, alerta, esporte, política, educação), escolhidos automaticamente pelo roteiro ou à mão (`PUT /animations/{id}/theme`). **Voz e ritmo:** Faber, Cadu ou Jeff (Piper, baixadas uma vez) ou Maria (voz feminina do Windows, SAPI), 4 velocidades e amostra para ouvir (`POST /animations/{id}/voice-preview`). **Som:** efeitos “pop”/“whoosh” nas entradas e trilha de fundo gerada pelo próprio app (calma, animada ou tensa, sem direitos autorais), que abaixa sozinha durante a fala (sidechain); ou suas músicas em `storage/music` (só as que você tem direito de usar). Trocar a trilha só refaz a mixagem final.

**Fase 0.7D (Mundos ilustrados):** além dos fundos por assunto, o cenário pode ser um **mundo** desenhado em camadas, com câmera em parallax e elementos vivos (nuvens, bandeiras, tochas, fumaça, pássaros). O primeiro é a **Idade Média**, com 5 locações (castelo, salão do trono, vila, floresta, campo de batalha), 6 figurinos (rei, rainha, cavaleiro, camponês, monge, mago) e 8 objetos da época. No modo automático, o mundo é escolhido quando o roteiro tem pistas fortes da época (pelo menos 3). Cada cena ganha uma locação pelo próprio texto, sem repetir a anterior; o elenco e a palavra da tela passam a ser da época. Também dá para escolher o mundo à mão em “Cenário → Mundos ilustrados”. Ao entrar num mundo ou sair dele, personagens e objetos das cenas são trocados automaticamente.

**Fase 0.7E (Cidade moderna):** o segundo mundo tem 5 locações: rua (carros, semáforo), escritório (relógio, telas), hospital (luz de emergência), escola (quadro, árvore na janela) e praça (chafariz, pombos). Também ganhou 3 personagens de hoje (policial, enfermeira(o), entregador(a)) e 6 objetos (semáforo, ônibus, prédio, maleta, placa de rua, café), que valem também fora dos mundos. A Cidade usa o elenco moderno, então trocar entre um fundo comum e a Cidade não mexe nos personagens. No modo automático, a Cidade só entra quando o roteiro cita lugares (pelo menos 4 pistas, em 2 lugares diferentes); uma notícia de saúde continua no fundo “Saúde”. Quando a cena diz o lugar pelo nome (“na avenida”), essa locação vence, e a palavra da tela prefere o nome do lugar.

Na tela do projeto: prévia PNG de cada cena, botão **Gerar vídeo** (estilo de legenda), progresso,
cancelar, player e **Baixar MP4**. Um vídeo de ~20 s fica pronto em ~12 s num i5 de notebook.

Endpoints: `POST /animations/{id}/render`, `POST /animations/{id}/render/cancel`,
`GET /animations/{id}/video` (`?download=1`), `GET /animations/{id}/scenes/{scene_id}/preview`.

**IA no roteiro (opcional e gratuita):** com `GEMINI_API_KEY` (camada gratuita do Google AI Studio) e
`SCRIPT_PROVIDER=gemini`, a IA escreve o roteiro. Com fontes, só usa os fatos delas; **só com o tema**,
escreve um conteúdo explicativo de conhecimento geral, sem notícia nem número inventado, e marca as
afirmações para você conferir. Se o modelo principal estiver sobrecarregado, o app passa sozinho para
`GEMINI_FALLBACK_MODELS` e, se tudo falhar, usa o roteiro local.

## Frutas realistas (Google Flow)

Novelinhas com frutas de aparência real, feitas com a **conta do Google Flow da própria pessoa** (Veo 3.1 Lite).
Não há API gratuita para isso, então um robô (Playwright) usa o Flow numa janela visível do Edge.

1. Studio → estilo **Frutas realistas** → **Conectar o Google Flow** (o login é feito na janela do Google; o app
   não vê nem guarda a senha).
2. A IA (Gemini) escreve a história: 30 s = 5 cenas, 45 s = 7, 60 s = 9, com 1 ou 2 falas por cena.
3. Revise as falas e, se quiser, **veja as imagens antes (0 créditos)**. Dá para refazer cada cena.
4. Aprove e clique em **Gerar vídeo**: 10 créditos por cena, cerca de 2 minutos cada. Depois o app corta as pausas,
   põe a trilha própria, “Parte N” e “CONTINUA...”. O vídeo segue para a Agenda como qualquer outro do Studio.
5. **Criar a parte 2** continua a história com os mesmos personagens.

Regras do robô (`flow_robot.py`): uma geração por vez; só os créditos que a conta já tem; confere na tela o custo
antes de cada clique; para em qualquer captcha ou aviso do Google, sem contornar. Isso reduz, mas não elimina, o
risco de o Google limitar a conta. O que já foi gerado fica guardado: depois de uma falha ou de editar uma cena, só o
que falta é gerado. O perfil do navegador fica em `storage/flow_perfil` (fora do Git); não o copie nem compartilhe.
Os textos da tela do Flow são lidos em português; se o Google mudar a tela, o robô para e o módulo precisa de ajuste.

Endpoints: `GET /studio/flow`, `POST /studio/flow/connect`, `PATCH /animations/{id}/novela`,
`POST /animations/{id}/novela/images`, `POST /animations/{id}/novela/scenes/{n}`.

## Capas personalizadas (Fases C-1 a C-3)

Cada corte em 9:16 ganha uma **capa no estilo do vídeo**, que abre o vídeo por 0,5 s. No post direto,
o TikTok recebe esse momento como capa, então é ela que aparece na **grade do perfil**.

- **Estilo:** o Gemini olha 4 quadros do vídeo uma vez por projeto e escolhe entre jogo/ação,
  desenho/animação, podcast/conversa, notícia, esporte ou padrão. Sem IA, valem as pistas da fala.
  Os estilos são inspirados em gêneros, sem logos, fontes oficiais ou personagens de marcas.
- **Quadro:** o mais nítido e bem exposto do trecho, tirado do vídeo original (sem a legenda gravada).
  As cores de destaque vêm do próprio quadro.
- **Texto:** 2 a 5 palavras escritas pela IA na seleção dos trechos; sem IA, o título encurtado.
- **Na tela do corte:** prévia, editar texto e estilo, trocar o quadro e baixar o PNG. No painel de
  render, ligar/desligar as capas e fixar um estilo para o projeto todo.
- Fontes livres em `backend/assets/fonts`: Anton e Bangers (OFL), Luckiest Guy (Apache 2.0).

## Publicação no TikTok (Fases P-1 a P-2C)

**Várias contas (P-3A):** na Agenda, "+ Adicionar conta" abre o login do TikTok pedindo para escolher a
conta. Cada post tem a sua conta (padrão: a marcada como padrão), cada conta tem a própria fila de
horários, e "Agendar também em…" põe o mesmo corte em outra conta, num horário diferente. A conta que
já estava conectada é migrada sozinha. Sem auditoria, cada conta precisa estar privada para o post direto.

**Publicar sozinho, pelo Buffer (recomendado):** o app do Buffer já é aprovado pelo TikTok, então o vídeo
sai **público** no horário, sem auditoria e mesmo com o PC desligado. O plano grátis aceita 3 canais e 10
vídeos na fila de cada um.

1. Crie a conta em [buffer.com](https://buffer.com) e conecte o TikTok por lá.
2. Em Settings → API, crie uma chave com permissão para posts e arquivos (assets), leitura e escrita.
3. Cole a chave no `.env`, em `BUFFER_API_KEY=`, e clique em **Verificar conexão** na Agenda.

Um canal do Buffer sem login do TikTok no AutoClips também funciona: ele aparece como uma conta própria, com
fila e horários separados ("+ Agendar em ..."), e publica só pelo Buffer.

Com mais de uma conta, escolha em ⚙ Horários em quais delas os vídeos prontos entram sozinhos (sem escolha,
só na conta padrão). O mesmo vídeo ganha horários diferentes em cada conta, e um "Aprovar" vale para todas.

Nada vai ao Buffer sem o "Aprovar" na Agenda, nem o que foi agendado à mão. Se o vídeo for gerado de novo ou
o perfil mudar depois da aprovação, ela é pedida outra vez. Editar, tirar da agenda, excluir o projeto ou
publicar pelo celular tira o vídeo do Buffer antes. Os vídeos aprovados e as legendas passam pelos
servidores do Buffer.

- **Agenda por etapas:** a página segue o caminho do vídeo (**Prontos → Com você → Programados → Postados**), com
  uma linha do tempo das próximas saídas. Abrir um vídeo mostra onde ele já está, onde ainda dá para postar e o QR
  do celular, que já abre no perfil escolhido. Vídeo repetido no mesmo perfil ganha um aviso. Logins e horários
  ficam em **Contas e horários**. O QR precisa do `cloudflared` (`winget install Cloudflare.cloudflared`).
- **Sem repetição:** o mesmo vídeo só sai uma vez em cada perfil (TikTok, Kwai e YouTube). A conferência usa o perfil
  real de destino e acontece ao agendar, aprovar, trocar de conta, publicar pelo celular e na hora do envio. Para
  repostar de propósito, apague antes o post antigo do histórico.
- **Agenda** (`/agenda`): cortes prontos vão para os horários de maior engajamento (editáveis em
  ⚙ Horários). Sem o Buffer, quem envia na hora marcada é o AutoClips: deixe o PC ligado e o app aberto.
- **Painel** (botão no topo da Agenda): contagem para a próxima saída e uma grade do dia com uma faixa por perfil, cada vídeo no seu
  horário e os horários ainda livres. Clicar em um vídeo abre os detalhes dele.
- **Conta:** login oficial do TikTok (Login Kit + Content Posting API). Chaves só no `.env`
  (`TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`); os tokens ficam no banco local.
- **Post direto** (`video.publish`): o vídeo sai publicado com legenda, privacidade e interações. Sem
  esse escopo, ele vai como rascunho para a caixa de entrada do app. Cada post pode escolher o modo.
- **Legenda e hashtags:** com `SCORING_PROVIDER=gemini`, a IA escreve a legenda e as hashtags de cada
  corte na seleção dos trechos; sem IA, vale o título sugerido. São até 5 por post (assunto, formato e
  emoção), sem #fyp e parecidas; as fixas de ⚙ Horários, se houver, ocupam vaga entre as 5.
- **Auditoria:** até o TikTok aprovar o app, todo post direto sai como "Só eu". As regras atuais recusam
  apps de uso próprio, como este; por isso o caminho indicado é o Buffer. Passo a passo e textos
  para o pedido: [docs/tiktok-auditoria.md](docs/tiktok-auditoria.md). Depois da aprovação,
  `TIKTOK_APP_AUDITED=true`.

## YouTube Shorts (Fases Y-1 e Y-2)

O AutoClips envia vídeos do Studio direto ao YouTube pela API oficial, de graça (até 100 envios por dia). Use
**YouTube Shorts** em “Ainda não está em”, no painel do vídeo na Agenda, ou **Agendar no YouTube** no projeto do Studio.

- Todo Short nasce **aguardando aprovação**, separado da aprovação do TikTok. Título, descrição, hashtags, horário e
  o aviso de IA são editáveis.
- Aprovado, o vídeo sobe **privado** e recebe o horário: quem publica é o YouTube, mesmo com o PC desligado. O envio
  precisa do app aberto; se cair no meio, continua de onde parou.
- Editar muda também no canal. **Tirar da agenda** apaga do canal o vídeo ainda privado; o que já é público nunca é
  apagado pelo app.
- A fila e os horários são próprios (painel do YouTube → Horários do YouTube). Padrão: 1 por dia.

Para conectar:

1. No Google Cloud, ative a **YouTube Data API v3** e configure a tela de consentimento (público externo).
2. Em **Público-alvo**, clique em **Publicar app** (no modo de teste o login vence em 7 dias).
3. Crie um cliente OAuth do tipo **App para computador** e cole as chaves no `.env`, em `YOUTUBE_CLIENT_ID=` e
   `YOUTUBE_CLIENT_SECRET=`.
4. Na Agenda, em **Contas e horários**, abra **Conectar o YouTube Shorts**, faça o login e escolha o canal.

A permissão pedida inclui editar e excluir vídeos do canal: ela é necessária para remarcar ou cancelar um vídeo
agendado. Os tokens ficam só no banco local. Os vídeos vão com o aviso de conteúdo feito com IA.

## Banco e migrações

As migrações (Alembic) são aplicadas automaticamente ao iniciar a API. Manualmente:

```bash
cd backend
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "descrição"   # após alterar modelos
```

## Health checks

- `GET /api/v1/health` — liveness.
- `GET /api/v1/health/ready` — banco, storage, fila de jobs, ffmpeg e ffprobe.
  Retorna `ok`, `degraded` (ex.: FFmpeg ausente) ou `error` (componente obrigatório falhou).

## Testes e qualidade

```bash
cd backend && uv run pytest && uv run ruff check .
cd frontend && npm run lint && npm run build
```

## Estrutura

```text
backend/   FastAPI (app/api, core, models, schemas, services, providers, tasks, workers)
frontend/  React + TypeScript + Vite + Tailwind
storage/   arquivos privados (ignorado pelo Git)
docs/      documentação complementar
```

## Limitações atuais

- O gráfico `mostPopular` do YouTube não equivale à antiga página "Em alta" (inclui música, filmes e jogos).
- Motor de Cortes: sem enquadramento inteligente por rosto (o fundo desfocado evita cortar pessoas); a
  transcrição completa não é editável (a legenda de cada corte é); refazer a seleção substitui os cortes
  manuais/editados (a tela pede confirmação);
  a seleção usa só a fala (sem análise visual de cenas); sem autenticação de
  usuários (uso local); a proteção SSRF tem a janela conhecida de DNS rebinding entre validação e conexão.
- Studio: os tempos das palavras na legenda são estimados (o Piper não informa o alinhamento); a boca
  alterna aberta/fechada (sem fonemas); um único estilo visual (cartoon 2D) e uma voz por vez.
- Notícias: sem detecção automática de versões conflitantes nem filtro por categoria; o agrupamento é
  heurístico (pode juntar ou separar assuntos indevidamente).
- O reset da quota é estimado em UTC-8 (meia-noite do Pacífico, sem horário de verão).
- Celery no Windows exige `--pool=solo`; por isso o modo local usa worker em thread.
