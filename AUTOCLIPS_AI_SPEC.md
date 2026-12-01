# AUTOCLIPS AI — Especificação funcional e técnica

> **Objetivo:** oferecer uma central de descoberta e produção de vídeos. O usuário poderá encontrar vídeos e notícias em alta, encaminhar um vídeo ao Motor de Cortes para gerar trechos verticais com legendas ou enviar um assunto ao Studio IA para criar um vídeo explicativo original em estilo de animação.
>
> **Público inicial:** criadores de conteúdo, streamers, podcasters, profissionais de marketing e pessoas que produzem conteúdo curto para redes sociais.
>
> **Módulos centrais:** (1) Radar de Tendências, com vídeos e notícias em alta; (2) Motor de Cortes, para processar vídeos autorizados e gerar cortes legendados; (3) Studio IA, para transformar temas, notícias ou vídeos selecionados em roteiros, cenas animadas, narração e vídeos originais.
>
> **Diretriz do projeto:** priorizar uma solução local/self-hosted e de baixo custo operacional. Serviços pagos ou APIs externas serão opcionais e isolados por adaptadores. A cobertura de tendências depende das APIs, permissões, quotas e dados disponíveis em cada plataforma; não prometer uma lista universal de todos os vídeos da internet.

---

## 1. Visão do produto

O sistema não deve apenas dividir o vídeo em intervalos fixos. Deve analisar o que está sendo dito e identificar trechos que façam sentido isoladamente e tenham potencial de prender a atenção.

Exemplos de momentos que o sistema deve procurar:

- Opiniões fortes, argumentos e posicionamentos claros.
- Histórias curtas com começo, desenvolvimento e conclusão.
- Perguntas seguidas de respostas relevantes.
- Explicações práticas, dicas e descobertas.
- Frases de impacto, curiosidades e informações surpreendentes.
- Reações, humor, conflitos e momentos de emoção perceptíveis no conteúdo.
- Momentos em que o apresentador muda de assunto ou introduz um tópico interessante.

Cada corte precisa:

1. Começar em um ponto compreensível, sem cortar o início da fala.
2. Terminar depois da conclusão da ideia, evitando interromper uma frase.
3. Ter duração configurável.
4. Ter enquadramento adequado para conteúdo vertical.
5. Ter legendas em português (ou idioma detectado), sincronizadas com a fala.
6. Ser exportado como arquivo de vídeo independente.
7. Ter uma justificativa curta para explicar por que foi selecionado.

**Importante:** o sistema estima potencial de interesse; não pode prometer viralização, visualizações ou retenção. A qualidade da seleção deverá ser medida com testes em vídeos reais e avaliação humana.

## 2. Escopo e limites do MVP

### 2.1 Incluído no MVP

- Painel visual Radar de Tendências com abas **Vídeos em alta** e **Notícias em alta**, fontes identificadas, filtros e horários de atualização.
- Encaminhamento de vídeo do Radar ao Motor de Cortes.
- Encaminhamento de notícia ou vídeo selecionado ao Studio IA para criar um vídeo explicativo animado original, com roteiro, storyboard, narração, legendas e renderização.
- Conector inicial de descoberta para YouTube, com chave própria da YouTube Data API e cache de resultados.
- Conector inicial de notícias baseado em fontes agregadoras/feeds permitidos, com deduplicação por assunto, fonte original e horário de publicação.
- Studio IA com geração de roteiro e storyboard, composição de motion graphics/ilustrações, narração por TTS configurável e legendas automáticas. A primeira versão deve funcionar sem exigir uma API paga de geração de vídeo.
- Estrutura de conectores preparada para TikTok e Instagram, ativados somente quando houver API, permissão e acesso compatíveis; fontes sem acesso automático devem aparecer como indisponíveis ou como links externos de descoberta, nunca como dados fictícios.
- Colar um link público de vídeo/VOD compatível ou enviar um arquivo local.
- Validar a origem e obter metadados do vídeo.
- Baixar/processar a mídia somente quando o acesso for tecnicamente permitido e o usuário tiver autorização para utilizá-la.
- Extrair áudio e informações técnicas do vídeo.
- Transcrever o áudio em português, com timestamps por palavra.
- Detectar intervalos de fala, pausas e possíveis limites de cena.
- Identificar e classificar candidatos a cortes.
- Gerar uma quantidade configurável de cortes, ordenados por pontuação.
- Renderizar cada corte em 9:16 com uma das opções de enquadramento disponíveis.
- Gerar legendas sincronizadas, com estilo visual configurável.
- Gerar arquivo MP4 final e arquivo SRT/ASS opcional.
- Exibir status de processamento, prévias e opções de download.
- Permitir corrigir a transcrição, ajustar início/fim e reprocessar um corte.

### 2.2 Não incluído na primeira versão

- Captura contínua de transmissões ao vivo em tempo real.
- Publicação automática em TikTok, Instagram Reels ou YouTube Shorts.
- Geração de animação cinematográfica totalmente por IA para todos os quadros sem limite de custo; modelos de vídeo generativo serão conectores opcionais sujeitos a quota, preço e disponibilidade.
- Reconhecimento avançado de múltiplas pessoas com rastreamento de rosto/câmera.
- Edição não linear completa, com timeline semelhante a Premiere/DaVinci.
- Remoção de marca d'água de terceiros ou contorno de DRM.
- Garantia de suporte permanente a qualquer site que aceite um link.

### 2.3 Evolução posterior

- Monitoramento de uma live em andamento com processamento por blocos.
- Captura por RTMP/HLS ou integração oficial da plataforma, quando disponível e autorizada.
- Detecção de troca de apresentador e escolha inteligente de enquadramento.
- Templates por plataforma, marca e criador.
- Agendamento/publicação por integrações oficiais.
- Análise de chat, comentários ou reações da live, quando o acesso for permitido.
- Perfis de edição por canal: podcast, gameplay, entrevista, aula, palestra, notícias etc.
- Templates de animação por nicho, personagens recorrentes, identidade visual, vozes e publicação assistida.

---

## 3. Decisão importante: vídeo gravado x live em andamento

O produto terá duas modalidades distintas:

### Modo A — Vídeo ou VOD encerrado (MVP)

O usuário informa um link de vídeo publicado/VOD ou envia um arquivo. O sistema obtém a mídia, analisa o conteúdo inteiro, encontra os momentos e gera os cortes.

Esse é o fluxo que deve ser implementado primeiro, pois permite processar um arquivo estável, calcular duração, transcrever o conteúdo completo e comparar candidatos ao longo do vídeo.

### Modo B — Live em andamento (fase posterior)

Uma live não é um arquivo completo. Ela continua recebendo novos segmentos de áudio/vídeo. Para processá-la, será necessário:

1. Obter o fluxo por um método autorizado e compatível com a plataforma.
2. Armazenar blocos temporários com duração configurável.
3. Transcrever e analisar os blocos continuamente.
4. Manter contexto entre blocos para não gerar cortes sem começo ou fim.
5. Evitar gerar várias vezes o mesmo momento.
6. Renderizar candidatos após existir contexto suficiente.
7. Controlar atraso, reconexões e falhas de ingestão.

**Não implementar a live como se fosse apenas um link de vídeo comum.** O acesso a uma live pode depender de autenticação, permissões, API oficial ou URL de ingestão específica. A arquitetura deve deixar um `LiveIngestionAdapter` previsto, mas não simular captura real no MVP.

---

## 4. Plataformas e ingestão de mídia

### 4.1 Fontes iniciais

Priorizar:

- Arquivo enviado pelo usuário: MP4, MOV, MKV e WebM.
- Links públicos compatíveis com `yt-dlp`, após validação de compatibilidade.
- URL direta de mídia, quando o servidor disponibilizar um arquivo/stream acessível sem contornar autenticação ou restrições.

O suporte a um domínio deve ser tratado como integração sujeita a manutenção. A lista de extratores do `yt-dlp` não garante funcionamento permanente de todos os sites; plataformas mudam seus mecanismos e alguns extratores podem quebrar.

### 4.2 Estratégia de ingestão

Criar uma interface de adaptador:

```python
class MediaSourceAdapter(Protocol):
    def can_handle(self, url: str) -> bool: ...
    def inspect(self, url: str) -> MediaMetadata: ...
    def download(self, url: str, destination: Path) -> Path: ...
```

Implementações iniciais:

- `YtDlpSourceAdapter`: usa `yt-dlp` para metadados e download de fontes suportadas.
- `DirectMediaSourceAdapter`: processa URL direta de mídia quando segura e acessível.
- `LocalUploadSourceAdapter`: recebe arquivo enviado pelo usuário.

Não espalhar chamadas do `yt-dlp` pelo código. O domínio da aplicação deve depender da interface, não de uma ferramenta específica.

### 4.3 Regras para links

- Validar o esquema (`https` preferencialmente).
- Normalizar e validar o domínio.
- Usar lista de domínios permitidos/compatíveis quando viável.
- Bloquear `localhost`, IPs privados, link-local, endereços internos e esquemas como `file://`, `ftp://` ou equivalentes não previstos.
- Revalidar DNS e destino de rede antes de baixar para reduzir risco de SSRF/DNS rebinding.
- Definir limite máximo de duração, tamanho e taxa de transferência.
- Não executar comandos recebidos do usuário.
- Invocar processos externos com lista de argumentos, nunca concatenando entrada do usuário em shell.
- Não usar cookies, tokens ou sessão do navegador do usuário por padrão.
- Não tentar contornar login, paywall, DRM, restrições regionais ou controles técnicos.
- Exibir mensagem clara quando a plataforma não permitir acesso ao vídeo.

### 4.4 Permissões e direitos

Antes de iniciar a análise, exibir uma confirmação de que o usuário possui os direitos ou autorização necessários para processar a mídia.

Não tratar a disponibilidade técnica de download como autorização jurídica. O usuário é responsável por possuir permissão para utilizar o conteúdo. Armazenar a URL original e a confirmação de autorização associada ao projeto.

---

## 5. Experiência do usuário (UX)

### 5.1 Tela inicial

A tela inicial deve apresentar uma área central simples:

- Campo para colar URL.
- Botão para selecionar/enviar arquivo.
- Botão principal: **Gerar cortes**.
- Texto auxiliar informando os formatos e fontes suportados.
- Link para configurações avançadas.

Não exibir configurações técnicas complexas por padrão.

### 5.2 Configuração do processamento

Permitir configurar:

| Configuração | Padrão inicial | Opções |
|---|---:|---|
| Quantidade de cortes | 5 | 1–20 |
| Duração mínima | 20 s | 10–90 s |
| Duração ideal | 40 s | 15–120 s |
| Duração máxima | 60 s | 20–180 s |
| Proporção | 9:16 | 9:16, 1:1, 16:9 |
| Idioma da legenda | Automático | Automático, Português, Inglês, Espanhol etc. |
| Enquadramento | Fundo desfocado | Fundo desfocado, corte central, ajustar à tela |
| Legenda | Dinâmica | Dinâmica, simples, sem legenda |
| Estilo de legenda | Alto contraste | Presets configuráveis |
| Ordenação | Maior potencial | Potencial, cronológica |

Os valores são defaults de produto, não garantias de duração ideal para todas as plataformas.

### 5.3 Tela de processamento

Exibir progresso por etapa, sem inventar uma porcentagem quando o worker não fornecer progresso real:

1. Validando origem.
2. Obtendo mídia.
3. Extraindo áudio e metadados.
4. Transcrevendo conteúdo.
5. Analisando momentos.
6. Gerando cortes.
7. Renderizando legendas.
8. Finalizando arquivos.

Exibir status geral, etapa atual, mensagem de erro quando necessário e opção de cancelar.

### 5.4 Tela de resultados

Cada corte deve aparecer em um card contendo:

- Player de prévia.
- Número/posição no ranking.
- Título sugerido.
- Início e fim no vídeo original.
- Duração.
- Pontuação de seleção (com explicação, sem fingir ser uma probabilidade científica).
- Motivo da seleção.
- Texto/transcrição do corte.
- Botão para baixar MP4.
- Botão para baixar legenda SRT.
- Botão para editar legenda.
- Botão para ajustar início/fim.
- Botão para regenerar o vídeo.

A interface deve permitir assistir antes de baixar. Não considerar a primeira seleção automática como definitiva.

### 5.5 Edição simples do corte

Permitir:

- Ajustar início/fim em segundos ou por controles de timeline simples.
- Editar palavras e pontuação da transcrição.
- Escolher preset de legenda.
- Alternar entre fundo desfocado, corte central e ajuste completo.
- Regenerar apenas o corte alterado, sem reprocessar o vídeo inteiro.

### 5.6 Radar de Tendências — painel de descoberta

Criar uma área própria no menu principal chamada **Radar de Tendências**. Ela deve permitir encontrar vídeos que estejam ganhando tração, analisar rapidamente seus dados públicos disponíveis e encaminhar o link diretamente ao Motor de Cortes.

