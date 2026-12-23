"""I grafici di chopper, disegnati con Pillow (ROOM-018).

Ogni funzione prende la risposta di ron1nOS e torna un PNG: i numeri non
passano dal modello. Un dato che non basta per un grafico è un ValueError.
"""

from __future__ import annotations

import io
import math
from datetime import date

from PIL import Image, ImageDraw, ImageFont

L, A = 1200, 800
# Si disegna al doppio e si riduce: Pillow non ha l'antialias sulle linee.
S = 2
SX, DX, SU, GIU = 110, 1080, 190, 710
FONDO, TESTO, TESTO2 = "#ffffff", "#191919", "#666666"
GRIGLIA, ASSE, BLU, VELO = "#e7e7e7", "#c2c2c2", "#257de0", "#cce3fd"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans{}.ttf"
MESI = "gen feb mar apr mag giu lug ago set ott nov dic".split()


def numero(v: float, decimali: int = 0) -> str:
    """Un numero all'italiana: 2.150 e 78,4."""
    testo = f"{v:,.{decimali}f}"
    if decimali:
        testo = testo.rstrip("0").rstrip(".")
    return testo.translate(str.maketrans(",.", ".,"))


def _giorno(d: date) -> str:
    return f"{d.day} {MESI[d.month - 1]}"


class Tela:
    """Il foglio con titolo e sottotitolo; le misure sono quelle finali."""

    def __init__(self, titolo: str, sotto: str) -> None:
        self.img = Image.new("RGB", (L * S, A * S), FONDO)
        self.d = ImageDraw.Draw(self.img)
        self.testo(60, 62, self.entro(titolo, 40, L - 120, True), 40, ancora="lm", grassetto=True)
        self.testo(60, 116, self.entro(sotto, 25, L - 120), 25, TESTO2, "lm")

    @staticmethod
    def font(misura: int, grassetto: bool = False):
        return ImageFont.truetype(FONT.format("-Bold" if grassetto else ""), misura * S)

    def larghezza(self, testo: str, misura: int, grassetto: bool = False) -> float:
        return self.d.textlength(testo, font=self.font(misura, grassetto)) / S

    def entro(self, testo: str, misura: int, spazio: float, grassetto: bool = False) -> str:
        testo = " ".join(str(testo).split())
        if self.larghezza(testo, misura, grassetto) <= spazio:
            return testo
        while testo and self.larghezza(testo + "…", misura, grassetto) > spazio:
            testo = testo[:-1]
        return testo.rstrip() + "…"

    def testo(self, x, y, testo, misura=22, colore=TESTO, ancora="mm", grassetto=False) -> None:
        self.d.text((x * S, y * S), testo, fill=colore, font=self.font(misura, grassetto), anchor=ancora)

    def linea(self, punti, colore, spessore) -> None:
        self.d.line([(x * S, y * S) for x, y in punti], fill=colore, width=round(spessore * S), joint="curve")

    def punto(self, x, y, colore=BLU, r=7) -> None:
        for raggio, c in ((r + 3, FONDO), (r, colore)):
            self.d.ellipse([(x - raggio) * S, (y - raggio) * S, (x + raggio) * S, (y + raggio) * S], fill=c)

    def barra(self, x0, y0, x1, y1, colore, angoli) -> None:
        r = max(0, min(5, abs(x1 - x0) / 2, abs(y1 - y0) / 2))
        self.d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], r * S, fill=colore, corners=angoli)

    def png(self) -> bytes:
        out = io.BytesIO()
        self.img.resize((L, A), Image.Resampling.LANCZOS).save(out, "PNG", optimize=True)
        return out.getvalue()


def _tacche(minimo: float, massimo: float, quante: int = 5) -> list[float]:
    """Valori tondi che coprono da minimo a massimo."""
    ampiezza = (massimo - minimo) or max(abs(massimo) * 0.1, 1)
    grezzo = ampiezza / quante
    base = 10 ** math.floor(math.log10(grezzo))
    passo = next(m * base for m in (1, 2, 2.5, 5, 10) if m * base >= grezzo)
    primo = math.floor(minimo / passo)
    ultimo = max(math.ceil(massimo / passo), primo + 1)
    return [round(i * passo, 6) for i in range(primo, ultimo + 1)]


