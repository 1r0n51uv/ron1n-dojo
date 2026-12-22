"""Prova dei plugin della lab dentro l'immagine (CI, .github/workflows/image.yml).

Si lancia con il Python di Hermes nel container di prova, mai sul mini PC.

- ``spec-only`` (HERMES_HOME del profile strategist): i tool di file
  rifiutano il codice e lasciano passare le specifiche (FLOW-006).
- ``kanban-archive`` (HERMES_HOME del profile concierge): ``kanban_archive``
  è registrato, archivia una card e con ``delete`` la cancella (FLOW-012).
- ``cloudflare`` (HERMES_HOME del profile image-chef): il backend delle foto è
  quello scelto e salva l'immagine; l'API è finta, niente rete (ROOM-016).
- ``wellness`` (HERMES_HOME del profile chopper): letture nei soli percorsi
  ammessi, modifiche ferme senza la tua approvazione (ROOM-018).
"""

import sys

from hermes_cli import plugins


def spec_only() -> None:
    plugins.discover_plugins()
    block = plugins.get_pre_tool_call_block_message
    assert block("write_file", {"path": "src/app.py", "content": ""}), "codice non rifiutato"
    assert block("patch", {"mode": "patch", "patch": "*** Begin Patch\n*** Add File: skills/x/SKILL.md\n*** End Patch"})
    assert block("write_file", {"path": "docs/specs/app.md", "content": ""}) is None, "specifica rifiutata"
    assert block("patch", {"path": "CHANGELOG.md", "old_string": "a", "new_string": "b"}) is None
    print("ok   dojo-spec-only: lo strategist scrive solo specifiche")


def kanban_archive() -> None:
    import json

    from hermes_cli import kanban_db as kb
    from hermes_cli import kanban_db_connect as kbc
    from tools.registry import registry

    plugins.discover_plugins()
    entry = registry.get_entry("kanban_archive")
    assert entry is not None and entry.toolset == "kanban", "kanban_archive non registrato"
    with kbc.connect_closing() as conn:
        a = kb.create_task(conn, title="#3 prova archivio", assignee="builder", created_by="concierge")
        b = kb.create_task(conn, title="#4 prova cancella", assignee="builder", created_by="concierge")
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


{"spec-only": spec_only, "kanban-archive": kanban_archive, "cloudflare": cloudflare, "wellness": wellness}[sys.argv[1]]()