A tela deve ter:

- Grade visual de cards com thumbnail, título, plataforma, criador/canal, data de publicação e métricas disponíveis.
- Filtros por plataforma, país/região, nicho/tema, idioma, período e tipo de conteúdo.
- Ordenação por tendência estimada, crescimento de visualizações, engajamento disponível, visualizações totais ou publicação mais recente.
- Campo de busca por palavra-chave/assunto e filtros rápidos de nicho.
- Identificação da fonte e do horário da última atualização dos dados.
- Ações por vídeo: **Copiar link**, **Abrir na plataforma** e **Gerar cortes**.
- Ação em destaque no card para enviar o vídeo ao Motor de Cortes com a URL já preenchida. O usuário ainda deve confirmar direitos/autorização e o backend precisa validar se a origem pode ser processada.
- Paginação ou carregamento incremental, estados de carregamento, erro, feed vazio, quota excedida e dados desatualizados.

O painel não deve afirmar que lista literalmente todos os vídeos em alta da internet. Deve apresentar os resultados obtidos pelas fontes habilitadas, com cobertura claramente identificada por plataforma, região, assunto e janela temporal. A especificação técnica completa do módulo está na seção 22.


### 5.7 Radar de Notícias — notícias em alta

Dentro do Radar de Tendências, adicionar uma segunda aba chamada **Notícias em alta**. Não misturar notícias com cards de vídeos, pois são entidades e métricas diferentes.

Cada card de notícia deve apresentar:

- Manchete original, veículo/editor e horário/data de publicação.
- Resumo curto produzido pelo sistema, claramente identificado como resumo por IA.
- Tema/categoria, país/região e entidades citadas, quando identificáveis.
- Indicador de cobertura: número de fontes independentes encontradas ou evolução da frequência de cobertura, quando a fonte de dados oferecer esse sinal.
- Selo de contexto: “Em desenvolvimento”, “Cobertura crescente”, “Múltiplas fontes” ou “Fonte única”, conforme os dados comprováveis.
- Links para abrir as matérias originais e uma lista de fontes relacionadas.
- Ação **Criar vídeo animado** para encaminhar o assunto ao Studio IA.

Filtros: Brasil/mundo, estado ou região somente quando houver dado confiável, categoria (tecnologia, negócios, política, economia, ciência, esportes, entretenimento, saúde pública e outras), período e ordenação por recência/crescimento de cobertura.

O feed deve separar claramente o horário de publicação do artigo, o horário da coleta pelo AutoClips AI e, quando houver, o intervalo no qual a cobertura cresceu. Não declarar que uma notícia é verdadeira apenas porque aparece em diversas páginas; fontes podem replicar o mesmo despacho. O sistema deve agrupar republicações e distinguir fontes editoriais independentes.

### 5.8 Studio IA — criação de vídeos animados

Criar um módulo separado no menu chamado **Studio IA**. Seu objetivo é produzir vídeos curtos explicativos em formato de animação a partir de:

1. Uma notícia selecionada no Radar.
2. Um vídeo selecionado no Radar, usando somente informações e materiais que o usuário esteja autorizado a processar.
3. Um link, texto ou tema inserido manualmente pelo usuário.
4. Um resumo/transcrição de conteúdo próprio ou autorizado.

O usuário deverá escolher ou aceitar as configurações iniciais:

- Tema/origem e objetivo do vídeo (explicar, resumir, contextualizar, contar uma história, apresentar curiosidade).
- Duração desejada (por exemplo: 30, 45, 60 ou 90 segundos).
- Estilo visual: cartoon 2D, motion graphics, recorte/paper cut, quadro branco, infográfico animado ou 3D estilizado, conforme os renderizadores/provedores disponíveis.
- Formato: 9:16 por padrão, com 1:1 e 16:9 como opções.
- Tom da narração: informativo, descontraído, documental ou outro preset configurado.
- Voz/idioma, identidade visual, paleta e personagem recorrente, quando suportados.

Fluxo visual: **Selecionar assunto → Conferir fontes → Gerar roteiro → Revisar roteiro → Gerar storyboard → Pré-visualizar cenas → Renderizar vídeo → Revisar e exportar**.

A interface precisa mostrar roteiro, cenas, narração, fontes utilizadas e estimativa de custo antes de iniciar geração externa paga. O usuário pode regenerar uma cena isolada, editar o texto da narração e trocar o estilo sem refazer todo o projeto.

A primeira versão deve entregar uma animação explicativa baseada em ilustrações/elementos gráficos com movimentos, transições, zooms, textos, narração e legendas. O modo com cenas inteiras geradas por IA de vídeo deve ser opcional, pois seu custo e latência são significativamente diferentes.

---

## 6. Pipeline de processamento

O processamento deve ser executado em background. A requisição HTTP não pode ficar aberta durante a análise e renderização de vídeos longos.

### Etapa 1 — Criar projeto e validar origem

- Receber URL ou arquivo.
- Validar formato, domínio, tamanho e duração quando possível.
- Criar um registro de projeto.
- Criar job com status `queued`.
- Publicar o job na fila.

### Etapa 2 — Obter mídia

- Executar o adaptador da origem.
- Recuperar metadados: título, duração, formato, resolução, taxa de quadros e tamanho.
- Salvar a mídia original em diretório temporário privado.
- Registrar origem, nome do arquivo, hash e metadados.
- Em caso de falha, registrar código interno e mensagem segura para o usuário.

### Etapa 3 — Inspecionar e normalizar

Usar `ffprobe` para obter os streams e metadados. Não assumir que todo vídeo possui áudio, vídeo, FPS constante ou orientação padrão.

Extrair áudio para um formato adequado ao motor de transcrição (por exemplo, WAV mono/16 kHz), mantendo o arquivo original sem alteração.

Gerar também thumbnails de baixa resolução para prévias, quando necessário.

### Etapa 4 — Transcrever

Motor padrão: `faster-whisper` local.

Configurações conceituais:

- Idioma: detecção automática por padrão; permitir forçar idioma.
- Timestamps por palavra habilitados.
- VAD habilitado para evitar processar longos intervalos sem fala.
- Modelo configurável por variável de ambiente.
- CPU/GPU detectada pelo backend, sem assumir placa NVIDIA disponível.

Configuração de execução sugerida:

```python
segments, info = model.transcribe(
    audio_path,
    language=language_or_none,
    word_timestamps=True,
    vad_filter=True,
    condition_on_previous_text=False,
)
```

Ajustar parâmetros após testar vídeos em português brasileiro. Salvar a transcrição estruturada, incluindo:

- Idioma detectado.
- Texto completo.
- Segmentos.
- Palavras com `start`, `end`, texto e confiança quando disponível.
- Metadados do modelo e parâmetros usados.

Não perder timestamps ao salvar ou serializar a transcrição.

### Etapa 5 — Analisar cenas e sinais audiovisuais

Usar `PySceneDetect` opcionalmente para localizar mudanças visuais de cena. Essa detecção identifica transições visuais; ela **não** determina sozinha quais são os melhores momentos para redes sociais.

Extrair sinais complementares:

- Intervalos sem fala e pausas longas.
- Energia/volume relativo do áudio.
- Mudanças abruptas de energia.
- Densidade de fala e velocidade aproximada.
- Mudança de cena.
- Presença de imagem útil e qualidade do enquadramento.

Esses sinais são auxiliares. Não concluir que grito, volume alto ou corte de câmera significa conteúdo interessante.

### Etapa 6 — Gerar candidatos a cortes

Criar janelas candidatas com base em frases e blocos de sentido, não apenas em janelas fixas.

Regras:

- Preferir iniciar próximo do começo de uma frase ou de uma pergunta.
- Preferir terminar após uma resposta, conclusão ou frase completa.
- Não iniciar no meio de uma palavra.
- Não encerrar no meio de uma frase.
- Adicionar pequena margem antes/depois da fala quando necessário.
- Respeitar a duração mínima e máxima configurada.
- Evitar candidatos que dependam de contexto muito distante.
- Evitar longos trechos com silêncio.
- Unir frases consecutivas quando formarem uma ideia única.
- Separar assuntos quando houver transição clara.

### Etapa 7 — Classificar e pontuar candidatos

A seleção deve combinar análise semântica e sinais objetivos.

**Análise semântica (preferencial):** enviar blocos de transcrição para um provedor LLM e solicitar uma saída JSON estruturada com:

- `candidate_start` e `candidate_end`.
- `hook`: existe uma abertura que desperta interesse?
- `standalone_context`: o trecho é compreensível isoladamente?
- `completeness`: a ideia tem desenvolvimento e conclusão?
- `specificity`: o trecho tem informação concreta?
- `emotional_or_reaction_value`: existe reação ou emoção contextualizada?
- `novelty`: o conteúdo apresenta algo inesperado ou pouco óbvio?
- `reason`: justificativa curta.
- `suggested_title`: título curto, sem inventar afirmações que não estejam no vídeo.

A saída do LLM deve ser validada por schema. O modelo pode sugerir timestamps, mas os limites finais devem ser ajustados usando a transcrição com timestamps reais.

**Modo sem LLM:** aplicar pontuação heurística baseada em estrutura de pergunta/resposta, marcadores de conclusão, densidade de conteúdo, pausas, duração, repetição e presença de frases independentes. O modo sem LLM deve funcionar, mas a qualidade semântica será inferior em casos complexos.

**Pontuação inicial configurável (0–100):**

| Sinal | Peso inicial |
|---|---:|
| Gancho e abertura interessante | 25 |
| Clareza e compreensão sem contexto externo | 20 |
| Ideia completa / conclusão | 20 |
| Informação concreta / valor prático | 15 |
| Originalidade ou reação relevante | 10 |
| Qualidade audiovisual e fluidez | 10 |

Os pesos devem ficar em configuração, e não espalhados no código. O score é um ranking interno, não uma chance percentual de viralizar.

**Deduplicação:** candidatos com sobreposição temporal excessiva ou conteúdo praticamente igual devem ser agrupados/descartados. Aplicar uma janela mínima entre cortes, configurável.

**Ranking:** ordenar por score, selecionar o número solicitado e, opcionalmente, distribuir os cortes ao longo do vídeo para evitar que todos venham do mesmo minuto.

### Etapa 8 — Ajustar limites com timestamps

Para cada candidato selecionado:

1. Localizar palavras próximas ao início/fim propostos.
2. Ajustar para limites de frase.
3. Preservar o contexto mínimo necessário.
4. Evitar silêncio desnecessário no começo/fim.
5. Confirmar duração final.
6. Rejeitar trechos cuja transcrição seja vazia ou inválida.

Guardar os timestamps absolutos no vídeo original e os timestamps relativos dentro do corte.

### Etapa 9 — Renderizar o corte

Usar FFmpeg para recortar, redimensionar, compor fundo, normalizar áudio quando solicitado e renderizar legendas.

Preset inicial de saída:

- MP4.
- H.264 (libx264).
- Áudio AAC.
- 1080 × 1920 para 9:16.
- 30 FPS, respeitando configurações de saída.
- `yuv420p` para ampla compatibilidade.
- CRF configurável (ex.: 20–23 como ponto de partida).
- Preset de codificação configurável conforme velocidade/qualidade.

O valor de bitrate, CRF e FPS deve ser testado em amostras reais. Não reencodar o arquivo original desnecessariamente.

### Etapa 10 — Gerar legendas e finalizar

- Criar SRT para download e compatibilidade.
- Criar ASS para legendas estilizadas e renderização com FFmpeg.
- Gerar MP4 com legenda queimada (burn-in), quando o usuário escolher esse modo.
- Salvar logs, metadados, duração do processamento e caminhos dos artefatos.
- Atualizar status para `completed` somente depois de validar a existência e integridade dos arquivos.

---

## 7. Motor de seleção dos melhores momentos

### 7.1 Princípio

A unidade central de análise é a ideia falada, não o minuto do vídeo. O sistema deve detectar unidades semânticas por frases, pausas, perguntas, respostas e mudanças de tópico.

### 7.2 Exemplos de características positivas

- Uma pergunta intrigante seguida de uma resposta que resolve a pergunta.
- Uma afirmação forte que é explicada logo depois.
- Uma dica acionável com resultado ou exemplo.
- Uma história curta com contexto mínimo e conclusão.
- Um contraste entre expectativa e realidade.
- Uma reação espontânea cujo contexto está presente no próprio corte.

### 7.3 Características negativas

- Introdução longa sem informação relevante.
- Trecho dependente de algo que foi dito muitos minutos antes.
- Frase interrompida pelo início/fim do corte.
- Repetição da mesma ideia.
- Silêncio extenso sem função narrativa.
- Conversa interna ou assunto sem contexto.
- Trecho cuja transcrição tenha baixa confiabilidade.
- Corte curto demais para transmitir uma ideia ou longo demais sem progressão.

### 7.4 Tipos de corte

O usuário poderá escolher uma intenção:

