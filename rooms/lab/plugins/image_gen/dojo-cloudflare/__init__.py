"""Backend `image_gen` su Cloudflare Workers AI (ROOM-016).

Genera le foto delle ricette, e quelle di chopper (ROOM-018), con FLUX.2 Klein 4B. Sul piano Workers Free la
quota è giornaliera e, finita, l'API risponde con un errore senza addebiti.
Solo da testo a immagine: indirizzo, modello e misure sono fissi, l'agente
sceglie soltanto il prompt e l'orientamento.
"""

from __future__ import annotations

import base64
import re
from typing import Any

import requests
from agent.image_gen_provider import DEFAULT_ASPECT_RATIO, resolve_aspect_ratio, save_b64_image, success_response
from agent.secret_scope import get_secret
from plugins.image_gen._common import StaticImageGenProvider, error_factory, prompt_required_error

NOME = "dojo-cloudflare"
MODELLO = "@cf/black-forest-labs/flux-2-klein-4b"
MISURE = {"landscape": (1024, 768), "square": (1024, 1024), "portrait": (768, 1024)}
# Connessione e lettura: ron1nOS aspetta la foto al massimo 5 minuti.
TIMEOUT = (15, 90)


def _credenziali() -> tuple[str, str]:
    return tuple((get_secret(k, "") or "").strip() for k in ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"))


def _estensione(dati: bytes) -> str | None:
    if dati.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if dati.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if dati[:4] == b"RIFF" and dati[8:12] == b"WEBP":
        return "webp"
    return None


def _motivo(risposta: requests.Response) -> str:
    """Il motivo di un errore HTTP, con cosa fare nei casi noti."""
    try:
        errori = risposta.json().get("errors") or []
        testo = "; ".join(str(e.get("message", "")) for e in errori)[:300]
    except (ValueError, AttributeError, TypeError):
        testo = ""
    if risposta.status_code in (401, 403):
        return f"Cloudflare rifiuta il token: controlla <AGENTE>_CLOUDFLARE_* in dojo.env ({testo})"
    if risposta.status_code == 429:
        return f"limite di Cloudflare raggiunto, la quota gratuita riparte a mezzanotte UTC ({testo})"
    return f"Cloudflare ha risposto {risposta.status_code} ({testo})"


class CloudflareImageGenProvider(StaticImageGenProvider):
    provider_id = NOME
    label = "Cloudflare Workers AI (dojo)"
    models = {MODELLO: {"display": "FLUX.2 Klein 4B", "strengths": "Foto, veloce", "price": "quota gratuita"}}
    default_model_id = MODELLO
    setup = dict(
        name="Cloudflare Workers AI", badge="free", tag="FLUX.2 Klein 4B; Account ID e token stanno in dojo.env",
        key="CLOUDFLARE_API_TOKEN", prompt="Token API Cloudflare (Workers AI)",
        url="https://dash.cloudflare.com/profile/api-tokens",
    )

    def is_available(self) -> bool:
        return all(_credenziali())

    def generate(self, prompt: str, aspect_ratio: str = DEFAULT_ASPECT_RATIO, **kwargs: Any) -> dict[str, Any]:
        prompt = (prompt or "").strip()
        aspetto = resolve_aspect_ratio(aspect_ratio)
        if not prompt:
            return prompt_required_error(NOME, aspetto)
        errore = error_factory(NOME, aspetto, model=MODELLO, prompt=prompt)
        if kwargs.get("image_url") or kwargs.get("reference_image_urls"):
            return errore("questo backend genera solo da testo", "modality_unsupported")
        account, token = _credenziali()
        if not account or not token:
            return errore("mancano <AGENTE>_CLOUDFLARE_ACCOUNT_ID o _API_TOKEN in dojo.env", "auth_required")
        if not re.fullmatch(r"[0-9a-f]{32}", account):
            return errore("<AGENTE>_CLOUDFLARE_ACCOUNT_ID non valido: sono 32 cifre esadecimali", "auth_required")

        larghezza, altezza = MISURE[aspetto]
        campi = {"prompt": prompt, "width": str(larghezza), "height": str(altezza)}
        try:
            risposta = requests.post(
                f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{MODELLO}",
                headers={"Authorization": f"Bearer {token}"},
                # L'API vuole multipart anche senza file: (None, valore) è un campo semplice.
                files={k: (None, v) for k, v in campi.items()},
                timeout=TIMEOUT,
                allow_redirects=False,
            )
        except requests.Timeout:
            return errore("Cloudflare non ha risposto in tempo", "timeout")
        except requests.RequestException as e:
            return errore(f"Cloudflare non raggiungibile ({type(e).__name__})", "connection_error")
        if risposta.status_code != 200:
            return errore(_motivo(risposta), "api_error")

        try:
            corpo = risposta.json()
            b64 = (corpo.get("result") or corpo)["image"]
            estensione = _estensione(base64.b64decode(b64, validate=True))
        except (ValueError, KeyError, TypeError, AttributeError):
            return errore("risposta di Cloudflare senza immagine", "empty_response")
        if not estensione:
            return errore("Cloudflare ha mandato un formato di immagine sconosciuto", "invalid_response")
        try:
            percorso = save_b64_image(b64, prefix="cloudflare_flux-2-klein-4b", extension=estensione)
        except Exception as e:  # noqa: BLE001 - l'agente deve ricevere il motivo
            return errore(f"foto non salvata: {e}", "io_error")
        return success_response(
            image=str(percorso), model=MODELLO, prompt=prompt, aspect_ratio=aspetto, provider=NOME,
            extra={"size": f"{larghezza}x{altezza}"},
        )


def register(ctx) -> None:
    ctx.register_image_gen_provider(CloudflareImageGenProvider())