def _assi(t: Tela, tacche: list[float], inizio: date, fine: date):
    """Griglia, etichette e le due scale (giorno -> x, valore -> y)."""
    giorni = max((fine - inizio).days, 1)

    def x(d: date) -> float:
        return SX + 20 + (d - inizio).days / giorni * (DX - SX - 40)

    def y(v: float) -> float:
        return GIU - (v - tacche[0]) / (tacche[-1] - tacche[0]) * (GIU - SU)

    for v in tacche:
        t.linea([(SX, y(v)), (DX, y(v))], ASSE if v == tacche[0] else GRIGLIA, 1)
        t.testo(SX - 14, y(v), numero(v, 2), 21, TESTO2, "rm")
    passi = min(giorni, 5)
    for i in range(passi + 1):
        g = date.fromordinal(inizio.toordinal() + round(giorni * i / passi))
        t.testo(x(g), GIU + 32, _giorno(g), 21, TESTO2)
    return x, y


def _linea(titolo: str, sotto: str, punti: list[tuple[date, float]], unita: str) -> bytes:
    if len(punti) < 2:
        raise ValueError("servono almeno due misure per un grafico: rispondi con il numero")
    t = Tela(titolo, sotto)
    valori = [v for _, v in punti]
    margine = (max(valori) - min(valori)) * 0.1
    x, y = _assi(t, _tacche(max(0, min(valori) - margine), max(valori) + margine), punti[0][0], punti[-1][0])
    xy = [(x(g), y(v)) for g, v in punti]
    t.linea(xy, BLU, 3)
    for p in xy if len(xy) <= 30 else (xy[0], xy[-1]):
        t.punto(*p)
    # Solo il primo e l'ultimo valore, dalla parte opposta alla linea.
    for i, vicino in ((0, 1), (-1, -2)):
        su = xy[i][1] <= xy[vicino][1]
        t.testo(xy[i][0], xy[i][1] + (-30 if su else 30), f"{numero(valori[i], 1)} {unita}", 24,
                ancora="rm" if i else "lm", grassetto=True)
    return t.png()


def _righe(titolo: str, sotto: str, righe: list[tuple[str, float, float | None]], unita: str) -> bytes:
    """Barre orizzontali: nome, valore e, se c'è, obiettivo come tacca scura."""
    t = Tela(titolo, sotto)
    massimo = max(max(v, o or 0) for _, v, o in righe) or 1
    sinistra, spazio = 270, 640
    passo = min(170, (GIU - SU + 40) / len(righe))
    for i, (nome, v, obiettivo) in enumerate(righe):
        cy = SU + passo * (i + 0.5)
        t.testo(sinistra - 20, cy, t.entro(nome, 25, 190), 25, ancora="rm")
        fine = sinistra + v / massimo * spazio
        if v > 0:
            t.barra(sinistra, cy - 12, max(fine, sinistra + 2), cy + 12, BLU, (False, True, True, False))
        testo = f"{numero(v, 1)} {unita}".strip()
        if obiettivo:
            ox = sinistra + obiettivo / massimo * spazio
            t.linea([(ox, cy - 21), (ox, cy + 21)], TESTO, 4)
            fine = max(fine, ox)
            testo += f" su {numero(obiettivo)}"
        t.testo(fine + 16, cy, testo, 24, ancora="lm", grassetto=True)
    t.linea([(sinistra, SU), (sinistra, SU + passo * len(righe))], ASSE, 1)
    if any(o for _, _, o in righe):
        t.linea([(62, 757), (62, 783)], TESTO, 4)
        t.testo(78, 770, "obiettivo di oggi", 21, TESTO2, "lm")
    return t.png()