- `balanced`: melhor equilíbrio entre clareza, interesse e duração.
- `educational`: prioriza explicações, conceitos, dicas e tutoriais.
- `storytelling`: prioriza narrativas e histórias.
- `funny_reaction`: prioriza humor e reações.
- `opinion`: prioriza opiniões, argumentos e debates.
- `highlights`: prioriza momentos fortes independentemente do tipo.

No MVP, esses modos podem alterar os pesos e as instruções de classificação, sem exigir modelos separados.

---

## 8. Legendas automáticas

As legendas são um recurso central do produto e não um detalhe do renderizador.

### 8.1 Requisitos

- Sincronização por palavra ou pequenos grupos de palavras.
- Português brasileiro com pontuação revisável.
- No máximo duas linhas por vez.
- Quebra de linha por tamanho e sentido, evitando separar expressões de forma ruim.
- Margem segura nas bordas do vídeo.
- Alto contraste entre texto e imagem.
- Fonte legível em tela de celular.
- Destaque visual opcional para a palavra atual ou palavras-chave.
- Possibilidade de editar texto, estilo, posição e velocidade.

### 8.2 Presets iniciais

Criar três estilos:

1. **Clean:** fonte branca, contorno/sombra escura, tamanho médio, sem animação forte.
2. **Dynamic:** palavras destacadas por tempo, ênfase em palavras selecionadas e animação discreta.
3. **Bold:** fonte maior, alto contraste, poucas palavras por bloco.

Não depender de fontes proprietárias. Utilizar fontes licenciadas adequadamente e incluir instruções para instalação local.

### 8.3 Sincronização

Usar timestamps das palavras do `faster-whisper`. Converter os tempos absolutos da transcrição para tempos relativos ao início do corte:

```text
relative_start = word.start - clip.start
relative_end   = word.end   - clip.start
```

Ignorar palavras fora dos limites do corte e corrigir valores negativos por arredondamento/ajuste de margem.

### 8.4 Formatos

- `.srt`: formato simples para download e compatibilidade.
- `.ass`: estilo avançado, posicionamento e realce de palavras.
- MP4 com legenda queimada: saída principal quando o usuário solicitar vídeo pronto para postagem.

A transcrição editada pelo usuário precisa ser a fonte usada para regenerar SRT/ASS e o MP4.

---

## 9. Enquadramento vertical e layout

### 9.1 Problema

Vídeos de lives e podcasts normalmente são horizontais. Um recorte central simples pode cortar rostos, telas compartilhadas ou elementos importantes.

### 9.2 Modos de enquadramento do MVP

**A. Fundo desfocado (padrão)**

- Criar uma camada de fundo ampliada para preencher 9:16.
- Aplicar desfoque e escurecimento leve.
- Colocar o vídeo original ajustado por inteiro na camada frontal.
- Preservar o conteúdo original sem cortar pessoas ou elementos laterais.

**B. Corte central**

- Preencher a tela 9:16 com corte central.
- Disponibilizar para vídeos cujo assunto principal já esteja centralizado.

**C. Ajustar à tela**

- Mostrar o vídeo inteiro com áreas vazias/letterbox conforme necessário.

### 9.3 Evolução: enquadramento inteligente

Planejar um componente `SmartCropService` independente. Futuramente poderá detectar rosto/pessoa/objeto de interesse e acompanhar a posição ao longo do clipe. Não bloquear o MVP aguardando rastreamento avançado.

---

## 10. Arquitetura técnica

### 10.1 Stack proposta

| Camada | Tecnologia | Responsabilidade |
|---|---|---|
| Frontend | React + TypeScript + Vite | Interface, player, configurações e resultados |
| UI | Tailwind CSS + componentes acessíveis | Design system e responsividade |
| Backend | Python + FastAPI | API, autenticação, validação e orquestração |
| Fila | Redis + Celery | Jobs longos e execução em background |
| Banco | PostgreSQL | Projetos, jobs, transcrições e cortes |
| Armazenamento local | Sistema de arquivos privado | Vídeos temporários e resultados no modo local |
| Armazenamento cloud | Supabase Storage ou S3 compatível | Arquivos no modo hospedado |
| Transcrição | faster-whisper | Texto, VAD e timestamps por palavra |
| Edição | FFmpeg / ffprobe | Corte, conversão, composição e legendas |
| Cena visual | PySceneDetect (opcional) | Identificação de transições visuais |
| Download | yt-dlp por adaptador | Ingestão de fontes compatíveis |
| IA semântica | Interface de provedores | Classificação, justificativa e títulos sugeridos |
| Radar de Tendências | Serviço próprio + conectores por plataforma | Descoberta, normalização, cache e ranking de vídeos em alta |
| Radar de Notícias | Serviço de notícias + adaptadores RSS/API | Descoberta de manchetes, agrupamento de matérias e sinais de cobertura |
| Studio IA | Orquestrador de roteiro/storyboard + renderizador | Criação de vídeos explicativos animados |
| Motion graphics | FFmpeg + SVG/PNG + composição por cenas | Animação econômica de ilustrações, textos e elementos gráficos |
| Narração | Piper TTS local ou provedor TTS opcional | Voz sintetizada e geração de áudio por cena |
| Vídeo generativo | Adaptadores opcionais (ex.: Veo, quando habilitado) | Geração de cenas curtas por IA, com orçamento e quota controlados |

### 10.2 Diretriz de hospedagem

A aplicação deve funcionar inicialmente em modo local, com backend, worker, Redis e arquivos no próprio ambiente. Isso reduz custo de armazenamento e evita enviar todo vídeo para um serviço externo.

Para futura hospedagem:

- Separar API e worker.
- Utilizar storage privado para originais e resultados.
- Utilizar URLs temporárias/assinadas para download.
- Não servir arquivos privados diretamente por diretórios públicos.
- Manter o banco com metadados e caminhos/keys dos arquivos.

Não assumir que uma plataforma serverless é adequada para transcodificação pesada e jobs longos. O worker deve executar em ambiente com FFmpeg, memória, CPU/GPU e armazenamento temporário suficientes.

### 10.3 IA desacoplada

Criar interface de classificação:

```python
class ClipScoringProvider(Protocol):
    async def score_candidates(
        self,
        transcript: Transcript,
        candidates: list[ClipCandidate],
        intent: ClipIntent,
    ) -> list[ScoredCandidate]: ...
```

Provedores previstos:

- `HeuristicScoringProvider`: padrão sem dependência de API externa.
- `GeminiScoringProvider`: opcional, ativado por chave de API.
- `OpenAIScoringProvider`: opcional, ativado por chave de API.
- `OllamaScoringProvider`: opcional para modelos locais, se houver recursos de máquina.

O MVP de cortes e a primeira versão do Studio IA não podem exigir uma API paga para funcionar. A chave de API, quando utilizada, deve existir apenas no backend e nunca ser enviada ao navegador.

Criar interfaces separadas para:

```python
class ScriptGenerationProvider(Protocol):
    async def create_script(self, brief: "AnimationBrief", sources: list["SourceReference"]) -> "AnimationScript": ...

class ImageGenerationProvider(Protocol):
    async def generate_image(self, prompt: str, *, style: str, aspect_ratio: str) -> "GeneratedAsset": ...

class VideoGenerationProvider(Protocol):
    async def generate_scene(self, prompt: str, *, duration_seconds: int, aspect_ratio: str, reference_assets: list[str]) -> "GeneratedAsset": ...

class TextToSpeechProvider(Protocol):
    async def synthesize(self, text: str, *, voice: str, language: str) -> "AudioAsset": ...
```

Provedores iniciais:

- `TemplateScriptProvider`: cria estrutura de roteiro com templates e regras locais; fallback sem API.
- `GeminiScriptProvider` ou outro LLM provider opcional: roteiro, resumo e storyboard, sempre com fontes anexadas ao contexto.
- `LocalMotionGraphicsRenderer`: caminho padrão, compõe ilustrações, SVG, textos, movimentos, narração e legendas por FFmpeg.
- `PiperTTSProvider`: narração local quando a voz/modelo instalado atender à qualidade necessária.
- `GeminiImageProvider` ou outro gerador de imagens: opcional para ilustrações originais.
- `GeminiVeoVideoProvider`: integração opcional de geração de cenas; nunca assumir nível gratuito, disponibilidade permanente ou custo fixo.

O sistema deve separar **geração de assets** de **composição final**. Se uma API de vídeo falhar ou atingir orçamento, o projeto deverá poder continuar pelo renderizador local usando imagens estáticas animadas/motion graphics, ou pausar e pedir decisão ao usuário.

Não presumir que uma assinatura de aplicativo de IA inclua créditos de API. Custos e limites são os do produto de API efetivamente conectado e devem ser configuráveis.

---

## 11. Estrutura de pastas sugerida

