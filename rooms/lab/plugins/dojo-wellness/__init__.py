"""I dati di benessere di ron1nOS per chopper (ROOM-018).

Il token di ron1nOS vale per tutte le sue rotte, documenti compresi: il
confine lo mette questo plugin. L'agente non sceglie mai un indirizzo, ma una
risorsa o un'azione degli elenchi qui sotto; il resto di ron1nOS e ogni
modifica agli allenamenti restano fuori.

- ``wellness_leggi``: solo GET, nutrizione e allenamento.
- ``wellness_modifica``: solo dieta. Prima di ogni chiamata l'hook
  ``pre_tool_call`` chiede la tua approvazione a Hermes, che senza risposta la
  blocca. La richiesta mostra i dati veri, non solo il riassunto dell'agente.
- ``wellness_calcola``: formule, senza rete.
"""

from __future__ import annotations

import json
import re
import uuid
from urllib.parse import quote

import requests
from agent.secret_scope import get_secret

# Inoltro TCP verso ron1nOS sulla rete interna (compose.yaml).
BASE = "http://ron1nos-proxy:8080/api/v1"
TIMEOUT = (10, 60)
MAX_CARATTERI = 60_000
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)

# risorsa: (percorso, parametri ammessi). {id} è un uuid, {nome} testo libero.
LETTURE: dict[str, tuple[str, tuple[str, ...]]] = {
    "giorno": ("/nutrition/day", ("date",)),
    "settimana": ("/nutrition/week", ("from",)),
    "andamento": ("/nutrition/report", ("days",)),
    "obiettivi": ("/nutrition/goals", ("date",)),
    "ricette": ("/nutrition/recipes", ()),
    "ricetta": ("/nutrition/recipes/{id}", ()),
    "template": ("/nutrition/templates", ()),
    "integratori": ("/nutrition/supplements", ()),
    "spesa": ("/nutrition/shopping", ()),
    "alimenti_personali": ("/nutrition/foods", ()),
    "alimenti_recenti": ("/nutrition/foods/recent", ("slot",)),
    "cerca_alimenti": ("/nutrition/foods/search", ("q", "italy")),
    "allenamento_riepilogo": ("/workout/summary", ()),
    "allenamento_sessioni": ("/workout/sessions", ("routine", "cursor")),
    "allenamento_sessione": ("/workout/sessions/{id}", ()),
    "allenamento_routine": ("/workout/routines", ()),
    "allenamento_esercizi": ("/workout/exercises", ("q", "sort", "limit")),
    "allenamento_esercizio": ("/workout/exercises/{nome}", ("range",)),
    "allenamento_record": ("/workout/records", ("days", "limit")),
    "allenamento_gruppi_muscolari": ("/workout/muscle-groups", ("weeks",)),
}

# azione: (metodo, percorso). Niente eliminazioni di ricette, template,
# alimenti o integratori, e niente sotto /workout.
MODIFICHE: dict[str, tuple[str, str]] = {
    "pianifica_pasto": ("PUT", "/nutrition/plans"),
    "togli_pasto_pianificato": ("DELETE", "/nutrition/plans/{id}"),
    "segna_pasto": ("PUT", "/nutrition/plans/{id}/status"),
    "registra_pasto": ("POST", "/nutrition/meals"),
    "crea_template": ("POST", "/nutrition/templates"),
    "modifica_template": ("PUT", "/nutrition/templates/{id}"),
    "programma_template": ("POST", "/nutrition/templates/{id}/schedule"),
    "crea_ricetta": ("POST", "/nutrition/recipes"),
    "modifica_ricetta": ("PUT", "/nutrition/recipes/{id}"),
    "cambia_obiettivo": ("POST", "/nutrition/goals"),
    "crea_integratore": ("POST", "/nutrition/supplements"),
    "modifica_integratore": ("PATCH", "/nutrition/supplements/{id}"),
    "segna_integratore": ("PUT", "/nutrition/supplements/{id}/taken"),
    "aggiungi_acqua": ("POST", "/nutrition/water"),
    "genera_spesa": ("POST", "/nutrition/shopping/generate"),
}

