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
| 0.5 | Radar de Tendências (YouTube) | pendente |
| 0.6 | Radar de Notícias | pendente |
| 0.7 | Studio IA local | pendente |
| 0.8 | Provedores generativos opcionais | pendente |
| 1–5 | Motor de Cortes (ingestão → transcrição → seleção → render → revisão) | pendente |
| 6 | Lives em andamento | futuro |

## Requisitos

- Python 3.11+ e [uv](https://docs.astral.sh/uv/)
- Node.js 20+
- FFmpeg e ffprobe no `PATH` (Windows: `winget install Gyan.FFmpeg`)
- Opcional: Docker Desktop (modo com PostgreSQL + Redis + Celery)

## Como rodar (modo local, sem Docker)

```bash
cp .env.example .env          # opcional; os padrões já funcionam

# API (terminal 1)
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000

# Frontend (terminal 2)
cd frontend
npm install
npm run dev
```

Abra http://localhost:5173 — a página **Status do sistema** mostra a verificação real da API,
banco, armazenamento, fila e FFmpeg. Documentação interativa da API: http://localhost:8000/docs.

## Como rodar (Docker, opcional)

```bash
docker compose up --build
```

Sobe PostgreSQL, Redis, API, worker Celery e frontend.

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

- Os módulos Radar, Motor de Cortes e Studio IA ainda não estão implementados; as telas
  indicam isso explicitamente, sem dados fictícios.
- Tabelas são criadas com `create_all`; migrações (Alembic) entram quando os modelos de domínio forem adicionados.
- Celery no Windows exige `--pool=solo`; por isso o modo local usa worker em thread.