```text
autoclips-ai/
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   │   ├── upload/
│   │   │   ├── processing/
│   │   │   ├── clip-card/
│   │   │   ├── video-player/
│   │   │   ├── caption-editor/
│   │   │   ├── trends/
│   │   │   │   ├── video-card/
│   │   │   │   └── news-card/
│   │   │   └── animation/
│   │   │       ├── script-editor/
│   │   │       ├── storyboard-editor/
│   │   │       ├── scene-card/
│   │   │       └── cost-confirmation/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── hooks/
│   │   ├── types/
│   │   └── styles/
│   └── package.json
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   │   ├── ingestion/
│   │   │   ├── media/
│   │   │   ├── transcription/
│   │   │   ├── analysis/
│   │   │   ├── clipping/
│   │   │   ├── captions/
│   │   │   ├── rendering/
│   │   │   ├── trends/
│   │   │   ├── news/
│   │   │   ├── animation/
│   │   │   ├── storyboard/
│   │   │   ├── voice/
│   │   │   └── storage/
│   │   ├── providers/
│   │   │   ├── scoring/
│   │   │   ├── media_sources/
│   │   │   └── trend_sources/
│   │   ├── tasks/
│   │   ├── workers/
│   │   └── main.py
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
│
├── storage/
│   ├── originals/
│   ├── audio/
│   ├── previews/
│   ├── clips/
│   ├── captions/
│   ├── news_cache/
│   ├── animation_projects/
│   ├── storyboards/
│   ├── generated_images/
│   ├── generated_scenes/
│   ├── voiceovers/
│   └── temp/
│
├── docs/
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

Os diretórios `storage/` devem ser privados e ignorados pelo Git. Não versionar vídeos, áudios, legendas geradas ou chaves.

---

## 12. Modelo de dados inicial

Pode-se iniciar com SQLAlchemy + PostgreSQL. Para desenvolvimento local, SQLite pode ser usado temporariamente se a fila/concorrência não depender dele. Manter os modelos compatíveis com PostgreSQL.

### 12.1 `projects`

- `id` UUID, PK.
- `user_id` UUID nullable enquanto não existir autenticação.
- `title` string.
- `source_type` enum: `url`, `upload`.
- `source_url` text nullable.
- `source_filename` string nullable.
- `rights_confirmed` boolean.
- `created_at`, `updated_at`.

### 12.2 `media_assets`

- `id` UUID, PK.
- `project_id` FK.
- `asset_type`: `original`, `audio`, `thumbnail`, `clip`, `caption`.
- `storage_key` string.
- `mime_type` string.
- `size_bytes` bigint.
- `duration_seconds` float nullable.
- `metadata_json` JSONB.
- `checksum_sha256` string nullable.
- `created_at`.

### 12.3 `processing_jobs`

- `id` UUID, PK.
- `project_id` FK.
- `status`: `queued`, `downloading`, `inspecting`, `transcribing`, `analyzing`, `rendering`, `completed`, `failed`, `cancelled`.
- `current_stage` string nullable.
- `progress` float nullable (0–100 somente quando houver progresso real).
- `error_code` string nullable.
- `error_message` text nullable, sem dados sensíveis.
- `started_at`, `finished_at`, `created_at`.

### 12.4 `transcripts`

- `id` UUID, PK.
- `project_id` FK.
- `language` string.
- `full_text` text.
- `segments_json` JSONB (segmentos e palavras com timestamps).
- `provider` string.
- `model_name` string.
- `created_at`, `updated_at`.

### 12.5 `clips`

- `id` UUID, PK.
- `project_id` FK.
- `transcript_id` FK nullable.
- `rank` integer.
- `start_seconds` float.
- `end_seconds` float.
- `duration_seconds` float.
- `score` float.
- `score_breakdown_json` JSONB.
- `selection_reason` text.
- `suggested_title` string.
- `transcript_text` text.
- `render_status` enum.
- `video_asset_id` FK nullable.
- `subtitle_asset_id` FK nullable.
- `created_at`, `updated_at`.

### 12.6 Índices e integridade

- Índices por `project_id`, `status`, `created_at`.
- Validar `end_seconds > start_seconds`.
- Validar `duration_seconds` coerente com início/fim.
- Impedir dois jobs ativos idênticos para o mesmo projeto, quando aplicável.
- Garantir que o usuário só acesse projetos e arquivos de sua propriedade.

### 12.7 `trend_sources`

- `id` UUID, PK.
- `platform` enum/string: `youtube`, `tiktok`, `instagram`, `external`.
- `provider_name` string (por exemplo, `youtube_data_api`).
- `status` enum: `active`, `needs_credentials`, `restricted`, `disabled`, `error`.
- `region_code` string nullable.
- `last_sync_at` timestamp nullable.
- `last_error_code` string nullable.
- `configuration_json` JSONB sem segredos.
- `created_at`, `updated_at`.

### 12.8 `trending_videos`

- `id` UUID, PK.
- `source_id` FK para `trend_sources`.
- `platform_video_id` string.
- `canonical_url` text.
- `title` text.
- `description` text nullable.
- `creator_name` string nullable.
- `creator_id` string nullable.
- `thumbnail_url` text nullable.
- `published_at` timestamp nullable.
- `duration_seconds` float nullable.
- `region_code` string nullable.
- `category_or_topic` string nullable.
- `available_metrics_json` JSONB (somente métricas realmente retornadas pela fonte).
- `source_rank` integer nullable.
- `trend_score` float nullable (score interno relativo, não métrica oficial da plataforma).
- `trend_score_explanation` text nullable.
- `first_seen_at`, `last_seen_at`, `last_metrics_at`.
- `created_at`, `updated_at`.

Criar chave única por `source_id + platform_video_id` para evitar duplicatas. Não armazenar ou inferir métricas que a plataforma não fornece.

### 12.9 `trend_metric_snapshots`

- `id` UUID, PK.
- `trending_video_id` FK.
- `captured_at` timestamp.
- `views` bigint nullable.
- `likes` bigint nullable.
- `comments` bigint nullable.
- `shares` bigint nullable.
- `other_metrics_json` JSONB.

Snapshots permitem calcular crescimento entre coletas. Não substituir o histórico por uma única métrica atual. Aplicar retenção configurável para não acumular dados indefinidamente.


### 12.10 `news_sources`

- `id` UUID, PK.
- `provider_name` string (por exemplo, `gdelt_doc`, `publisher_rss`, `newsapi`).
- `source_kind` enum/string: `aggregator`, `publisher`, `rss`, `api`.
- `publisher_name` string nullable.
- `base_url` text.
- `status` enum: `active`, `needs_credentials`, `restricted`, `disabled`, `error`.
- `terms_checked_at` timestamp nullable.
- `last_sync_at` timestamp nullable.
- `configuration_json` JSONB sem segredos.
- `created_at`, `updated_at`.

### 12.11 `news_articles`

- `id` UUID, PK.
- `source_id` FK para `news_sources`.
- `external_id` string nullable.
- `canonical_url` text.
- `title` text.
- `publisher_name` string.
- `author_name` string nullable.
- `language` string nullable.
- `country_code` string nullable.
- `published_at` timestamp nullable.
- `discovered_at` timestamp.
- `description_or_excerpt` text nullable, limitado ao conteúdo permitido pela fonte/licença.
- `image_url` text nullable (usar apenas quando os termos permitirem exibição).
- `content_hash` string nullable.
- `cluster_id` FK nullable.
- `created_at`, `updated_at`.

### 12.12 `news_clusters`

- `id` UUID, PK.
- `canonical_topic` text.
- `summary` text nullable (resumo gerado por IA, não texto integral da matéria).
- `category` string nullable.
- `country_code` string nullable.
- `first_seen_at`, `last_seen_at`.
- `coverage_score` float nullable (sinal interno explicável).
- `coverage_explanation` text nullable.
- `verification_status` enum: `unreviewed`, `single_source`, `multi_source`, `conflicting_reports`, `reviewed`.
- `source_count` integer default 0.
- `created_at`, `updated_at`.

### 12.13 `news_coverage_snapshots`

- `id` UUID, PK.
- `cluster_id` FK.
- `captured_at` timestamp.
- `article_count` integer nullable.
- `distinct_publisher_count` integer nullable.
- `provider_volume_signal` float nullable.
- `metadata_json` JSONB.

Guardar apenas dados agregados necessários ao cálculo. Não inferir número de leitores, visualizações ou engajamento social quando a fonte não fornecer esses dados.

### 12.14 `animation_projects`

- `id` UUID, PK.
- `user_id` UUID nullable enquanto não existir autenticação.
- `title` string.
- `input_type` enum: `news_cluster`, `trending_video`, `url`, `text`, `transcript`.
- `news_cluster_id` FK nullable.
- `trending_video_id` FK nullable.
- `brief_text` text nullable.
- `objective` string.
- `visual_style` string.
- `aspect_ratio` string default `9:16`.
- `target_duration_seconds` integer.
- `language` string.
- `voice_preset` string nullable.
- `status` enum: `draft`, `researching`, `script_ready`, `storyboard_ready`, `generating_assets`, `rendering`, `review`, `completed`, `failed`, `cancelled`.
- `budget_limit_usd` numeric nullable.
- `estimated_cost_usd` numeric nullable.
- `actual_cost_usd` numeric nullable.
- `rights_confirmed` boolean.
- `created_at`, `updated_at`.

### 12.15 `animation_scenes`

- `id` UUID, PK.
- `animation_project_id` FK.
- `scene_index` integer.
- `duration_seconds` float.
- `narration_text` text.
- `visual_description` text.
- `on_screen_text` text nullable.
- `transition` string nullable.
- `asset_status` enum: `pending`, `generated`, `failed`, `manual`.
- `render_status` enum: `pending`, `rendered`, `failed`.
- `asset_ids_json` JSONB.
- `created_at`, `updated_at`.

### 12.16 `source_references` e `generated_assets`

`source_references` deve associar notícia/vídeo/afirmação a URL original, editor/fonte, título, data de publicação e trecho/metadata efetivamente usado. Guardar a proveniência de cada afirmação relevante do roteiro. `generated_assets` deve registrar tipo (`image`, `video_scene`, `audio`, `svg`, `subtitle`, `final_video`), provider/model, prompt seguro, storage key, duração, dimensões, custo, estado e relação com projeto/cena.

Índices obrigatórios: `cluster_id`, `published_at`, `discovered_at`, `animation_project_id`, `status`, `scene_index`, `created_at`. Definir cascatas de exclusão para assets temporários e preservar apenas os registros de auditoria necessários.

---

## 13. API REST inicial

Prefixo: `/api/v1`.

### Projetos e origem

- `POST /projects` — cria projeto a partir de URL ou arquivo já enviado.
- `POST /sources/validate` — valida URL e retorna metadados básicos sem baixar o vídeo inteiro quando possível.
- `POST /projects/{project_id}/upload` — recebe ou finaliza upload.
- `GET /projects` — lista projetos.
- `GET /projects/{project_id}` — detalhe do projeto.
- `DELETE /projects/{project_id}` — exclui projeto e solicita limpeza dos arquivos relacionados.

### Processamento

- `POST /projects/{project_id}/process` — cria job de processamento.
- `GET /jobs/{job_id}` — status e etapa atual.
- `GET /jobs/{job_id}/events` — eventos de progresso via SSE.
- `POST /jobs/{job_id}/cancel` — solicita cancelamento seguro.

### Radar de Tendências

- `GET /trends/videos` — lista vídeos descobertos, com filtros por plataforma, região, tema, período e ordenação.
- `GET /trends/videos/{trend_video_id}` — detalhe, métricas disponíveis, fonte e última atualização.
- `POST /trends/refresh` — solicita atualização de uma ou mais fontes habilitadas; deve respeitar cache, rate limits e quotas.
- `GET /trends/sources` — lista conectores, status e cobertura habilitada sem expor credenciais.
- `GET /trends/news` — lista clusters de notícias em alta com filtros por região, categoria, período e cobertura.
- `GET /trends/news/{cluster_id}` — detalhe do assunto, resumo, matérias relacionadas e fontes originais.
- `POST /trends/news/refresh` — atualiza fontes de notícia respeitando cache e limites.
- `POST /trends/news/{cluster_id}/create-animation` — cria rascunho de animação a partir de um assunto, sem iniciar custos externos automaticamente.
- `POST /trends/videos/{trend_video_id}/create-project` — cria projeto para processamento usando a URL canônica do vídeo e retorna o projeto/job criado, mantendo a confirmação de direitos/autorização no fluxo de processamento.

`GET /trends/videos` deve aceitar parâmetros como `platform`, `region`, `topic`, `published_after`, `sort`, `page` e `page_size`. A ordenação `trend` deve usar um score interno explicável, e não ser apresentada como ranking oficial universal.

### Studio IA / animações

- `POST /animations` — cria projeto a partir de tema, texto, notícia ou vídeo selecionado.
- `GET /animations` — lista projetos de animação.
- `GET /animations/{animation_id}` — retorna estado, roteiro, fontes, storyboard e custos.
- `POST /animations/{animation_id}/research` — prepara o contexto factual usando as fontes associadas.
- `POST /animations/{animation_id}/script` — gera roteiro estruturado.
- `PATCH /animations/{animation_id}/script` — salva roteiro revisado pelo usuário.
- `POST /animations/{animation_id}/storyboard` — cria cenas e prompts visuais.
- `PATCH /animations/{animation_id}/scenes/{scene_id}` — edita texto, duração ou descrição de cena.
- `POST /animations/{animation_id}/estimate-cost` — estima custos externos antes da geração.
- `POST /animations/{animation_id}/generate-assets` — solicita geração de imagens/cenas/voz após confirmação de orçamento.
- `POST /animations/{animation_id}/render` — compõe cenas, narração e legendas.
- `GET /animations/{animation_id}/download` — disponibiliza arquivo final autorizado.
- `POST /animations/{animation_id}/cancel` — cancela tarefas ainda não concluídas.

### Cortes

- `GET /projects/{project_id}/clips` — lista cortes ordenados.
- `GET /clips/{clip_id}` — detalhe do corte.
- `PATCH /clips/{clip_id}` — altera metadados/timestamps/transcrição.
- `POST /clips/{clip_id}/render` — regenera um corte.
- `GET /clips/{clip_id}/download` — entrega URL temporária ou stream autorizado.
- `GET /clips/{clip_id}/captions` — obtém legenda.
- `PUT /clips/{clip_id}/captions` — salva transcrição/legenda editada.

### Regras da API

- Schemas Pydantic em todas as entradas/saídas.
- Erros padronizados com código interno e mensagem legível.
- Paginação nas listagens.
- Limites de tamanho e duração.
- Não retornar caminhos locais do servidor.
- Não expor chaves, tokens, logs internos ou stack traces ao cliente.
- Repetições de requisição devem ser idempotentes quando possível.

---

## 14. Execução em background e estados

Usar Celery + Redis no projeto inicial.

Requisitos:

- API enfileira o job e responde rapidamente com `job_id`.
- Worker processa uma etapa por vez, atualizando status.
- Tarefas precisam ser idempotentes ou protegidas contra duplicação.
- Configurar timeout, retries e limite de concorrência.
- Não executar vários renders pesados simultaneamente sem limite.
- Permitir cancelamento entre etapas e antes de iniciar novo processo FFmpeg.
- Limpar temporários ao concluir ou falhar, respeitando período de retenção.
- Preservar logs técnicos para diagnóstico.

Estados de referência:

```text
queued
  -> downloading
  -> inspecting
  -> transcribing
  -> analyzing
  -> rendering
  -> completed

Qualquer etapa -> failed
Qualquer etapa não terminal -> cancelled (após confirmação do worker)
```

---

## 15. Variáveis de ambiente

Criar `.env.example` sem valores secretos reais:

```env
APP_ENV=development
APP_BASE_URL=http://localhost:5173
API_BASE_URL=http://localhost:8000

DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/autoclips
REDIS_URL=redis://localhost:6379/0

STORAGE_MODE=local
LOCAL_STORAGE_PATH=./storage
MAX_UPLOAD_SIZE_MB=2048
MAX_SOURCE_DURATION_MINUTES=240
MAX_CONCURRENT_JOBS=1

TRANSCRIPTION_PROVIDER=faster_whisper
WHISPER_MODEL=small
WHISPER_DEVICE=auto
WHISPER_COMPUTE_TYPE=int8
TRANSCRIPTION_LANGUAGE=auto

# Radar de Tendências
YOUTUBE_DATA_API_KEY=
TREND_DEFAULT_REGION=BR
TREND_CACHE_TTL_MINUTES=60
TREND_REFRESH_INTERVAL_MINUTES=120
TREND_MAX_RESULTS_PER_SOURCE=50
TIKTOK_DISCOVERY_ENABLED=false
TIKTOK_BUSINESS_ACCESS_TOKEN=
INSTAGRAM_GRAPH_ENABLED=false
INSTAGRAM_ACCESS_TOKEN=
INSTAGRAM_USER_ID=

