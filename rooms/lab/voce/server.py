"""Voce dei bot (ROOM-020): Pocket TTS con l'API audio in stile OpenAI e la
pagina per caricare e gestire le voci clonate.

Una voce è una cartella in VOCE_DATI: campione.wav, voce.json (nome, persona,
consenso) e stato.safetensors, il campione già elaborato per il modello. Un bot
chiede la voce `bot:<agente>`: quale sia si sceglie dalla pagina, in bot.json.
Senza login: lo proteggono la rete, Tailscale e Cloudflare Access.
"""

import ctypes
import gc
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("voce")

DATI = Path(os.environ.get("VOCE_DATI", "/dati"))
MODELLO = os.environ.get("VOCE_MODELLO", "italian_24l")
THREADS = int(os.environ.get("VOCE_THREADS", "4"))
PAUSA_MINUTI = float(os.environ.get("VOCE_PAUSA_MINUTI", "10"))
HOSTS = ["voce", "localhost", "127.0.0.1", *filter(None, os.environ.get("VOCE_HOSTS", "").split(","))]
# MB liberi sul mini PC: per caricare il modello (picco misurato 2,1 GB) e per
# generare quando è già caricato, più un margine per gli altri servizi.
SERVONO_CARICARE = 3200
SERVONO_PRONTO = 700
# I bot, separati da virgole: agente=nome=voce di partenza.
BOT = {
    agente: (nome, voce)
    for agente, nome, voce in (b.split("=") for b in os.environ.get("VOCE_BOT", "").split(",") if b)
}
PREFISSO_BOT = "bot:"
MAX_FILE = 25 * 2**20
MAX_TESTO = 4096
MIN_SECONDI, MAX_SECONDI = 5, 30
# Il testo che si accetta creando una voce: se cambia, cambia la versione.
CONSENSO_VERSIONE = 1
CONSENSO = (
    "Dichiaro che la voce è mia o che la persona registrata mi ha dato il consenso esplicito a clonarla "
    "e a usarla nei miei bot. Mi assumo la responsabilità dell'uso, non la userò per ingannare o "
    "danneggiare qualcuno e la eliminerò se la persona me lo chiede."
)
FORMATI = {
    "opus": ("audio/ogg", ["-c:a", "libopus", "-b:a", "48k", "-f", "ogg"]),
    "mp3": ("audio/mpeg", ["-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3"]),
    "wav": ("audio/wav", ["-c:a", "pcm_s16le", "-f", "wav"]),
    "flac": ("audio/flac", ["-c:a", "flac", "-f", "flac"]),
    "aac": ("audio/aac", ["-c:a", "aac", "-b:a", "128k", "-f", "adts"]),
}


class Voci:
    """Le voci su disco."""

    @staticmethod
    def chiave(nome: str) -> str:
        piatto = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", "-", piatto).strip("-")

    @classmethod
    def cartella(cls, nome: str) -> Path:
        chiave = cls.chiave(nome)
        if not chiave or len(nome) > 40:
            raise HTTPException(400, "Nome non valido: usa lettere e numeri, al massimo 40 caratteri.")
        return DATI / chiave

    @classmethod
    def trova(cls, nome: str) -> Path:
        cartella = cls.cartella(nome)
        if not (cartella / "voce.json").is_file():
            elenco = ", ".join(v["nome"] for v in cls.elenco()) or "nessuna"
            raise HTTPException(404, f"Voce «{nome}» non trovata. Voci: {elenco}.")
        return cartella

    @staticmethod
    def elenco() -> list[dict]:
        return [json.loads(f.read_text()) | {"id": f.parent.name} for f in sorted(DATI.glob("[a-z0-9]*/voce.json"))]