def peso(dati: dict) -> bytes:
    punti = [(date.fromisoformat(p["date"]), p["kg"]) for p in dati["weight"]["points"]]
    return _linea("Peso", f"kg, ultimi {dati['days']} giorni", punti, "kg")


def calorie(dati: dict) -> bytes:
    serie = [(date.fromisoformat(g["date"]), g) for g in dati["series"]]
    registrati = [g for _, g in serie if g["logged"]]
    if len(registrati) < 2:
        raise ValueError("meno di due giorni registrati: niente grafico")
    t = Tela("Calorie al giorno", f"kcal, ultimi {dati['days']} giorni · {len(registrati)} registrati, "
             f"media {numero(dati['averageKcal'] or 0)}")
    massimo = max(max(g["kcal"], g["goalKcal"] or 0) for _, g in serie)
    x, y = _assi(t, _tacche(0, massimo), serie[0][0], serie[-1][0])
    passo = (DX - SX - 40) / max(len(serie) - 1, 1)
    largo = min(24, passo - 2)
    for d, g in serie:
        if g["logged"] and g["kcal"] > 0:
            t.barra(x(d) - largo / 2, y(g["kcal"]), x(d) + largo / 2, GIU, BLU, (True, True, False, False))
    # L'obiettivo cambia nel tempo: un gradino al giorno, sopra le barre.
    for d, g in serie:
        if g["goalKcal"]:
            t.linea([(x(d) - passo / 2, y(g["goalKcal"])), (x(d) + passo / 2, y(g["goalKcal"]))], TESTO, 3)
    if any(g["goalKcal"] for _, g in serie):
        t.barra(60, 761, 78, 779, BLU, (True,) * 4)
        t.testo(88, 770, "mangiate", 21, TESTO2, "lm")
        t.linea([(220, 770), (250, 770)], TESTO, 3)
        t.testo(260, 770, "obiettivo", 21, TESTO2, "lm")
    return t.png()


def macro(dati: dict) -> bytes:
    if not dati["macros"]:
        raise ValueError("nessun giorno registrato: niente grafico")
    obiettivo = dati["goal"] or {}
    nomi = (("Proteine", "protein"), ("Carboidrati", "carbs"), ("Grassi", "fat"))
    logged = sum(1 for g in dati["series"] if g["logged"])
    return _righe("Macro, media al giorno", f"grammi, {logged} giorni registrati su {dati['days']}",
                  [(n, dati["macros"][k], obiettivo.get(k)) for n, k in nomi], "g")


def esercizio(dati: dict) -> bytes:
    periodo = {"3m": "ultimi 3 mesi", "6m": "ultimi 6 mesi", "1y": "ultimo anno", "all": "da sempre"}[dati["range"]]
    campo, cosa, unita = (("bestDurationSeconds", "secondi, serie più lunga", "s") if dati["timed"]
                          else ("best1RMKg", "kg, massimale stimato", "kg"))
    punti = [(date.fromisoformat(p["day"]), p[campo]) for p in dati["points"] if p[campo]]
    return _linea(dati["name"], f"{cosa} per seduta, {periodo}", punti, unita)


def gruppi_muscolari(dati: dict) -> bytes:
    # L'ultima settimana è quella in corso: abbasserebbe la media.
    settimane = dati["weeks"][:-1]
    totali = {g: 0 for g in dati["groups"]}
    for s in settimane:
        for g in s["groups"]:
            totali[g["group"]] = totali.get(g["group"], 0) + g["sets"]
    righe = sorted(((str(g or "non assegnato").capitalize(), n / len(settimane), None)
                    for g, n in totali.items() if n), key=lambda r: -r[1])
    if not righe:
        raise ValueError("nessuna serie nelle settimane complete del periodo: niente grafico")
    quante = "nell'ultima settimana completa" if len(settimane) == 1 else f"media delle ultime {len(settimane)} settimane complete"
    return _righe("Serie a settimana per gruppo", quante, righe, "")