# Radar de Notícias
NEWS_PROVIDER=gdelt
NEWS_DEFAULT_REGION=BR
NEWS_CACHE_TTL_MINUTES=30
NEWS_REFRESH_INTERVAL_MINUTES=60
NEWS_MAX_ARTICLES_PER_QUERY=100
NEWSAPI_KEY=
NEWSAPI_ENABLED=false

# Studio IA
ANIMATION_DEFAULT_RENDERER=local_motion_graphics
ANIMATION_DEFAULT_STYLE=cartoon_2d
ANIMATION_MAX_DURATION_SECONDS=90
ANIMATION_REQUIRE_SCRIPT_APPROVAL=true
ANIMATION_DEFAULT_BUDGET_USD=0
ANIMATION_MAX_BUDGET_USD=5
ANIMATION_ALLOW_PAID_GENERATION=false
ANIMATION_STORAGE_RETENTION_DAYS=30

# Narração local/opcional
TTS_PROVIDER=piper
PIPER_EXECUTABLE=
PIPER_MODEL_PATH=
TTS_LANGUAGE=pt_BR

# Imagem/vídeo generativo: opcionais e desligados por padrão
IMAGE_GENERATION_PROVIDER=none
VIDEO_GENERATION_PROVIDER=none
GEMINI_VIDEO_ENABLED=false
GEMINI_VIDEO_MODEL=
GEMINI_IMAGE_MODEL=
VIDEO_GENERATION_PRICE_PER_SECOND_USD=

SCORING_PROVIDER=heuristic
GEMINI_API_KEY=
GEMINI_MODEL=
OPENAI_API_KEY=
OPENAI_TRANSCRIPTION_MODEL=
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=

VIDEO_OUTPUT_WIDTH=1080
VIDEO_OUTPUT_HEIGHT=1920
VIDEO_OUTPUT_FPS=30
VIDEO_OUTPUT_CRF=22
VIDEO_OUTPUT_PRESET=medium
DEFAULT_CLIP_COUNT=5
DEFAULT_CLIP_MIN_SECONDS=20
DEFAULT_CLIP_TARGET_SECONDS=40
DEFAULT_CLIP_MAX_SECONDS=60