class Abbinamenti:
    """Quale voce usa ogni bot."""

    lock = threading.Lock()

    @staticmethod
    def leggi() -> dict[str, str]:
        file = DATI / "bot.json"
        scelte = json.loads(file.read_text()) if file.is_file() else {}
        return {agente: scelte.get(agente) or Voci.chiave(voce) for agente, (_, voce) in BOT.items()}

    @classmethod
    def scegli(cls, agente: str, chiave: str) -> None:
        with cls.lock:
            _scrivi(DATI / "bot.json", cls.leggi() | {agente: chiave})

    @classmethod
    def usata_da(cls, chiave: str) -> list[str]:
        return [BOT[agente][0] for agente, voce in cls.leggi().items() if voce == chiave]

    @classmethod
    def voce(cls, richiesta: str) -> Path:
        """La cartella della voce chiesta per nome o da un bot."""
        if not richiesta.startswith(PREFISSO_BOT):
            return Voci.trova(richiesta)
        agente = richiesta.removeprefix(PREFISSO_BOT)
        if agente not in BOT:
            raise HTTPException(404, f"Bot «{agente}» sconosciuto. Bot: {', '.join(BOT) or 'nessuno'}.")
        return Voci.trova(cls.leggi()[agente])


def ram_libera() -> int | None:
    try:
        for riga in Path("/proc/meminfo").read_text().splitlines():
            if riga.startswith("MemAvailable:"):
                return int(riga.split()[1]) // 1024
    except OSError:
        pass
    return None


