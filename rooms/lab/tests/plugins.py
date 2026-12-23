"""Prova dei plugin della lab dentro l'immagine (CI, .github/workflows/image.yml).

Si lancia con il Python di Hermes nel container di prova, mai sul mini PC.

- ``kanban-archive`` (HERMES_HOME del default): ``kanban_archive``
  è registrato, archivia una card e con ``delete`` la cancella (FLOW-012).
- ``cloudflare`` (HERMES_HOME del profile image-chef): il backend delle foto è
  quello scelto e salva l'immagine; l'API è finta, niente rete (ROOM-016).
- ``wellness`` (HERMES_HOME del profile chopper): letture nei soli percorsi
  ammessi, modifiche ferme senza la tua approvazione (ROOM-018).
- ``immagini`` (stesso HERMES_HOME): i grafici e le foto escono come file che
  Hermes accetta di mandare in chat; niente indirizzi estranei (ROOM-018).
"""

import sys

from hermes_cli import plugins


def kanban_archive() -> None:
    import json

    from hermes_cli import kanban_db as kb
    from hermes_cli import kanban_db_connect as kbc
    from tools.registry import registry

    plugins.discover_plugins()
    entry = registry.get_entry("kanban_archive")
    assert entry is not None and entry.toolset == "kanban", "kanban_archive non registrato"
    with kbc.connect_closing() as conn:
        a = kb.create_task(conn, title="#3 prova archivio", assignee="concierge", created_by="concierge")
        b = kb.create_task(conn, title="#4 prova cancella", assignee="concierge", created_by="concierge")
    assert json.loads(entry.handler({"task_id": a}))["status"] == "archived"
    assert json.loads(entry.handler({"task_id": b, "delete": True}))["status"] == "deleted"
    with kbc.connect_closing() as conn:
        assert kb.get_task(conn, a).status == "archived", "card non archiviata"
        assert kb.get_task(conn, b) is None, "card non cancellata"
    print("ok   dojo-kanban-archive: archivia e cancella le card")


def cloudflare() -> None:
    import base64
    import os
    from pathlib import Path
    from unittest import mock

    import requests
    from agent.image_gen_registry import get_active_provider

    os.environ["CLOUDFLARE_ACCOUNT_ID"] = "a" * 32
    os.environ["CLOUDFLARE_API_TOKEN"] = "finto"
    plugins.discover_plugins()
    p = get_active_provider()
    assert p is not None and p.name == "dojo-cloudflare", f"backend attivo: {p and p.name}"

    def risposta(stato: int, corpo: dict) -> mock.Mock:
        return mock.Mock(status_code=stato, json=lambda: corpo)

    jpg = b"\xff\xd8\xff\xe0prova"
    ok = risposta(200, {"result": {"image": base64.b64encode(jpg).decode()}, "success": True})
    with mock.patch.object(requests, "post", return_value=ok) as post:
        r = p.generate("a plate of pasta", "landscape")
    assert r["success"], r
    foto = Path(r["image"])
    assert foto.suffix == ".jpg" and foto.read_bytes() == jpg and "cache/generated/images" in r["image"], r
    foto.unlink()
    campi = post.call_args.kwargs["files"]
    assert (campi["width"][1], campi["height"][1]) == ("1024", "768"), campi
    finita = risposta(429, {"errors": [{"message": "quota"}]})
    with mock.patch.object(requests, "post", return_value=finita):
        r = p.generate("a plate of pasta")
    assert not r["success"] and "quota gratuita" in r["error"], r
    print("ok   dojo-cloudflare: salva la foto e spiega gli errori")


def wellness() -> None:
    import json
    import os
    from unittest import mock

    import requests
    from tools.registry import registry

    os.environ["RON1NOS_TOKEN"] = "r1n_finto"
    plugins.discover_plugins()
    tool = {n: registry.get_entry(f"wellness_{n}") for n in ("leggi", "modifica", "calcola")}
    assert all(e is not None and e.toolset == "wellness" for e in tool.values()), "tool non registrati"
    risposta = mock.Mock(status_code=200, json=lambda: {"recipes": [{"id": "x", "name": "Pasta", "steps": ["a"]}]})
    with mock.patch.object(requests.Session, "request", return_value=risposta) as chiamata:
        def usa(nome: str, args: dict) -> dict:
            return json.loads(tool[nome].handler(args))

        ricette = usa("leggi", {"risorsa": "ricette"})
        assert ricette["dati"]["recipes"][0]["name"] == "Pasta" and "steps" not in ricette["dati"]["recipes"][0]
        assert usa("leggi", {"risorsa": "allenamento_esercizio", "nome": "../../documents"})["ok"]
        assert chiamata.call_args.args[1].endswith("/workout/exercises/..%2F..%2Fdocuments"), chiamata.call_args
        prima = chiamata.call_count
        for args in ({"risorsa": "documenti"}, {"risorsa": "ricetta", "id": "../x"},
                     {"risorsa": "allenamento_esercizio", "nome": ".."}, {"risorsa": "giorno", "parametri": {"x": "1"}}):
            assert not usa("leggi", args)["ok"], args
        assert not usa("modifica", {"azione": "elimina_ricetta", "riepilogo": "x"})["ok"]
        assert chiamata.call_count == prima, "una richiesta non ammessa è partita"
    modulo = sys.modules[tool["modifica"].handler.__module__]
    assert all(m == "GET" or not p.startswith("/workout") for m, p in modulo.MODIFICHE.values())
    # Senza nessuno che risponda la modifica è bloccata; la lettura passa.
    args = {"azione": "aggiungi_acqua", "dati": {"date": "2026-12-22", "ml": 250}, "riepilogo": "250 ml"}
    blocco = plugins.resolve_pre_tool_block("wellness_modifica", args)
    assert blocco and "BLOCKED" in blocco, blocco
    assert plugins.resolve_pre_tool_block("wellness_leggi", {"risorsa": "giorno"}) is None
    chiavi = {modulo.approvazione("wellness_modifica", args)["rule_key"] for _ in range(2)}
    assert len(chiavi) == 2, "l'approvazione varrebbe anche per la modifica dopo"
    kcal = json.loads(tool["calcola"].handler(
        {"calcolo": "fabbisogno", "peso_kg": 80, "altezza_cm": 180, "eta": 30, "sesso": "M", "attivita": 3}))
    assert kcal["basale_kcal"] == 1780 and kcal["fabbisogno_kcal"] == 2759, kcal
    print("ok   dojo-wellness: legge il permesso, modifica solo con approvazione")