LOG_LEVEL=INFO
```

As variáveis `GEMINI_API_KEY`, `OPENAI_API_KEY` e similares são opcionais. Nenhuma chave deve ser incluída no frontend, no Git ou em logs.

---

## 16. Segurança, privacidade e estabilidade

### Segurança de entrada

- Limitar tamanho de arquivo, duração, resolução e número de uploads simultâneos.
- Guardar chaves de APIs de descoberta exclusivamente no backend/secret manager.
- Aplicar cache, rate limit e controle de quota por conector; não permitir que o frontend force chamadas externas ilimitadas.
- Tratar títulos, descrições, nomes de criadores e URLs retornados por APIs como dados não confiáveis; escapar conteúdo na interface.
- Validar novamente a URL canônica quando o usuário clicar em **Gerar cortes**; um vídeo aparecer no Radar não significa que seu download/processamento é autorizado ou tecnicamente permitido.
- Validar extensão e MIME real; não confiar apenas no nome enviado.
- Executar FFmpeg/yt-dlp com argumentos seguros e timeout.
- Isolar diretórios temporários por projeto/job.
- Impedir path traversal ao construir nomes/caminhos.
- Sanitizar nomes de arquivos e títulos exibidos na interface.
- Aplicar rate limit nos endpoints de validação, upload e criação de jobs.
- Não permitir URLs internas ou destinos privados por meio do campo de URL.

### Notícias e conteúdo editorial

- Armazenar manchetes, metadados, excertos e imagens somente nos limites permitidos pelos termos/licenças das fontes.
- Não copiar/republicar o texto integral de matérias no produto ou no vídeo gerado.
- Mostrar veículo, link original, data de publicação e fontes de apoio.
- Separar fatos confirmados, alegações, projeções e pontos ainda não confirmados.
- Em assuntos sensíveis ou em desenvolvimento, exigir revisão humana antes da renderização final.
- Não usar apenas contagem de republicações como prova de confirmação independente.

### Geração sintética e direitos

- Gerar roteiro e recursos visuais originais. Não copiar personagens protegidos, identidade visual de terceiros ou cenas de vídeos alheios sem autorização.
- Não transformar uma notícia em afirmações categóricas quando as fontes indicarem incerteza ou conflito.
- Identificar o conteúdo como vídeo/ilustração gerado por IA quando aplicável, conforme as políticas de publicação relevantes.
- Não clonar voz de pessoa real sem consentimento verificável. Usar vozes licenciadas, sintéticas ou fornecidas pelo usuário com direito de uso.
- Registrar provider, modelo, custos, fontes e prompts para rastreabilidade.
- Não gerar ou manipular conteúdo enganoso que simule registro documental de evento real. Para notícias, preferir ilustração claramente estilizada/animada.
- Exigir confirmação de orçamento antes de cada chamada externa com cobrança; nunca fazer retries ilimitados.

### Privacidade

- Arquivos privados por padrão.
- Não enviar mídia a provedores externos sem que o provedor esteja configurado e o usuário saiba que será utilizado.
- Apresentar no produto quais etapas são locais e quais podem enviar transcrição/áudio a uma API externa.
- Definir política de retenção: originais podem ser apagados após processamento ou mantidos pelo período configurado.
- Excluir arquivos associados quando o projeto for excluído.
- No modo cloud, usar storage privado e links assinados com expiração.

### Estabilidade

- Verificar espaço em disco antes de baixar/renderizar.
- Capturar `stderr` do FFmpeg para logs internos, sem repassar tudo ao usuário.
- Registrar duração e código de saída dos subprocessos.
- Recuperar jobs interrompidos após reinicialização.
- Tratar arquivo sem áudio, duração desconhecida, codec não suportado e transcrição vazia.
- Controlar memória e concorrência dos modelos locais.

---

## 17. Testes e critérios de aceite

### 17.1 Testes automatizados

- Validação de URL/domínio e bloqueio de IP privado.
- Normalização de resultados de diferentes fontes de tendências.
- Deduplicação de vídeos por plataforma/ID/URL canônica.
- Filtros, ordenação, paginação e estados de fonte indisponível/quota excedida.
- Cálculo de crescimento usando snapshots com intervalos reais, sem divisão por zero.
- Normalização de artigos, deduplicação de URLs e agrupamento de notícias.
- Cálculo de cobertura sem tratar republicações como fontes independentes.
- Geração de roteiro com referências e claims vinculados a fontes.
- Estimativa de custo, bloqueio por orçamento e ausência de chamadas pagas por padrão.
- Validação de duração das cenas, composição de timeline e sincronização de narração/legendas.
- Ação de copiar link e criação de projeto a partir de um card do Radar.
- Upload válido e inválido.
- Extração de metadados via ffprobe.
- Normalização de áudio.
- Conversão de timestamps absolutos para relativos.
- Geração de SRT/ASS.
- Ajuste de início/fim de corte.
- Cálculo de score e deduplicação.
- API de jobs e transições de estado.
- Autorização para acessar arquivos e projetos.
- Renderização de vídeo de teste curto.

### 17.2 Testes manuais obrigatórios

Testar pelo menos estes cenários:

1. Podcast com uma pessoa falando por bastante tempo.
2. Entrevista com duas pessoas se alternando.
3. Live de gameplay com fala e áudio do jogo.
4. Vídeo com música e poucas falas.
5. Vídeo em português brasileiro com nomes próprios.
6. Vídeo com ruído, pausas e fala rápida.
7. Vídeo horizontal com pessoa fora do centro.
8. Vídeo vertical já pronto.
9. Link inválido, privado ou incompatível.
10. Arquivo sem faixa de áudio.

### 17.3 Critérios de aceite do MVP

- O usuário consegue informar um link compatível ou enviar arquivo e iniciar o processo.
- O backend executa o trabalho sem manter uma requisição HTTP aberta.
- O usuário acompanha a etapa real do processamento.
- O sistema gera a transcrição com timestamps por palavra.
- O sistema seleciona e ordena candidatos respeitando quantidade e duração configuradas.
- Cada corte começa e termina em limites utilizáveis, sem truncar palavras.
- O sistema gera MP4 vertical e legendas sincronizadas.
- O usuário consegue visualizar, corrigir legenda, ajustar o corte e baixar os arquivos.
- Falhas são comunicadas com mensagens claras.
- Não há chaves secretas expostas nem execução de comandos arbitrários.
- Testes automatizados essenciais passam.
- O Radar apresenta uma aba real de notícias em alta, com fonte original, data e links.
- O usuário consegue criar um rascunho de animação a partir de notícia, vídeo ou tema manual.
- O Studio IA gera roteiro e storyboard estruturados e permite revisão antes do render.
- O modo local gera ao menos uma animação explicativa com elementos gráficos, narração e legendas, sem API paga obrigatória.
- Geração externa paga permanece desligada por padrão e exige estimativa + confirmação de orçamento.
- O vídeo final preserva fontes/referências em tela final, descrição exportável ou arquivo de metadados.

### 17.4 Métrica de qualidade da seleção

Criar conjunto interno de avaliação com vídeos de teste e cortes avaliados manualmente. Registrar:

- `useful`: o trecho tem valor/interesse?
- `standalone`: faz sentido sem assistir ao vídeo inteiro?
- `complete`: a ideia tem começo e conclusão?
- `caption_quality`: a legenda está correta e sincronizada?
- `framing_quality`: o enquadramento preserva o assunto?

Usar essas avaliações para ajustar os pesos de pontuação. Não otimizar apenas para volume de cortes gerados.

---

## 18. Plano de desenvolvimento por fases

### Fase 0 — Auditoria e fundação

- Inspecionar o repositório antes de alterar arquivos.
- Confirmar stack e estrutura já existentes.
- Criar `README.md`, `.env.example`, `.gitignore` e Docker Compose.
- Preparar FastAPI, React, banco e Redis.
- Garantir health checks.

**Entrega:** aplicação sobe localmente e API responde.

### Fase 0.5 — Radar de Tendências (primeira entrega visual)

- Criar a página Radar de Tendências e os cards/filtros.
- Implementar interface `TrendSourceProvider` e normalização dos resultados.
- Integrar primeiro o YouTube Data API, utilizando região/categoria e pesquisas por tópicos configuráveis.
- Implementar cache, snapshots de métricas, paginação, atualização manual e indicação de última sincronização.
- Implementar **Copiar link**, **Abrir na plataforma** e encaminhamento para criação de projeto.
- Exibir TikTok/Instagram como fontes condicionais: só ativar coleta automática quando as credenciais, permissões e endpoints estiverem disponíveis; oferecer links para ferramentas oficiais externas quando não estiverem.

**Entrega:** painel visual funcional com fonte inicial real, sem dados fictícios, e caminho de um vídeo descoberto até o formulário de geração de cortes.

### Fase 0.6 — Radar de Notícias

- Implementar abstração `NewsSourceProvider`.
- Integrar primeiro uma fonte de dados com uso permitido para descoberta e sinais de cobertura, respeitando limites.
- Adicionar feeds RSS de editoras somente quando os termos permitirem indexação/exibição dos metadados.
- Deduplicar artigos e agrupar matérias relacionadas por assunto.
- Mostrar fontes, publicação, primeira coleta e atualizações.
- Adicionar resumo curto assistido por IA com links para as matérias originais.
- Implementar a ação **Criar vídeo animado**, que cria apenas um rascunho do Studio IA.

**Entrega:** aba de notícias com dados reais e proveniência rastreável.

### Fase 0.7 — Studio IA (modo econômico/local)

- Criar modelo `AnimationProject`, `AnimationScene`, `SourceReference` e `GeneratedAsset`.
- Implementar roteiro estruturado e storyboard por cenas.
- Implementar aprovação/editabilidade do roteiro antes da criação visual.
- Criar renderer local de motion graphics usando SVG/PNG, FFmpeg, transições e movimentos simples.
- Integrar TTS local opcional e gerar legendas sincronizadas.
- Renderizar MP4 em 9:16 com tela final de fontes/referências.
- Registrar custos e impedir uso de APIs pagas por padrão.

**Entrega:** vídeos curtos em estilo animado, produzidos sem depender de geração de vídeo paga.

### Fase 0.8 — Provedores generativos opcionais

- Criar adaptadores para geração de imagem e vídeo.
- Exibir estimativa por cena e total antes de iniciar.
- Definir orçamento máximo por projeto e por mês.
- Permitir fallback para motion graphics local em falha/quota/custo excedido.
- Testar consistência visual entre cenas e custo real por vídeo concluído.

**Entrega:** geração híbrida, com modelo generativo opcional sob controle do usuário.

### Fase 1 — Upload e ingestão

- Tela de entrada com upload/link.
- Validador de URL.
- Adaptadores de mídia.
- Upload e armazenamento privado.
- ffprobe e metadados.

**Entrega:** projeto criado e origem disponível para processamento.

### Fase 2 — Transcrição

- Extrair áudio com FFmpeg.
- Integrar faster-whisper.
- Salvar segmentos e timestamps por palavra.
- Exibir transcrição em tela.

**Entrega:** vídeo transcrito com timestamps utilizáveis.

### Fase 3 — Detecção e seleção de momentos

- Criar segmentador por frases/pausas.
- Criar candidatos.
- Implementar score heurístico.
- Adicionar provedor LLM opcional.
- Deduplicar e ranquear cortes.

**Entrega:** sistema lista os melhores candidatos com justificativa.

### Fase 4 — Renderização e legendas

- Cortar mídia com FFmpeg.
- Criar SRT/ASS.
- Criar presets de legenda.
- Gerar versão vertical com fundo desfocado e corte central.
- Armazenar MP4 e legendas.

**Entrega:** cortes prontos para prévia e download.

### Fase 5 — Revisão e qualidade

- Player de prévia.
- Editor de legendas.
- Ajuste de início/fim.
- Regeneração de corte isolado.
- Testes e ajustes de performance.

**Entrega:** MVP utilizável de ponta a ponta.

### Fase 6 — Lives em andamento (futuro)

- Definir plataformas e integrações permitidas.
- Criar `LiveIngestionAdapter`.
- Processar segmentos com janela de contexto.
- Implementar deduplicação temporal, buffer e reconexão.
- Criar entrega progressiva de cortes.

**Entrega:** processamento de live real, após validar a viabilidade e as permissões para cada plataforma.

---

## 19. Diretrizes para o Claude Code

Ao receber este documento, o agente deve atuar como implementador do projeto, não apenas como gerador de telas.

### Regras obrigatórias

1. **Inspecionar antes de modificar.** Verificar arquivos, dependências, scripts, convenções e implementações existentes.
2. Não sobrescrever projeto funcional sem necessidade.
3. Antes de adicionar dependência, justificar sua função e verificar se já existe alternativa no repositório.
4. Desenvolver em fases pequenas, validando cada entrega.
5. Não simular integração, processamento, progresso ou arquivo final. Se ainda não foi implementado, indicar como pendente.
6. Não criar botões sem comportamento real.
7. Não colocar chamadas demoradas de FFmpeg/transcrição dentro de endpoints síncronos.
8. Não chamar APIs externas no frontend diretamente quando exigirem segredo.
9. Manter configurações em variáveis de ambiente e fornecer `.env.example`.
10. Criar testes para lógica de negócio, timestamps, score, validação e renderização.
11. Executar testes, lint e build disponíveis antes de concluir cada fase.
12. Atualizar o README com instalação, dependências nativas, comandos e limitações.
13. Se uma dependência exigir GPU, não assumir que o ambiente possui GPU; fornecer caminho CPU.
14. Em caso de dúvida sobre suporte de uma plataforma, não declarar compatibilidade sem testar.
15. Não contornar restrições de acesso, DRM ou autenticação.
16. Não inventar fonte, manchete, métrica, citação ou confirmação factual. Preservar links e timestamps das fontes usadas pelo Studio IA.
17. Nunca iniciar geração paga de imagem/vídeo/voz sem custo estimado, limite configurado e confirmação explícita do usuário.
18. Não gerar animação que imite reportagem real como se fosse filmagem autêntica; usar linguagem visual ilustrativa e sinalização de conteúdo sintético.
19. Implementar o fluxo local de motion graphics antes de adicionar modelos de vídeo externos.

### Ordem inicial de execução

Começar pela **Fase 0**. Depois apresentar:

- estrutura atual encontrada;
- decisões técnicas que precisaram ser ajustadas;
- arquivos criados/alterados;
- comandos para rodar;
- testes executados e seus resultados;
- limitações ainda existentes.

Não tentar implementar todas as fases em uma única alteração. Priorizar uma base funcional, com código organizado e testável.

---

## 20. Referências técnicas

Documentação consultada para orientar as escolhas. Conferir novamente antes de fixar versões e detalhes de integração.

- **yt-dlp — sites suportados:** https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md
  - A lista de extratores muda e não garante que todo site listado funcione permanentemente.
- **faster-whisper — transcrição, timestamps por palavra e VAD:** https://github.com/SYSTRAN/faster-whisper
  - O projeto documenta `word_timestamps=True` e integração com VAD.
- **FFmpeg — filtros de vídeo/áudio e legendas:** https://ffmpeg.org/ffmpeg-filters.html
- **FFprobe — inspeção de metadados de mídia:** https://ffmpeg.org/ffprobe.html
- **PySceneDetect — detecção de mudanças de cena:** https://www.scenedetect.com/docs/latest/
  - Detectar mudança visual não equivale a avaliar interesse semântico do conteúdo.
- **OpenAI — transcrição de áudio:** https://developers.openai.com/api/docs/guides/speech-to-text
  - API externa opcional. A documentação atual recomenda `gpt-transcribe` para transcrição de arquivos; os exemplos especializados de timestamp por palavra ainda documentam `whisper-1`, que aparece como legado/depreciado com encerramento previsto para 26/02/2027. Não basear a funcionalidade principal de legendas sincronizadas nesse modelo legado sem revalidar a documentação.
- **OpenAI — transcrição em tempo real:** https://developers.openai.com/api/docs/guides/realtime-transcription
  - Referência possível para uma arquitetura futura de áudio contínuo, não substitui a ingestão autorizada da live.
- **Twitch — API de clips:** https://dev.twitch.tv/docs/api/reference/clips
  - A plataforma possui endpoints autenticados para clips e clips a partir de VOD, sujeitos às permissões exigidas pela API.
- **Twitch — incorporação de vídeos e clips:** https://dev.twitch.tv/docs/embed/video-and-clips
- **Supabase Storage:** https://supabase.com/docs/guides/storage
  - Alternativa para arquivos privados no modo hospedado.

---

## 21. Resultado esperado

Ao concluir o MVP, o usuário deverá conseguir abrir a aplicação, consultar o Radar de Tendências para descobrir vídeos e notícias de fontes habilitadas, filtrar os resultados, copiar links, encaminhar vídeos ao Motor de Cortes ou transformar um assunto em um vídeo animado original no Studio IA. Também deverá conseguir colar um link compatível ou enviar um arquivo, escolher a quantidade e duração dos cortes, iniciar o processamento e receber uma lista de vídeos verticais com legendas prontas.

O sistema deverá mostrar por que cada trecho foi escolhido, permitir revisar o conteúdo e baixar os arquivos finais individualmente. Para notícias e animações, deverá preservar a proveniência das fontes, permitir revisão de roteiro/storyboard, exibir custos e entregar vídeos explicativos animados com narração e legendas. O desenho técnico deve permitir adicionar novas fontes de mídia/notícias, provedores de IA, estilos de legenda, estilos visuais e captura de lives sem reescrever o núcleo do produto.


---

## 22. Módulo Radar de Tendências — especificação técnica

### 22.1 Objetivo e comportamento esperado

O Radar de Tendências é um módulo de descoberta integrado ao AutoClips AI. Seu objetivo é reduzir o trabalho de procurar vídeos manualmente: o usuário abre o painel, encontra conteúdos que apresentam sinais de popularidade ou crescimento dentro das fontes habilitadas, copia o link ou envia o vídeo diretamente ao Motor de Cortes.

**Não definir o Radar como um agregador que encontra literalmente todos os vídeos em alta de todas as redes.** Nenhuma das plataformas oferece, em condições gerais, uma API pública irrestrita com todo o conteúdo recomendado/em alta. A cobertura é determinada pelos endpoints oficiais, permissões aprovadas, região, categorias, palavras-chave, hashtags, quotas e dados expostos.

A interface deve distinguir claramente:

- **Vídeos em alta:** resultados retornados por uma fonte de descoberta ou pesquisa.
- **Crescimento observado:** mudança de métricas públicas entre duas ou mais coletas feitas pelo próprio AutoClips AI.
- **Popularidade atual:** valor absoluto de métricas retornadas pela plataforma.
- **Tendência estimada:** classificação interna calculada com dados disponíveis; nunca uma classificação oficial da plataforma.

### 22.2 Layout do painel

Rota frontend sugerida: `/discover` ou `/trends`.

Composição da tela:

1. **Cabeçalho:** título “Radar de Tendências”, descrição curta e botão “Atualizar”. Mostrar quando os dados foram atualizados pela última vez.
2. **Resumo:** quantidade de vídeos carregados, fontes ativas e horário da sincronização. Não usar números fictícios nem contar cache expirado como atualização recente.
3. **Barra de filtros:** plataforma, país/região, nicho/tema, período, idioma e ordenação.
4. **Busca:** campo para tema ou palavra-chave, com sugestões de temas configuráveis.
5. **Feed:** grade responsiva de cards com thumbnail e dados disponíveis.
6. **Estado da fonte:** exibir fonte ativa, acesso pendente, quota temporariamente esgotada ou fonte desativada.

Filtros iniciais:

| Filtro | Padrão | Opções sugeridas |
|---|---|---|
| Plataforma | Todas as habilitadas | YouTube, TikTok, Instagram |
| Região | BR | Países suportados pelo conector |
| Período | Últimos 7 dias | 24 horas, 7 dias, 30 dias |
| Nicho | Todos | Tecnologia, negócios, humor, podcast, games, educação, notícias, esportes, beleza, lifestyle, outros |
| Tipo | Vídeo | Vídeo, VOD/live gravada, quando identificável |
| Ordenar por | Tendência estimada | Crescimento observado, engajamento, visualizações, mais recentes |

As opções reais de região, período e tipo devem ser limitadas ao que o conector selecionado consegue consultar. Desabilitar ou explicar filtros que não se aplicam à fonte, em vez de simular filtragem.

### 22.3 Card de vídeo

Cada card deve mostrar, quando disponíveis:

- Thumbnail.
- Nome/ícone da plataforma.
- Título.
- Nome do canal/criador.
- Data de publicação.
- Duração, quando retornada.
- Visualizações, curtidas, comentários e compartilhamentos, somente se a fonte disponibilizar esses campos.
- Variação de visualizações entre snapshots, quando houver histórico suficiente.
- Badge textual como “Crescimento observado” ou “Popular na fonte”; não usar “viral” como certeza.
- Score interno e explicação acessível, por exemplo: “crescimento de visualizações acima da mediana dos vídeos desta consulta”.
- Horário da última coleta dos dados.

Ações obrigatórias:

**Copiar link** — copia a URL canônica validada do vídeo e mostra feedback de sucesso/erro.

**Abrir na plataforma** — abre o conteúdo original em nova navegação pelo host, sem alterar a URL.

**Gerar cortes** — cria ou inicia um projeto usando a URL canônica e preenche a origem no fluxo principal. Antes do processamento, exigir confirmação de direitos/autorização e validar compatibilidade da fonte. Se o vídeo não puder ser ingerido, explicar a limitação e oferecer upload manual quando o usuário tiver um arquivo autorizado.

O Radar não deve baixar vídeos automaticamente em segundo plano só porque eles apareceram na listagem.

### 22.4 Modelo de conectores

Criar abstração independente da plataforma:

```python
class TrendSourceProvider(Protocol):
    platform: str

    async def get_trending_videos(
        self,
        *,
        region: str | None,
        topics: list[str],
        published_after: datetime | None,
        limit: int,
        cursor: str | None = None,
    ) -> TrendSourcePage: ...

    async def get_video_metrics(
        self,
        platform_video_ids: list[str],
    ) -> list[TrendVideoMetrics]: ...

    def get_capabilities(self) -> TrendSourceCapabilities: ...