class Motore:
    """Il modello: si carica al primo audio, uno alla volta, ed esce dalla RAM dopo una pausa."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.modello = None
        self.stati: dict[str, tuple[int, dict]] = {}
        self.ultimo = time.monotonic()

    def _pronto(self):
        servono, libera = SERVONO_PRONTO if self.modello else SERVONO_CARICARE, ram_libera()
        if libera is not None and libera < servono:
            raise HTTPException(
                503,
                f"Memoria insufficiente per generare un audio adesso: {libera} MB liberi, ne servono {servono}. "
                "Aspetta qualche minuto e riprova.",
            )
        if self.modello is None:
            import torch
            from pocket_tts import TTSModel

            torch.set_num_threads(THREADS)
            inizio = time.monotonic()
            self.modello = TTSModel.load_model(language=MODELLO)
            log.info("Modello %s caricato in %.1f s", MODELLO, time.monotonic() - inizio)
        return self.modello

    def _stato(self, cartella: Path) -> dict:
        from pocket_tts.models.model_state import export_model_state

        campione, file = cartella / "campione.wav", cartella / f"stato-{MODELLO}.safetensors"
        versione = campione.stat().st_mtime_ns
        if (noto := self.stati.get(cartella.name)) and noto[0] == versione:
            return noto[1]
        if file.is_file() and file.stat().st_mtime_ns >= versione:
            stato = self.modello.get_state_for_audio_prompt(file)
        else:
            stato = self.modello.get_state_for_audio_prompt(campione, truncate=True)
            provvisorio = file.with_suffix(".tmp")
            export_model_state(stato, provvisorio)
            provvisorio.replace(file)
        self.stati[cartella.name] = (versione, stato)
        return stato

    def genera(self, cartella: Path, testo: str) -> tuple[bytes, int]:
        with self.lock:
            try:
                inizio = time.monotonic()
                modello = self._pronto()
                audio = modello.generate_audio(self._stato(cartella), testo)
                campioni = (audio.clamp(-1, 1) * 32767).short().cpu().numpy()
                log.info(
                    "Voce %s: %d caratteri, %.1f s di audio in %.1f s",
                    cartella.name, len(testo), len(campioni) / modello.sample_rate, time.monotonic() - inizio,
                )
                return campioni.tobytes(), modello.sample_rate
            finally:
                self.ultimo = time.monotonic()

    def dimentica(self, chiave: str) -> None:
        self.stati.pop(chiave, None)

    def scarica_se_fermo(self) -> None:
        with self.lock:
            if self.modello is None or time.monotonic() - self.ultimo < PAUSA_MINUTI * 60:
                return
            self.modello = None
            self.stati.clear()
            gc.collect()
            try:
                ctypes.CDLL("libc.so.6").malloc_trim(0)
            except (OSError, AttributeError):
                pass
            log.info("Modello scaricato dopo %g minuti di pausa", PAUSA_MINUTI)


motore = Motore()


def ffmpeg(argomenti: list[str], dentro: bytes | None = None) -> bytes:
    try:
        esito = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", *argomenti], input=dentro, capture_output=True, timeout=60, check=True
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        log.warning("ffmpeg: %s", (e.stderr or b"").decode(errors="replace")[-300:])
        raise HTTPException(400, "Audio non leggibile: prova con un file WAV, M4A o MP3.") from e
    return esito.stdout


def _guardia() -> None:
    while True:
        time.sleep(30)
        try:
            motore.scarica_se_fermo()
        except Exception:
            log.exception("Scarico del modello non riuscito")


@asynccontextmanager
async def vita(_: FastAPI):
    DATI.mkdir(parents=True, exist_ok=True)
    if PAUSA_MINUTI > 0:
        threading.Thread(target=_guardia, daemon=True).start()
    yield


app = FastAPI(title="Voce", lifespan=vita, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def stesso_sito(request: Request, call_next):
    """Un altro sito aperto nel browser non può creare o cancellare voci."""
    origine = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origine and urlsplit(origine).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "Richiesta da un altro sito."}, 403)
    risposta = await call_next(request)
    risposta.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; "
        "media-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    )
    risposta.headers["X-Content-Type-Options"] = "nosniff"
    return risposta


app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)


@app.exception_handler(HTTPException)
async def errore(_: Request, e: HTTPException):
    # `error.message` è la forma che legge il client OpenAI dei bot.
    return JSONResponse({"detail": e.detail, "error": {"message": e.detail}}, e.status_code)


@app.get("/health")
def health():
    return {"ok": True, "modello": MODELLO, "caricato": motore.modello is not None}


@app.get("/", response_class=HTMLResponse)
def pagina():
    return (Path(__file__).parent / "pagina.html").read_text()


@app.get("/voci")
def voci():
    bot = [{"id": a, "nome": BOT[a][0], "voce": v} for a, v in Abbinamenti.leggi().items()]
    return {"voci": Voci.elenco(), "bot": bot, "consenso": CONSENSO, "min": MIN_SECONDI, "max": MAX_SECONDI}


def _consenso(persona: str, consenso: bool) -> dict:
    if not consenso:
        raise HTTPException(400, "Senza la conferma del consenso la voce non si salva.")
    persona = persona.strip()
    if not 2 <= len(persona) <= 80:
        raise HTTPException(400, "Scrivi di chi è la voce.")
    return {
        "persona": persona,
        "consenso": {
            "versione": CONSENSO_VERSIONE,
            "testo": CONSENSO,
            "data": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
    }


def _scrivi(file: Path, dati: dict) -> None:
    provvisorio = file.with_suffix(".tmp")
    provvisorio.write_text(json.dumps(dati, ensure_ascii=False, indent=2))
    provvisorio.replace(file)


@app.post("/voci", status_code=201)
def crea(
    nome: str = Form(), persona: str = Form(), consenso: bool = Form(False), sostituisci: bool = Form(False),
    campione: UploadFile = File(),
):
    dichiarazione = _consenso(persona, consenso)
    nome = " ".join(nome.split())
    cartella = Voci.cartella(nome)
    if (cartella / "voce.json").exists() and not sostituisci:
        raise HTTPException(409, f"La voce «{nome}» esiste già.")
    dati = campione.file.read(MAX_FILE + 1)
    if len(dati) > MAX_FILE:
        raise HTTPException(413, "File troppo grande: al massimo 25 MB.")
    with tempfile.TemporaryDirectory() as t:
        # Da file e non da pipe: gli M4A dell'iPhone vogliono tornare indietro.
        grezzo, pulito = Path(t) / "grezzo", Path(t) / "campione.wav"
        grezzo.write_bytes(dati)
        ffmpeg([
            "-protocol_whitelist", "file", "-i", str(grezzo), "-map", "0:a:0", "-t", str(MAX_SECONDI),
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(pulito),
        ])
        secondi = max(0, pulito.stat().st_size - 44) / 48000
        if secondi < MIN_SECONDI:
            raise HTTPException(400, f"Campione troppo breve: {secondi:.0f} secondi, ne servono almeno {MIN_SECONDI}.")
        with motore.lock:
            cartella.mkdir(parents=True, exist_ok=True)
            for vecchio in cartella.glob("stato-*"):
                vecchio.unlink()
            shutil.copyfile(pulito, cartella / "campione.wav")
            motore.dimentica(cartella.name)
            scheda = {"nome": nome, "secondi": round(secondi, 1)} | dichiarazione
            _scrivi(cartella / "voce.json", scheda)
    log.info("Voce %s salvata, %.1f s di campione", cartella.name, secondi)
    return scheda | {"id": cartella.name}


class Dichiarazione(BaseModel):
    persona: str
    consenso: bool = False


@app.post("/voci/{nome}/consenso")
def conferma(nome: str, d: Dichiarazione):
    file = Voci.trova(nome) / "voce.json"
    scheda = json.loads(file.read_text()) | _consenso(d.persona, d.consenso)
    _scrivi(file, scheda)
    return scheda


@app.delete("/voci/{nome}", status_code=204)
def elimina(nome: str):
    cartella = Voci.trova(nome)
    if bot := Abbinamenti.usata_da(cartella.name):
        raise HTTPException(409, f"La usa {' e '.join(bot)}: prima scegli un'altra voce per il bot.")
    with motore.lock:
        shutil.rmtree(cartella)
        motore.dimentica(cartella.name)
    log.info("Voce %s eliminata", cartella.name)
    return Response(status_code=204)


@app.get("/voci/{nome}/campione")
def campione(nome: str):
    return FileResponse(Voci.trova(nome) / "campione.wav", media_type="audio/wav", headers={"Cache-Control": "no-store"})


class Scelta(BaseModel):
    voce: str


@app.put("/bot/{agente}")
def scegli(agente: str, s: Scelta):
    if agente not in BOT:
        raise HTTPException(404, "Bot sconosciuto.")
    cartella = Voci.trova(s.voce)
    if not json.loads((cartella / "voce.json").read_text()).get("consenso"):
        raise HTTPException(400, "Prima conferma il consenso di questa voce.")
    Abbinamenti.scegli(agente, cartella.name)
    log.info("Bot %s: voce %s", agente, cartella.name)
    return {"id": agente, "voce": cartella.name}


class Parlato(BaseModel):
    input: str = Field(min_length=1, max_length=MAX_TESTO)
    voice: str
    model: str = "pocket"
    response_format: str = "mp3"


@app.post("/v1/audio/speech")
def parla(p: Parlato):
    if p.response_format not in FORMATI:
        raise HTTPException(400, f"Formato non supportato. Validi: {', '.join(FORMATI)}.")
    testo = " ".join(p.input.split())
    if not testo:
        raise HTTPException(400, "Il testo è vuoto.")
    pcm, frequenza = motore.genera(Abbinamenti.voce(p.voice), testo)
    tipo, uscita = FORMATI[p.response_format]
    if p.response_format == "wav":
        import io
        import wave

        dentro = io.BytesIO()
        with wave.open(dentro, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(frequenza)
            w.writeframes(pcm)
        return Response(dentro.getvalue(), media_type=tipo)
    audio = ffmpeg(["-f", "s16le", "-ar", str(frequenza), "-ac", "1", "-i", "pipe:0", *uscita, "pipe:1"], pcm)
    return Response(audio, media_type=tipo)