def immagini() -> None:
    import io
    import json
    import os
    from datetime import date, timedelta
    from pathlib import Path
    from unittest import mock

    import requests
    from gateway.platforms.base import BasePlatformAdapter, validate_media_delivery_path
    from PIL import Image
    from tools.registry import registry

    os.environ["RON1NOS_TOKEN"] = "r1n_finto"
    plugins.discover_plugins()
    tool = {n: registry.get_entry(f"wellness_{n}") for n in ("grafico", "foto")}
    assert all(e is not None and e.toolset == "wellness" for e in tool.values()), "tool non registrati"
    giorni = [date(2026, 12, 22) - timedelta(days=29 - i) for i in range(30)]
    report = {
        "days": 30, "averageKcal": 2100,
        "series": [{"date": str(d), "kcal": 1900 + i * 15, "logged": i % 4 != 0, "goalKcal": 2200 if i > 5 else None}
                   for i, d in enumerate(giorni)],
        "macros": {"protein": 140.4, "carbs": 230, "fat": 65}, "goal": {"protein": 160, "carbs": 220, "fat": 70},
        "weight": {"points": [{"date": str(d), "kg": 80 - i / 10} for i, d in enumerate(giorni[::5])]},
    }
    es = {"name": "Panca piana " * 12, "timed": False, "range": "6m",
          "points": [{"day": str(d), "best1RMKg": 90 + i} for i, d in enumerate(giorni[::3])]}
    settimana = {"groups": [{"group": "petto", "sets": 12}, {"group": None, "sets": 3}]}
    gruppi = {"groups": ["petto", None], "weeks": [settimana] * 5}
    jpg = b"\xff\xd8\xffprova"

    def usa(nome: str, args: dict, corpo: dict, url_foto: list | None = None) -> dict:
        r = mock.Mock(status_code=200, json=lambda: corpo)
        f = mock.MagicMock(status_code=200)
        f.__enter__.return_value = f
        f.iter_content.return_value = [jpg]
        with mock.patch.object(requests.Session, "request", return_value=r), \
                mock.patch.object(requests.Session, "get", return_value=f) as get:
            esito = json.loads(tool[nome].handler(args))
        if url_foto is not None:
            url_foto += [(c.args[0], c.kwargs["headers"]) for c in get.call_args_list]
        return esito

    def file(esito: dict) -> bytes:
        assert esito["ok"], esito
        media, testo = BasePlatformAdapter.extract_media(f"Ecco.\n{esito['allega']}\nBene.")
        assert len(media) == 1 and "MEDIA" not in testo, (media, testo)
        assert validate_media_delivery_path(media[0][0]), f"Hermes non lo manderebbe: {media}"
        p = Path(media[0][0])
        dati = p.read_bytes()
        p.unlink()
        return dati

    for args, corpo in (({"tipo": "peso"}, report), ({"tipo": "calorie"}, report), ({"tipo": "macro"}, report),
                        ({"tipo": "esercizio", "nome": "Panca"}, es), ({"tipo": "gruppi_muscolari"}, gruppi)):
        img = Image.open(io.BytesIO(file(usa("grafico", args, corpo))))
        assert img.format == "PNG" and img.size == (1200, 800), args
    vuoto = {**report, "weight": {"points": []}}
    assert not usa("grafico", {"tipo": "peso"}, vuoto)["ok"], "un grafico senza dati"

    ident = "0" * 8 + "-0000-0000-0000-" + "0" * 12
    for args, corpo, atteso in (
        ({"tipo": "ricetta", "id": ident}, {"imageUrl": f"/api/v1/nutrition/recipes/{ident}/photo?v=1"}, True),
        ({"tipo": "ricetta", "id": ident}, {"imageUrl": "https://images.yazio-cdn.com/process/x"}, False),
        ({"tipo": "esercizio", "nome": "Panca"},
         {"image": {"url": "/api/v1/workout/catalog/images/Bench_Press/0.jpg"}}, True)):
        viste: list = []
        assert file(usa("foto", args, corpo, viste)) == jpg
        assert len(viste) == 1 and bool(viste[0][1]) == atteso, f"token al posto sbagliato: {viste}"
    for brutta in ("https://example.com/a.jpg", "/api/v1/nutrition/../documents/1", "https://images.yazio-cdn.com.x.it/a"):
        viste = []
        assert not usa("foto", {"tipo": "ricetta", "id": ident}, {"imageUrl": brutta}, viste)["ok"] and not viste, brutta
    print("ok   dojo-wellness: grafici e foto arrivano in chat")


{"kanban-archive": kanban_archive, "cloudflare": cloudflare, "wellness": wellness, "immagini": immagini}[sys.argv[1]]()