```

`TrendSourcePage` deve incluir `items`, `next_cursor`, `source_name`, `fetched_at`, `region_applied`, `filters_applied` e metadados de quota quando disponíveis.

`TrendVideo` normalizado deve preservar `raw_source_fields` somente quando necessário para auditoria/debug, sem armazenar tokens ou dados pessoais irrelevantes. A camada de domínio não deve depender de objetos de resposta de uma API específica.

Implementar inicialmente:

- `YouTubeTrendProvider` — integração prioritária do MVP.
- `TikTokDiscoveryProvider` — condicional ao acesso à Discovery API do TikTok for Business.
- `InstagramTrendProvider` — limitado aos recursos autorizados disponibilizados pela Meta; não representar o resultado como feed global de Reels.
- `ExternalTrendSourceProvider` — abre uma página externa oficial de tendências quando não existir conector automático viável. Não fingir que essa página foi consultada automaticamente.

### 22.5 Estratégia por plataforma

#### YouTube — primeira integração automática

Usar YouTube Data API v3 com chave configurada no backend.

Estratégia combinada:

- Consultar `videos.list` com `chart=mostPopular`, `regionCode` e, quando útil, `videoCategoryId` para categorias/regiões suportadas.
- Complementar com `search.list` para palavras-chave/temas configurados, idioma e janela temporal compatível. Recuperar IDs e depois buscar estatísticas/metadados com `videos.list`.
- Não chamar `search.list` para cada card. Agrupar IDs, usar paginação controlada, cachear resultados e acompanhar quota.
- Guardar a origem exata do resultado: gráfico/categoria ou consulta por palavra-chave.

**Limitação importante:** a documentação atual do YouTube informa que o gráfico `mostPopular` foi alterado; ele não equivale mais à antiga página geral “Em alta”. A documentação de revisão informa que, desde 2025, o gráfico inclui conteúdos em destaque de paradas de música, filmes e jogos. Portanto, não apresentar esse endpoint isolado como “todos os vídeos em alta do YouTube”. A busca por temas amplia a descoberta, mas não garante cobertura exaustiva.

A quota padrão documentada para projetos da YouTube Data API inclui 100 chamadas/dia para `search.list` e 10.000 unidades/dia para outros métodos combinados, sujeita às regras e alterações do Google. Fazer cache e consolidar chamadas é obrigatório. Conferir a quota vigente no console do projeto antes de produção.

#### TikTok — integração condicional

Avaliar primeiro a **Discovery API do TikTok for Business**. A documentação do produto lista recursos de descoberta como hashtags populares, vídeos em tendência associados a hashtags e faixas, além de palavras-chave de pesquisa em alta.

Antes de implementar, confirmar:

- Elegibilidade e aprovação do aplicativo/conta para o produto.
- Escopos, autenticação e termos comerciais aplicáveis.
- Endpoints realmente liberados para a conta do projeto.
- Campos retornados, regiões, filtros, limites e quotas.

O **TikTok Research API não deve ser considerado o fallback comercial do produto**: as ferramentas de pesquisa destinam-se a pesquisadores elegíveis e projetos não comerciais/de interesse público, mediante aprovação. Não desenhar o AutoClips AI como se tivesse acesso geral a essa API.

Sem Discovery API habilitada, exibir um link para o TikTok Creative Center/Trend Discovery como recurso externo de consulta. Nesse cenário, o usuário poderá copiar manualmente um link do TikTok e colá-lo no Motor de Cortes, sujeito às regras de ingestão.

#### Instagram — integração limitada

Não prometer um feed geral de todos os Reels em alta. Avaliar os recursos oficiais disponíveis na Instagram Graph API, incluindo consulta por hashtags e Business Discovery, conforme tipo de conta, permissões, token e campos permitidos.

A busca por hashtag não equivale a descoberta global/recomendação de Reels. Métricas como views, compartilhamentos ou salvamentos podem não estar disponíveis em determinados endpoints de hashtag/descoberta. O conector deve mostrar somente dados efetivamente retornados e respeitar as restrições da API.

Sem uma integração aprovada e tecnicamente suficiente, oferecer atalho para explorar hashtags/recursos oficiais externamente e permitir que o usuário cole o link manualmente. A Meta Content Library/Content Library API possui acesso controlado e requisitos próprios de pesquisa/aprovação; não deve ser tratada como conector comercial aberto ou dependência do MVP.

### 22.6 Cálculo de tendência

Não comparar diretamente números absolutos de visualizações entre plataformas. Uma visualização no YouTube, TikTok e Instagram pode seguir definições diferentes, e os endpoints podem retornar campos/atualizações distintos.

Calcular ranking dentro do escopo comparável: mesma plataforma, região, tema/consulta e janela temporal, sempre que possível.

Métricas derivadas possíveis:

- `views_per_hour`: diferença de visualizações entre snapshots dividida pelo tempo real transcorrido em horas.
- `engagement_rate`: (curtidas + comentários + compartilhamentos) / visualizações, apenas quando todos os campos necessários existirem e forem comparáveis.
- `relative_growth`: crescimento percentual entre snapshots, quando a métrica inicial for maior que zero.
- `source_rank_percentile`: posição relativa dentro da lista retornada pela própria fonte.
- `recency_score`: recência baseada em `published_at` e janela selecionada.

Score inicial configurável:

| Sinal | Peso inicial |
|---|---:|
| Crescimento observado de visualizações | 35% |
| Posição relativa/indicação da fonte | 25% |
| Engajamento disponível | 20% |
| Recência | 15% |
| Consistência entre coletas | 5% |

Regras:

- Renormalizar pesos quando campos não estiverem disponíveis; registrar quais sinais participaram do score.
- Não atribuir crescimento quando existir apenas uma coleta. Nesse caso, ordenar por posição da fonte, métricas disponíveis e recência, e rotular o resultado como “popularidade observada”, não “crescimento”.
- Tratar contadores ausentes como `null`, nunca como zero.
- Tratar queda/alteração de métricas, contadores ocultos e mudanças de disponibilidade.
- Não apresentar score como probabilidade de viralizar nem como métrica oficial.
- Manter snapshots com timestamp para permitir auditoria e evolução do algoritmo.

### 22.7 Cache, atualização e custos

- Cache padrão de 60 minutos, configurável por fonte.
- Atualização manual deve respeitar cooldown, quota e rate limits.
- Atualização automática em background deve usar intervalos configuráveis e fila separada de renderização de mídia.
- Não bloquear o processamento de cortes por falha no Radar.
- Usar circuit breaker/backoff para falhas externas e `Retry-After` quando disponível.
- Deduplicar itens por plataforma e ID.
- Manter `fetched_at`, `last_metrics_at` e status de sincronização visíveis.
- Definir máximo de resultados por fonte/consulta para proteger quota e desempenho.
- Não raspar páginas com login, automatizar sessões pessoais ou contornar bloqueios para criar o feed.

### 22.8 API e integração com o Motor de Cortes

Fluxo recomendado:

1. Frontend chama `GET /api/v1/trends/videos` com filtros.
2. Backend entrega resultados cacheados e metadados de frescor.
3. Usuário escolhe um card e aciona `POST /api/v1/trends/videos/{id}/create-project`.
4. Backend recupera a URL canônica do registro, valida domínio/origem e cria projeto em estado inicial.
5. Frontend leva o usuário à tela de confirmação/configuração de cortes.
6. Após confirmação de direitos/autorização, usuário inicia `POST /projects/{project_id}/process`.
7. O pipeline normal valida novamente acesso e compatibilidade; o Radar não tem permissão para pular etapas de segurança.

O endpoint de criação a partir do Radar não deve iniciar download/renderização sem uma ação explícita do usuário.

### 22.9 Critérios de aceite específicos do Radar

- O menu apresenta uma página Radar de Tendências responsiva.
- O feed inicial consulta uma fonte real configurada; nenhum item fictício é exibido como conteúdo real.
- Cada resultado identifica plataforma, origem da descoberta e horário de atualização.
- Filtros aplicáveis funcionam e filtros não suportados são desativados ou explicados.
- O usuário consegue copiar o link e abrir o vídeo original.
- **Gerar cortes** encaminha o vídeo selecionado ao fluxo principal sem exigir que o usuário copie/cole manualmente.
- A confirmação de direitos/autorização e a validação de ingestão continuam obrigatórias.
- Quota excedida, fonte sem credencial, fonte indisponível e cache antigo têm estados visuais específicos.
- Nenhuma métrica indisponível é inventada, convertida para zero ou estimada como fato.
- Ranking entre plataformas não usa comparação direta de visualizações absolutas.

### 22.10 Links técnicos e referências da implementação

- YouTube Data API — `videos.list`: https://developers.google.com/youtube/data/reference/rest/v3/videos/list
- YouTube Data API — `search.list`: https://developers.google.com/youtube/data/reference/rest/v3/search/list
- YouTube Data API — custo de quota: https://developers.google.com/youtube/data/determine_quota_cost
- YouTube Data API — histórico de revisões (mudança no gráfico `mostPopular`): https://developers.google.com/youtube/data/revision_history
- TikTok for Business — documentação da Discovery API: https://business-api.tiktok.com/gateway/docs/index
- TikTok Creative Center: https://ads.tiktok.com/business/creativecenter/
- TikTok Research API — elegibilidade e restrições: https://developers.tiktok.com/products/research-api/
- Instagram Platform — documentação oficial: https://developers.facebook.com/docs/instagram-platform/
- Instagram Media — campos e limitações de métricas: https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/

Conferir a documentação e os requisitos de acesso novamente antes de implementar cada conector, pois escopos, produtos, quotas e disponibilidade podem mudar.


---

## 23. Módulo Radar de Notícias — especificação técnica

### 23.1 Objetivo

O Radar de Notícias complementa o Radar de Vídeos. Deve identificar assuntos com aumento recente de cobertura jornalística, apresentar as matérias relacionadas e permitir que o usuário transforme um tema em roteiro para vídeo animado.

O sistema não deve tratar “notícia mais publicada” como sinônimo de “notícia mais importante” ou “fato confirmado”. A classificação é um sinal de atenção/cobertura calculado a partir dos dados disponíveis.

### 23.2 Fontes de dados e estratégia

Implementar a interface:

```python
class NewsSourceProvider(Protocol):
    provider_name: str

    async def search_articles(
        self,
        *,
        query: str | None,
        region: str | None,
        language: str | None,
        published_after: datetime | None,
        limit: int,
        cursor: str | None = None,
    ) -> "NewsSourcePage": ...

    async def get_topic_volume(
        self,
        *,
        query: str,
        region: str | None,
        start: datetime,
        end: datetime,
    ) -> "NewsVolumeSeries | None": ...
