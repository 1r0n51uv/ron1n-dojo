"""Prova del servizio voce (ROOM-020) con un modello finto: senza pesi né rete.

docker run --rm -i -e VOCE_DATI=/tmp/dati -w /app <immagine> python - < rooms/lab/tests/voce.py
"""

import io
import math
import os
import struct
import sys
import wave

sys.path.insert(0, "/app")
os.environ["VOCE_BOT"] = "concierge=Nico Robin=Prova Uno,chopper=Chopper=Assente"
import server
import torch
from fastapi.testclient import TestClient


class Finto:
    sample_rate = 24000

    def generate_audio(self, stato, testo):
        return torch.sin(torch.arange(24000) / 20) * 0.5


def wav(secondi):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(i / 9))) for i in range(16000 * secondi)))
    return b.getvalue()


server.motore._pronto = lambda: Finto()
server.motore._stato = lambda cartella: {}
with TestClient(server.app, base_url="http://localhost") as c:

    def crea(secondi=8, **campi):
        dati = {"nome": "Prova Uno", "persona": "Mario Rossi", "consenso": "true"} | campi
        return c.post("/voci", data=dati, files={"campione": ("a", wav(secondi))})

    assert c.get("/health").json()["ok"]
    assert "Voci dei bot" in c.get("/").text
    assert crea(consenso="false").status_code == 400
    assert crea(persona=" ").status_code == 400
    assert crea(secondi=2).status_code == 400
    assert crea(nome="../..").status_code == 400
    assert c.post("/voci", data={"nome": "x", "persona": "Mario", "consenso": "true"}, files={"campione": ("a", b"no")}).status_code == 400
    assert c.get("/voci").json()["voci"] == []
    r = crea()
    assert r.status_code == 201 and r.json()["id"] == "prova-uno", r.text
    assert r.json()["consenso"]["testo"] == server.CONSENSO
    assert crea().status_code == 409
    assert crea(secondi=40, sostituisci="true").json()["secondi"] == 30
    assert c.get("/voci/Prova Uno/campione").content[:4] == b"RIFF"
    for formato, inizio in {"opus": b"OggS", "wav": b"RIFF", "flac": b"fLaC", "mp3": b"", "aac": b""}.items():
        r = c.post("/v1/audio/speech", json={"model": "x", "voice": "Prova Uno", "input": "Ciao", "response_format": formato})
        assert r.status_code == 200 and r.content.startswith(inizio) and len(r.content) > 500, (formato, r.text[:200])
    r = c.post("/v1/audio/speech", json={"voice": "Nessuno", "input": "Ciao"})
    assert r.status_code == 404 and "Prova Uno" in r.json()["error"]["message"]
    # Ogni bot ha la sua voce, scelta dalla pagina.
    def bot(agente):
        return c.post("/v1/audio/speech", json={"voice": f"bot:{agente}", "input": "Ciao"}).status_code

    assert (bot("concierge"), bot("chopper"), bot("altro")) == (200, 404, 404)
    assert c.put("/bot/altro", json={"voce": "prova-uno"}).status_code == 404
    assert c.put("/bot/chopper", json={"voce": "assente"}).status_code == 404
    assert c.put("/bot/chopper", json={"voce": "prova-uno"}).status_code == 200
    assert bot("chopper") == 200
    r = c.delete("/voci/prova-uno")
    assert r.status_code == 409 and "Nico Robin e Chopper" in r.json()["detail"]
    assert crea(nome="Due").status_code == 201
    scheda = server.DATI / "due" / "voce.json"
    intera = scheda.read_text()
    scheda.write_text('{"nome": "Due", "secondi": 8, "consenso": null}')
    assert c.put("/bot/chopper", json={"voce": "due"}).status_code == 400
    scheda.write_text(intera)
    for agente in ("concierge", "chopper"):
        assert c.put(f"/bot/{agente}", json={"voce": "due"}).status_code == 200
    assert {b["voce"] for b in c.get("/voci").json()["bot"]} == {"due"}
    # Un altro sito, o un altro nome, non passa.
    assert c.delete("/voci/prova-uno", headers={"Origin": "https://altro.example"}).status_code == 403
    assert c.get("/voci", headers={"Host": "altro.example"}).status_code == 400
    assert c.delete("/voci/prova-uno", headers={"Origin": "http://localhost"}).status_code == 204
    assert [v["id"] for v in c.get("/voci").json()["voci"]] == ["due"]

server.ram_libera = lambda: 100
try:
    server.Motore()._pronto()
    raise SystemExit("manca l'errore sulla memoria")
except server.HTTPException as e:
    assert e.status_code == 503
print("voce ok")
