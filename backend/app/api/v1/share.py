"""K-2: página de um post para abrir no celular (vídeo, título e legenda para copiar).

Fica num roteador à parte porque é o ÚNICO pedaço que pode ser servido para a rede local
(``SHARE_LAN_ENABLED``): ``app.share_server`` sobe um servidor só com estas rotas. Cada link leva um
token assinado (HMAC) do post; sem ele, 404.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.publishing import kwai, mobile, service

router = APIRouter(prefix="/publishing/share", tags=["publishing"], include_in_schema=False)

DB = Annotated[Session, Depends(get_db)]


def _shared_post(db: Session, post_id: str, token: str):  # noqa: ANN202
    kwai.check_token(db, post_id, token)
    return service._get_post(db, post_id)  # noqa: SLF001


@router.get("/{post_id}/{token}", response_class=HTMLResponse)
def share_page(db: DB, post_id: str, token: str) -> HTMLResponse:
    """Página simples para o celular: vídeo, baixar, título e legenda para copiar."""
    post = _shared_post(db, post_id, token)
    title = kwai.title_for(post)
    text = kwai.text_for(post) if post.platform == kwai.PLATFORM else service.full_caption(post)
    video = f"/api/v1/publishing/share/{post_id}/{token}/video"
    body = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AutoClips: postar</title>
<style>body{{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:16px}}
video{{width:100%;max-height:60vh;background:#000;border-radius:12px}}
a.b,button{{display:block;width:100%;margin:10px 0;padding:14px;border:0;border-radius:10px;font-size:16px;
font-weight:600;text-align:center;text-decoration:none;color:#0f172a;background:#fbbf24}}
textarea{{width:100%;box-sizing:border-box;background:#1e293b;color:#e2e8f0;border:1px solid #334155;
border-radius:8px;padding:8px;font-size:15px}}label{{display:block;margin-top:12px;font-size:13px;color:#94a3b8}}
</style></head><body>
<video src="{video}" controls playsinline></video>
<a class="b" href="{video}?download=true">Baixar o vídeo</a>
<label>Título (até 30 caracteres)</label><textarea id="t" rows="1" readonly>{escape(title)}</textarea>
<button onclick="cp('t',this)">Copiar título</button>
<label>Legenda + hashtags</label><textarea id="x" rows="5" readonly>{escape(text)}</textarea>
<button onclick="cp('x',this)">Copiar legenda</button>
<script>function cp(id,b){{var e=document.getElementById(id);e.select();e.setSelectionRange(0,99999);
var ok=false;try{{ok=document.execCommand('copy')}}catch(_){{}}
if(!ok&&navigator.clipboard){{navigator.clipboard.writeText(e.value);ok=true}}
b.textContent=ok?'✓ Copiado':'Segure o texto para copiar'}}</script>
</body></html>"""
    return HTMLResponse(body, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.get("/{post_id}/{token}/video")
def share_video(db: DB, post_id: str, token: str, download: bool = False) -> FileResponse:
    from app.services import rendering  # noqa: PLC0415

    post = _shared_post(db, post_id, token)
    path = service._video_file(db, post, rendering)  # noqa: SLF001
    name = f"autoclips-{post_id[:8]}.mp4"
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=name if download else None,
        content_disposition_type="attachment" if download else "inline",
    )


# --------------------------------------------------------------------------- Fase M: QR por vídeo
class _Dest(BaseModel):
    dest: str = Field(min_length=1, max_length=100)


def _video(db: Session, kind: str, video_id: str, token: str):  # noqa: ANN202
    return mobile.check_video(db, kind, video_id, token)


@router.get("/v/{kind}/{video_id}/{token}", response_class=HTMLResponse)
def video_page(db: DB, kind: str, video_id: str, token: str) -> HTMLResponse:
    """Página do celular: baixa o vídeo e, por destino, copia a legenda e abre a tela de compartilhar."""
    _video(db, kind, video_id, token)
    data = mobile.page_data(db, kind, video_id)
    base = f"/api/v1/publishing/share/v/{kind}/{video_id}/{token}"
    payload = json.dumps({"base": base, **data}, ensure_ascii=False).replace("</", "<\\/")
    return HTMLResponse(
        _PAGE.replace("__TITLE__", escape(data["title"])).replace("__DATA__", payload),
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"},
    )


@router.get("/v/{kind}/{video_id}/{token}/video")
def video_file(db: DB, kind: str, video_id: str, token: str, download: bool = False) -> FileResponse:
    _video(db, kind, video_id, token)
    return FileResponse(
        mobile.video_path(db, kind, video_id),
        media_type="video/mp4",
        filename=f"autoclips-{video_id[:8]}.mp4" if download else None,
        content_disposition_type="attachment" if download else "inline",
        headers={"X-Robots-Tag": "noindex"},
    )


@router.post("/v/{kind}/{video_id}/{token}/start")
def video_start(db: DB, kind: str, video_id: str, token: str, body: _Dest) -> dict:
    _video(db, kind, video_id, token)
    mobile.start(db, kind, video_id, body.dest)
    return {"ok": True}


@router.post("/v/{kind}/{video_id}/{token}/confirm")
def video_confirm(db: DB, kind: str, video_id: str, token: str, body: _Dest) -> dict:
    _video(db, kind, video_id, token)
    mobile.confirm(db, kind, video_id, body.dest)
    return {"ok": True}


@router.post("/v/{kind}/{video_id}/{token}/undo")
def video_undo(db: DB, kind: str, video_id: str, token: str, body: _Dest) -> dict:
    _video(db, kind, video_id, token)
    mobile.undo(db, kind, video_id, body.dest)
    return {"ok": True}


_PAGE = (Path(__file__).resolve().parents[2] / "templates" / "mobile_page.html").read_text(encoding="utf-8")