LEGGI = {
    "name": "wellness_leggi",
    "description": (
        "Legge i dati di ron1nOS su nutrizione e allenamento. Parametri per risorsa: "
        "giorno/obiettivi date=AAAA-MM-GG; settimana from=un lunedì; andamento days=30|90 (kcal, macro, aderenza, peso); "
        "cerca_alimenti q=testo; alimenti_recenti slot; allenamento_sessioni routine, cursor; "
        "allenamento_esercizi q, sort=recent|sets, limit; allenamento_esercizio range=3m|6m|1y|all; "
        "allenamento_record days, limit; allenamento_gruppi_muscolari weeks. "
        "`id` serve a ricetta e allenamento_sessione, `nome` ad allenamento_esercizio."),
    "parameters": {
        "type": "object",
        "properties": {
            "risorsa": {"type": "string", "enum": list(LETTURE)},
            "id": {"type": "string"},
            "nome": {"type": "string"},
            "parametri": {"type": "object", "additionalProperties": {"type": ["string", "integer"]}},
        },
        "required": ["risorsa"],
    },
}
MODIFICA = {
    "name": "wellness_modifica",
    "description": (
        "Cambia la dieta su ron1nOS. Chiede da solo l'approvazione dell'utente: se è negata o scade, non riprovare. "
        "Slot: breakfast, morning_snack, lunch, afternoon_snack, dinner. RIGA = {foodId, grams} oppure "
        "{food: risultato di cerca_alimenti con id null, grams} oppure {recipeId, factor}. `dati` per azione: "
        "pianifica_pasto {date, slot, items:[RIGA]} (sostituisce il piano di quello slot); togli_pasto_pianificato nessuno; "
        "segna_pasto {status: planned|eaten|skipped}; registra_pasto {date, slot, items:[RIGA]}; "
        "crea_template/modifica_template {name, cells:[{weekday 1-7, slot, recipeId oppure foodId+grams}]} "
        "(la modifica sostituisce tutta la griglia); programma_template {from, until}; "
        "crea_ricetta/modifica_ricetta {name, notes, categories, steps:[testo], items:[{foodId|food, grams}]} "
        "(la modifica sostituisce nome, note e alimenti); "
        "cambia_obiettivo {kcal, protein, carbs, fat, waterMl, effectiveFrom} (rifiutato se arriva da YAZIO); "
        "crea_integratore {name, dose, schedule}; modifica_integratore {name, dose, schedule, active}; "
        "segna_integratore {date, taken}; aggiungi_acqua {date, ml}; genera_spesa {from, to}. "
        "`id` è quello del piano, template, ricetta o integratore."),
    "parameters": {
        "type": "object",
        "properties": {
            "azione": {"type": "string", "enum": list(MODIFICHE)},
            "id": {"type": "string"},
            "dati": {"type": "object"},
            "riepilogo": {
                "type": "string",
                "description": "Cosa cambia, in italiano, con nomi e quantità al posto degli id: lo legge l'utente.",
            },
        },
        "required": ["azione", "riepilogo"],
    },
}
CALCOLA = {
    "name": "wellness_calcola",
    "description": (
        "Calcoli, senza salvare niente. fabbisogno: peso_kg, altezza_cm, eta, sesso (M|F), attivita 1-5 "
        "(sedentario, leggera, moderata, intensa, estrema), Mifflin-St Jeor. "
        "massimale: carico_kg, ripetizioni 1-12, 1RM stimato e percentuali."),
    "parameters": {
        "type": "object",
        "properties": {
            "calcolo": {"type": "string", "enum": ["fabbisogno", "massimale"]},
            "peso_kg": {"type": "number"},
            "altezza_cm": {"type": "number"},
            "eta": {"type": "integer"},
            "sesso": {"type": "string", "enum": ["M", "F"]},
            "attivita": {"type": "integer", "minimum": 1, "maximum": 5},
            "carico_kg": {"type": "number"},
            "ripetizioni": {"type": "integer"},
        },
        "required": ["calcolo"],
    },
}


def _token() -> str:
    return (get_secret("RON1NOS_TOKEN", "") or "").strip()


def _percorso(modello: str, args: dict) -> str:
    if "{id}" in modello:
        ident = str(args.get("id") or "").strip()
        if not UUID.fullmatch(ident):
            raise ValueError("serve `id`, un uuid preso da wellness_leggi")
        return modello.replace("{id}", ident)
    if "{nome}" in modello:
        nome = str(args.get("nome") or "").strip()
        # "." e ".." cambierebbero rotta anche dopo la codifica.
        if not nome or nome in (".", ".."):
            raise ValueError("serve `nome`, quello dell'esercizio")
        return modello.replace("{nome}", quote(nome, safe=""))
    return modello


def _chiama(metodo: str, percorso: str, **kwargs) -> dict:
    token = _token()
    if not token:
        raise ValueError("manca CHOPPER_RON1NOS_TOKEN in dojo.env")
    with requests.Session() as s:
        # ron1nOS sta sulla rete interna: niente proxy dell'egress.
        s.trust_env = False
        r = s.request(
            metodo, BASE + percorso, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT,
            allow_redirects=False, **kwargs)
    if r.status_code == 401:
        raise ValueError("ron1nOS rifiuta il token: controlla CHOPPER_RON1NOS_TOKEN in dojo.env")
    if r.status_code == 204:
        return {"ok": True}
    try:
        corpo = r.json()
    except ValueError:
        corpo = None
    if not 200 <= r.status_code < 300:
        motivo = corpo.get("message") or corpo.get("error") if isinstance(corpo, dict) else None
        raise ValueError(f"ron1nOS ha risposto {r.status_code}: {motivo or 'nessun dettaglio'}")
    return {"ok": True, "dati": corpo}


def _snellisci(risorsa: str, dati):
    """L'elenco delle ricette senza alimenti, passi e foto: il dettaglio è `ricetta`."""
    if risorsa == "ricette" and isinstance(dati, dict):
        campi = ("id", "name", "categories", "grams", "kcal", "protein", "carbs", "fat")
        return {"recipes": [{k: r.get(k) for k in campi} for r in dati.get("recipes", [])]}
    return dati