```

Estratégia recomendada:

- **GDELT DOC API / dados GDELT:** avaliar como fonte inicial de descoberta de matérias e volume de cobertura internacional/multilíngue. Respeitar limites de consulta e atribuir a fonte. Validar latência, relevância em português e estabilidade na etapa de implementação.
- **RSS de veículos/editoras:** utilizar somente feeds públicos e termos que permitam consulta, indexação dos metadados e exibição de trechos/miniaturas. RSS é uma fonte por veículo, não um ranking global.
- **NewsAPI ou serviço comercial equivalente:** manter como adaptador opcional. A licença e o plano contratado devem permitir o ambiente de produção e uso comercial; plano gratuito de desenvolvimento não pode ser assumido como liberado para produção.
- **Outras fontes oficiais:** adicionar conectores específicos quando houver API aberta, contrato ou permissão documentada.

Não fazer scraping indiscriminado de portais, áreas com login, paywalls ou páginas que bloqueiem automação. Não assumir que uma API de notícias fornece o texto integral da matéria ou direito de republicação.

### 23.3 Agrupamento e deduplicação

O Radar deve exibir assuntos, não uma longa lista de cópias da mesma manchete. Implementar:

1. Normalização de título, URL, publisher e timestamps.
2. Canonicalização de URL e remoção de parâmetros de tracking.
3. Deduplicação exata por URL/hash.
4. Agrupamento semântico por entidades, similaridade de título e janela temporal.
5. Separação de matérias independentes de republicações/sindicância do mesmo texto.
6. Possibilidade de separar clusters quando a IA agrupar eventos diferentes.
7. Registro de `first_seen_at`, `last_seen_at` e `published_at` sem substituir uma data pela outra.

### 23.4 Score de cobertura

O score deve estimar **crescimento de atenção editorial**, não veracidade nem alcance de público. Componentes possíveis:

- Aceleração no número de matérias únicas por janela temporal.
- Quantidade de veículos/editoras distintos.
- Crescimento do volume de cobertura fornecido pela API, quando disponível.
- Recência das matérias.
- Persistência da cobertura em coletas sucessivas.

Os pesos devem ser configuráveis e renormalizados quando sinais estiverem ausentes. Mostrar explicação legível, por exemplo: “A cobertura aumentou nas últimas 3 horas e 8 veículos diferentes publicaram matérias sobre o tema”. Essa frase só pode ser usada se os dados confirmarem ambos os números e o intervalo.

Não usar contagem bruta de páginas se várias forem cópias/republicações. Não inferir visualizações, compartilhamentos ou sentimento público a partir de cobertura editorial.

### 23.5 Integridade factual e resumos

O serviço de resumo deve receber apenas conteúdo que a fonte permita processar. Por padrão, usar manchete, metadados, descrição/excerto permitido e informações de fontes adicionais; não contornar paywall ou copiar artigo completo.

Para cada cluster, produzir estrutura interna:

```json
{
  "summary": "Resumo curto e neutro",
  "key_claims": [
    {
      "claim": "Afirmação factual do resumo",
      "source_reference_ids": ["source-id-1", "source-id-2"],
      "confidence_label": "corroborated|single_source|conflicting|unverified"
    }
  ],
  "known_unknowns": ["Ponto ainda não esclarecido"],
  "last_verified_at": "ISO-8601"
}
```

Regras:

- Não criar nomes, números, datas, declarações ou citações não presentes nas fontes.
- Distinguir “foi anunciado”, “está sendo investigado”, “é alegado”, “foi confirmado” e “é estimado”.
- Sinalizar versões conflitantes e pontos sem confirmação independente.
- Não tratar duas páginas que reproduzem o mesmo texto como duas fontes independentes.
- Incluir fontes e timestamps no painel e disponibilizar as referências para o Studio IA.
- Em notícias de alto impacto ou desenvolvimento rápido, exigir aprovação humana do roteiro e inserir timestamp de atualização.

### 23.6 Critérios de aceite

- Feed de notícias obtém artigos reais de pelo menos uma fonte configurada.
- Cada artigo apresenta publisher, título, data, URL e fonte de coleta.
- Artigos semelhantes são agrupados e republicações não são contadas como fontes independentes sem validação.
- Score indica crescimento de cobertura apenas quando existem snapshots/dados que o sustentem.
- Resumo apresenta referências e não contém fatos inventados em testes de avaliação.
- Usuário consegue abrir fonte original e encaminhar o assunto ao Studio IA.
- Falha, quota, plano insuficiente e fonte inativa são estados visíveis.

---

## 24. Studio IA — geração automática de vídeos animados

### 24.1 Objetivo do produto

Permitir criar automaticamente um vídeo curto, original e visualmente consistente em estilo de animação a partir de um assunto selecionado no Radar ou inserido pelo usuário. O resultado deve combinar roteiro, cenas, ilustrações/motion graphics, narração, efeitos/ambiente sonoro quando disponíveis, legendas e referências.

**O Studio IA não é um copiador automático do vídeo de origem.** Quando o usuário selecionar um vídeo em alta, o sistema pode criar um resumo/comentário original usando metadados e conteúdo que o usuário esteja autorizado a processar. Não reutilizar o vídeo, a voz, o rosto, os personagens ou a identidade visual do criador sem direitos/autorização.

### 24.2 Formatos e estilos

Formatos de saída:

- 9:16 — padrão para Shorts, Reels e TikTok.
- 1:1 — opcional para feed quadrado.
- 16:9 — opcional para YouTube horizontal.

Presets iniciais de estilo:

| Estilo | Característica | Renderização inicial |
|---|---|---|
| Cartoon 2D | Personagens/objetos ilustrados, cores e expressões | Ilustrações + rig simples/movimento por camadas |
| Motion graphics | Formas, títulos, números, ícones e gráficos animados | SVG/PNG + keyframes/transições |
| Paper cut | Elementos com aparência de recortes e profundidade | Camadas de imagem + parallax/zoom |
| Whiteboard | Desenho progressivo de conceitos | SVG/path animation ou composição equivalente |
| Infográfico | Dados, mapas simples, indicadores e textos | SVG/Canvas + animações temporizadas |
| 3D estilizado | Cena tridimensional com câmera e iluminação | Provedor externo ou renderizador 3D dedicado; fase posterior |

Não exibir um estilo como disponível se não existir renderizador/provedor configurado. O usuário deve visualizar exemplos ou uma prévia antes de escolher quando possível.

### 24.3 Fluxo completo de geração

**Etapa A — Entrada e contexto**

Aceitar `news_cluster`, `trending_video`, URL permitida, texto livre ou transcrição autorizada. Recuperar título, metadados, links, autor/veículo, datas e conteúdo utilizável. Salvar todas as referências em `source_references`.

**Etapa B — Pesquisa e estrutura factual**

- Montar um briefing com tema, objetivo, público/idioma, duração e estilo.
- Para notícia, recuperar outras matérias relacionadas e buscar corroboração quando possível.
- Produzir lista de afirmações e associar cada uma às fontes que a sustentam.
- Identificar incertezas, divergências, datas e contexto.
- Nunca preencher lacunas com suposições apresentadas como fatos.

**Etapa C — Roteiro**

Gerar roteiro com blocos estruturados:

1. Gancho inicial que não distorça o fato.
2. Contexto básico: quem, o quê, quando e onde, conforme fontes.
3. Explicação dos acontecimentos ou conceito.
4. Impacto, consequência ou por que o assunto importa.
5. Fechamento e, quando apropriado, convite à reflexão.
6. Referências a serem mostradas no vídeo ou anexadas na descrição.

O roteiro deverá conter texto de narração, duração estimada, texto na tela, claims/source IDs e sinalização de incerteza. Não criar citações entre aspas se elas não estiverem literalmente documentadas na fonte.

**Etapa D — Aprovação**

O usuário revisa e edita o roteiro antes de criar assets. Configuração padrão: `ANIMATION_REQUIRE_SCRIPT_APPROVAL=true`. Uma opção de automação integral poderá existir futuramente, mas deve ser habilitada explicitamente e não deve dispensar os controles de orçamento ou validação factual.

**Etapa E — Storyboard**

Dividir o roteiro em cenas com duração, narração, descrição visual, texto na tela, transição, assets necessários e referências relacionadas. Cada cena deverá representar uma ideia visual única e preservar coerência de personagens, cores e cenário.

Exemplo de objeto de cena:

```json
{
  "scene_index": 1,
  "duration_seconds": 5,
  "narration_text": "Uma nova mudança está movimentando o setor...",
  "visual_description": "Ilustração 2D estilizada de uma cidade e um gráfico subindo",
  "on_screen_text": "O que mudou?",
  "transition": "quick_zoom",
  "source_reference_ids": ["source-id-1"],
  "asset_requirements": ["background_city", "chart_up"]
}
```

**Etapa F — Geração dos recursos visuais e áudio**

- Usar elementos SVG, formas, ícones licenciados e ilustrações originais no modo local.
- Permitir imagens geradas por IA como assets opcionais.
- Permitir geração de pequenos clipes por vídeo generativo somente quando configurado.
- Manter `style_guide` do projeto para consistência entre cenas: paleta, traço, personagens, proporções e iluminação.
- Gerar narração com TTS local ou provedor licenciado; sincronizar cada bloco de áudio à cena.
- Não clonar voz de figuras públicas ou pessoas privadas sem consentimento.

**Etapa G — Composição/renderização**

- Montar cenas com timeline e duração explícita.
- Aplicar movimentos (pan, zoom, parallax, entrada/saída, escala, rotação moderada), transições e animação dos textos.
- Misturar voz, trilha/efeitos licenciados e áudio ambiente, com ducking da trilha sob a narração.
- Gerar legendas sincronizadas e editáveis.
- Incluir tela final com referências resumidas ou gerar um arquivo de referências exportável.
- Renderizar MP4 H.264/AAC, usando FFmpeg e perfil configurável.

**Etapa H — Revisão e exportação**

Exibir player, roteiro, cenas, legenda, duração, fontes e custo final. Permitir regenerar asset/cena individual, alterar texto ou narração e renderizar novamente sem refazer cenas inalteradas.

### 24.4 Modo de geração: econômico x generativo

O Studio deve oferecer dois modos distintos:

**Modo econômico/local — padrão do MVP**

- Gera roteiro e storyboard usando templates e/ou LLM configurado.
- Usa ilustrações, SVG, elementos gráficos e imagens disponíveis/licenciadas.
- Cria movimento por composição, keyframes, pan/zoom, camadas, transições e sincronização com áudio.
- Usa TTS local, quando instalado, ou permite upload de narração própria.
- Usa FFmpeg para composição e renderização.
- Não exige API de geração de vídeo paga.

Esse caminho produz vídeos explicativos animados/motion graphics. Não deve ser anunciado como animação 3D cinematográfica ou movimento generativo complexo.

**Modo generativo/híbrido — opcional**

- Gera ilustrações com modelo de imagem.
- Gera cenas curtas por `text-to-video` ou `image-to-video` quando o provedor aceitar.
- Combina cenas geradas com texto, narração, legendas e fontes no renderizador local.
- Pode aumentar bastante o custo, o tempo de execução e a necessidade de regenerar cenas inconsistentes.
- Deve exibir o provedor/modelo, estimativa, número de cenas, custo máximo e política de retenção antes de iniciar.

Não gerar um vídeo inteiro como uma única chamada opaca. Preferir cena por cena para permitir revisão, substituição e controle de custo.

### 24.5 Controle de custo e limites

Criar serviço `GenerationCostEstimator` que estime:

- Número de imagens necessárias × preço unitário do provedor, quando houver.
- Segundos de vídeo generativo × preço por segundo do modelo selecionado.
- Tokens/solicitações de LLM e TTS, se cobrados.
- Margem de regeneração configurada.

Regras obrigatórias:

- `ANIMATION_ALLOW_PAID_GENERATION=false` por padrão.
- `ANIMATION_DEFAULT_BUDGET_USD=0` até o usuário configurar um valor.
- Mostrar estimativa antes de executar qualquer etapa cobrada.
- Exigir confirmação para o orçamento calculado.
- Interromper novas chamadas ao alcançar o limite; não fazer retry que gere nova cobrança sem controle.
- Registrar estimado versus efetivo por provedor e projeto.
- Permitir modo local como fallback.
- Não converter USD para BRL com uma cotação fixa; buscar taxa atual se o usuário pedir estimativa em reais ou deixar a conversão como campo informativo atualizado.

**Nota de fornecedor (referência consultada em 30/11/2026):** a tabela oficial do Gemini API lista Veo 3.1 Lite em aproximadamente US$ 0,05 por segundo gerado em 720p e US$ 0,08 por segundo em 1080p; Veo 3.1 Fast e Standard têm tarifas superiores. A tabela consultada não apresenta nível gratuito para essas gerações de vídeo. Como ilustração de escala, 60 segundos de saída no preço Lite 720p representariam cerca de US$ 3,00 antes de regenerações, impostos ou conversão cambial. Isso não é orçamento fechado: duração, resolução, modelo, falhas e novas tentativas alteram o valor.

Os valores publicados podem mudar e variam por resolução/modelo; o sistema deve carregar preço de configuração versionada ou configuração administrativa, nunca codificar tarifas no frontend. Antes de implementar, conferir a tabela oficial vigente e o ID de modelo liberado para a conta.

### 24.6 Consistência visual e qualidade

Implementar um `AnimationStyleGuide` por projeto com:

- Nome/descrição do estilo.
- Paleta de cores.
- Tipo de traço e nível de detalhe.
- Características de personagens recorrentes.
- Proporção de tela e área segura.
- Fontes/escala de títulos.
- Regras de movimento/transição.

Criar validações automatizadas:

- Todas as cenas têm duração positiva e assets válidos.
- Soma das cenas corresponde à duração total dentro de tolerância.
- A narração não excede a duração de cena sem política de ajuste.
- Legendas respeitam safe area e não ficam atrás de elementos importantes.
- Não há cena ausente, tela preta involuntária ou áudio estourado.
- A tela final/arquivo de referência contém os links das fontes.

### 24.7 Critérios de aceite do Studio IA

- Usuário consegue criar projeto a partir de notícia, vídeo, texto ou tema manual.
- O sistema armazena a origem e as fontes utilizadas.
- Gera roteiro estruturado com afirmações ligadas a referências.
- Permite revisar e editar roteiro antes do storyboard/render.
- Gera storyboard com cenas editáveis.
- Modo local renderiza MP4 vertical com movimento visual, narração e legendas.
- O usuário consegue regenerar uma única cena sem reconstruir tudo.
- O modo generativo externo fica desligado por padrão e exige estimativa + aprovação do orçamento.
- O projeto mostra custo estimado e efetivo quando existirem cobranças.
- O resultado não apresenta visual sintético como filmagem documental real e mantém referências acessíveis.

---

## 25. Referências adicionais de implementação (notícias e animação)

Conferir os requisitos vigentes antes da implementação; disponibilidade, preços, quotas e licenças podem mudar.

### Notícias

- GDELT Project — dados e documentação: https://www.gdeltproject.org/data.html
- GDELT DOC API — documentação/projeto: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
- GDELT Cloud — documentação da API: https://docs.gdeltcloud.com/API_DOCUMENTATION_GUIDE
- NewsAPI — planos, limites e disponibilidade comercial: https://newsapi.org/pricing
- NewsAPI — termos do plano Developer: https://newsapi.org/terms

**Observação:** o plano gratuito Developer da NewsAPI é limitado a desenvolvimento/teste e não deve ser usado em produção; verificar o plano comercial atual antes de selecionar esse provedor. GDELT e RSS também precisam de validação de limites, qualidade de dados, atribuição e termos aplicáveis.

### Geração de vídeo/IA

- Google Gemini API — preços e modelos: https://ai.google.dev/gemini-api/docs/pricing
- Google Gemini API — geração de vídeo com Veo: https://ai.google.dev/gemini-api/docs/video
- Google Gemini API — documentação de geração/edição de vídeo Omni (programa de acesso antecipado, se disponível): https://ai.google.dev/gemini-api/docs/eap/omni/omni
- FFmpeg — filtros e documentação: https://ffmpeg.org/ffmpeg-filters.html
- Piper TTS — projeto e documentação: https://github.com/rhasspy/piper

Não tratar nenhum provedor de imagem, vídeo ou voz como gratuito apenas por existir um plano de aplicativo. Confirmar acesso de API, termos de uso, privacidade, preço e disponibilidade do modelo antes de integrar.