def _json(valore) -> str:
    return json.dumps(valore, ensure_ascii=False, separators=(",", ":"))


def _errore(e: Exception) -> str:
    if isinstance(e, requests.RequestException):
        return _json({"ok": False, "errore": f"ron1nOS non raggiungibile ({type(e).__name__})"})
    return _json({"ok": False, "errore": str(e)})


def leggi(args: dict, **_) -> str:
    try:
        risorsa = args.get("risorsa")
        if risorsa not in LETTURE:
            raise ValueError(f"risorsa sconosciuta: {risorsa}")
        modello, ammessi = LETTURE[risorsa]
        parametri = args.get("parametri") or {}
        estranei = set(parametri) - set(ammessi)
        if estranei:
            raise ValueError(f"parametri non validi per {risorsa}: {', '.join(sorted(estranei))}")
        esito = _chiama("GET", _percorso(modello, args), params=parametri)
        esito["dati"] = _snellisci(risorsa, esito.get("dati"))
        testo = _json(esito)
        if len(testo) > MAX_CARATTERI:
            return _json({"ok": True, "troncato": True, "testo": testo[:MAX_CARATTERI]})
        return testo
    except Exception as e:  # noqa: BLE001 - l'errore torna all'agente, non ferma il turno
        return _errore(e)


def modifica(args: dict, **_) -> str:
    try:
        azione = args.get("azione")
        if azione not in MODIFICHE:
            raise ValueError(f"azione sconosciuta: {azione}")
        metodo, modello = MODIFICHE[azione]
        corpo = {} if metodo == "DELETE" else {"json": args.get("dati") or {}}
        return _json(_chiama(metodo, _percorso(modello, args), **corpo))
    except Exception as e:  # noqa: BLE001
        return _errore(e)


def calcola(args: dict, **_) -> str:
    def numero(chiave: str, minimo: float, massimo: float) -> float:
        v = args.get(chiave)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not minimo <= v <= massimo:
            raise ValueError(f"{chiave}: serve un numero fra {minimo} e {massimo}")
        return v

    try:
        if args.get("calcolo") == "fabbisogno":
            peso, altezza, eta = numero("peso_kg", 30, 300), numero("altezza_cm", 120, 230), numero("eta", 18, 100)
            fattore = (1.2, 1.375, 1.55, 1.725, 1.9)[int(numero("attivita", 1, 5)) - 1]
            if args.get("sesso") not in ("M", "F"):
                raise ValueError("sesso: M o F")
            basale = 10 * peso + 6.25 * altezza - 5 * eta + (5 if args["sesso"] == "M" else -161)
            return _json({"ok": True, "basale_kcal": round(basale), "fabbisogno_kcal": round(basale * fattore)})
        if args.get("calcolo") == "massimale":
            carico, rip = numero("carico_kg", 0.5, 1000), int(numero("ripetizioni", 1, 12))
            # Epley e Brzycki divergono con le ripetizioni: si dà la media.
            massimale = carico if rip == 1 else (carico * (1 + rip / 30) + carico * 36 / (37 - rip)) / 2
            quote_pct = {f"{p}%": round(massimale * p / 100, 1) for p in (60, 70, 75, 80, 85, 90)}
            return _json({"ok": True, "massimale_kg": round(massimale, 1), "percentuali_kg": quote_pct})
        raise ValueError("calcolo: fabbisogno o massimale")
    except Exception as e:  # noqa: BLE001
        return _errore(e)


def approvazione(tool_name: str = "", args: dict | None = None, **_) -> dict | None:
    """Ogni modifica passa da te: Hermes la blocca se neghi o non rispondi."""
    if tool_name != "wellness_modifica":
        return None
    args = args or {}
    dati = _json(args.get("dati") or {})
    if len(dati) > 1500:
        dati = f"{dati[:1500]}… (tagliato, {len(dati)} caratteri in tutto)"
    ident = f" su {args['id']}" if args.get("id") else ""
    return {
        "action": "approve",
        "message": f"{args.get('riepilogo') or 'senza riepilogo'}\n\n{args.get('azione')}{ident}: {dati}",
        # Una chiave nuova ogni volta: "sempre" non vale per la modifica dopo.
        "rule_key": f"wellness:{uuid.uuid4().hex}",
    }


def register(ctx) -> None:
    def visibile() -> bool:
        return bool(_token())

    ctx.register_tool(
        name="wellness_leggi", toolset="wellness", schema=LEGGI, handler=leggi, check_fn=visibile, emoji="📊")
    ctx.register_tool(
        name="wellness_modifica", toolset="wellness", schema=MODIFICA, handler=modifica, check_fn=visibile, emoji="🥗")
    ctx.register_tool(name="wellness_calcola", toolset="wellness", schema=CALCOLA, handler=calcola, emoji="🧮")
    ctx.register_hook("pre_tool_call", approvazione)
