# Revisione dell'architettura: ron1n-dojo

_10 novembre 2026 · skill `improve-codebase-architecture` · ambito: hot spot recenti (`scripts/dojo.sh`, `docs/specs/rooms.md`, `scripts/install.sh`, `rooms/lab/*`, profile `config.yaml`)_

Non esistono `GLOSSARY.md` né `docs/adr/`. Il linguaggio di dominio viene da `docs/architecture.md` e dalle spec (ROOM-, FLOW-, MODELS-, TRACKER-).

**Vocabolario.** _modulo_ (module) · _interfaccia_ (interface) · _implementazione_ · _profondità_ (deep/shallow) · _seam_ · _adapter_ · _leverage_ · _locality_.

## L'attrito in una riga

Per capire un solo agente (per esempio **builder**) servono 7-9 file. Eccoli:

- `profiles/builder/config.yaml`
- `SOUL.md`
- il prefisso `BUILDER_` in `dojo.env.example`
- `dojo.sh`: `tutti`, `chiavi_agente`, `env_profile` e la lista Jira alla riga 316
- `install.sh`: `config()`
- `review_dispatch` in `default/config.yaml`
- `image.yml`: la lista hardcoded
- la tabella toolset/token in `architecture.md` e ROOM-003

## Riepilogo

| #   | Candidato                                                  | Forza                         | Dipendenze          |
| --- | ---------------------------------------------------------- | ----------------------------- | ------------------- |
| 1   | Profile: base condivisa + delta, composti dal seed         | **Strong**                    | in-process          |
| 2   | Registro degli agenti: una sola fonte                      | **Strong**                    | in-process          |
| 3   | Proiezione di `dojo.env` separata dall'adapter Docker      | **Strong**                    | ports & adapters    |
| 4   | validate.sh che verifica davvero ROOM-003                  | Worth exploring               | in-process          |
| 5   | Patch `stable_birth` e import interni di Hermes nei plugin | Worth exploring / Speculative | ports & adapters    |
| 6   | Checkout, immagine e compose disallineati                  | Worth exploring               | local-substitutable |

---

## 1. Profile: base condivisa + delta, composti dal seed — **Strong**

**Dipendenze:** in-process (funzione pura su dict YAML).

**File**

- `rooms/lab/profiles/{strategist 78, builder 75, designer 75, reviewer 76, concierge 54, default 46}/config.yaml`
- `rooms/lab/seed/dojo-seed` (93): `unisci()`, `semina()`, `CHIAVI_TENUTE`

**Prima → Dopo**

```mermaid
flowchart LR
  subgraph Prima
    S[strategist.yaml] --- B[builder.yaml] --- D[designer.yaml] --- R[reviewer.yaml]
    X["blocchi copiati ×4-6:<br/>model, terminal, mcp atlassian,<br/>approvals.deny, plugins.entries"]
  end
  subgraph Dopo
    BASE[_base.yaml] --> C["componi(base, delta, tenute)"]
    DS[delta per agente:<br/>toolset, plugin extra] --> C
    C --> CFG[config del profile]
  end
```

**Problema.** I quattro profile di lavoro differiscono solo per:

- `platform_toolsets`: `code_execution` per il builder, `vision` per il designer;
- un plugin in più per lo strategist (`dojo-spec-only`).

Il resto è copiato. Gli invarianti di ROOM-003 sono tenuti in piedi solo dal copia-incolla:

- `approvals.deny` deve essere in ogni profile;
- `cli` e `api_server` devono avere gli stessi toolset.

**Bug latente (verificato).** In `dojo-seed:28` la tupla `CHIAVI_TENUTE` include l'intera chiave `providers`. Al re-seed vince il `providers` del profile vecchio. Quindi una modifica dell'immagine a `providers.*.stale_timeout_seconds` non raggiunge mai i profile già seminati. Lo stesso succede con `command_allowlist`.

**Soluzione.** Il seed diventa un modulo deep con un'interfaccia sola, `componi()`:

- compone `_base.yaml` con il delta dell'agente;
- espande una sola lista `toolsets` su `cli` e su `api_server`;
- fa un merge fine delle chiavi tenute: tiene la scelta dell'utente e riapplica i default dell'immagine.

**Benefici**

- Locality: gli invarianti di sicurezza sono scritti una volta.
- Leverage: un'interfaccia, sei profile.
- Test unitari su `componi()` senza container. Oggi la verifica avviene solo nello smoke di `image.yml`.

---

## 2. Registro degli agenti — **Strong**

**Dipendenze:** in-process.

**File**

- `scripts/dojo.sh` (345):
  - `tutti` (38-48)
  - `chiavi_agente` (123-126, fa sed su `dojo.env.example`)
  - `status` (riga 316, con la lista `strategist designer builder reviewer`)
- `scripts/install.sh` (195): `config()` (125-139)
- `dojo.env.example`
- `.github/workflows/image.yml` (59, 68-87)
- `default/config.yaml`: `review_dispatch`

**Prima → Dopo**

```mermaid
flowchart LR
  subgraph Prima
    E[dojo.env.example<br/>prefissi] -.-> DS[dojo.sh]
    E -.-> IN[install.sh]
    L1[lista hardcoded riga 316] -.-> DS
    L2[lista hardcoded] -.-> CI[image.yml]
    T[tabella in architecture.md] -.-> U((umano))
  end
  subgraph Dopo
    M["agents.yaml<br/>nome · credenziali · acceso di default"] --> DS2[dojo.sh]
    M --> IN2[install.sh]
    M --> CI2[image.yml]
    M --> SEED[seed]
  end
```

**Problema.** Il fatto che un agente abbia bisogno del token GitHub e di quello Jira è scritto in quattro forme diverse:

- un prefisso;
- una lista bash;
- un toolset;
- una tabella nei documenti.

La riga 316 è vera solo perché oggi il concierge non usa Atlassian.

Il reviewer si riaccende in due posti:

- `DOJO_AGENTS`;
- `review_dispatch` in `default/config.yaml`.

Deletion test su `chiavi_agente`: se lo togli, la stessa conoscenza ricompare in `install.sh`. È shallow.

**Soluzione.** Un manifest per room, oppure regole derivate dal config composto: `terminal` implica `GH_TOKEN`, `mcp-atlassian` implica `JIRA_API_TOKEN`. Tutti i consumatori leggono quello.

**Benefici**

- Locality: un agente nuovo si aggiunge in un posto solo.
- La riga 316 smette di mentire per caso.
- `validate.sh` può verificare la coerenza del manifest.

---

## 3. Proiezione di `dojo.env` separata dall'adapter Docker — **Strong**

**Dipendenze:** ports & adapters. Docker è l'adapter di produzione, una cartella temporanea quello di test.

**File**

- `scripts/dojo.sh`:
  - `env_profile` (131-151) e `di_dojo` (119): logica pura;
  - `push_env` (155-172), `wait_seed` (177-191) e `egress_jira` (198-208): adapter.
- `scripts/install.sh`:
  - `chatgpt()` (160-161), che ricostruisce a mano `docker compose` con `rooms/lab` fisso;
  - `restore_config` (106);
  - la porta 8787 alla riga 192.

**Prima → Dopo**

```mermaid
sequenceDiagram
  participant D as dojo.sh (prima)
  participant C as container
  D->>D: env_profile + sed su webui.env
  D->>C: compose cp / exec
  Note over D,C: regola ROOM-004 testabile solo con Docker acceso
```

```mermaid
flowchart LR
  R["render(cfg, agenti, accesi)<br/>→ {profile: env}"] --> P{port}
  P --> A1[adapter Docker]
  P --> A2[adapter dir temporanea]
  classDef deep fill:#0f172a,color:#f8fafc;
  class R deep
```

**Problema.** La regola più delicata, ROOM-004, si verifica solo con Docker acceso. La regola dice:

- un agente spento non ha token;
- nessun agente vede le chiavi di un altro.

Due fragilità in più:

- `env_profile` itera su un array associativo, quindi in ordine non deterministico;
- filtra per prefisso: una chiave comune che inizia con il nome di un agente verrebbe trattata come chiave di quell'agente.

Inoltre `install.sh` duplica il concetto di "comando compose della room" e ignora `DOJO_ROOM`.

**Soluzione**

- Un modulo puro di proiezione con l'interfaccia `render`.
- Un solo adapter "runtime della room", esposto per esempio come `dojo.sh exec` / `dojo.sh chatgpt` e usato anche da `install.sh`.

**Benefici**

- Test tabellari su ROOM-004 in CI, senza demone Docker.
- `install.sh` smette di conoscere la room `lab`.

---

## 4. validate.sh che verifica davvero ROOM-003 — Worth exploring

**Dipendenze:** in-process.

**File**

- `scripts/validate.sh` (93), che contiene un parser YAML artigianale alle righe 37-77
- `rooms/lab/Dockerfile` (105-108, ripete il controllo di esistenza)

**Prima → Dopo**

| Prima: cosa controlla              | Dopo: invarianti con ID di spec                        |
| ---------------------------------- | ------------------------------------------------------ |
| `compose config`                   | ROOM-003 `approvals.deny` completo dove c'è `terminal` |
| `config.yaml` e `SOUL.md` esistono | ROOM-003 `cli == api_server`                           |
| grep `^  telegram:`                | `cron_mode` e `unattended_mode: deny`, niente `acp`    |
| `projects/*.yaml` (parser a mano)  | i plugin abilitati esistono in `plugins/`              |
| frontmatter delle skill            | coerenza con il manifest agenti (#2)                   |

**Problema.** Il validatore è shallow rispetto alle spec che dovrebbe proteggere. I test reali stanno solo nello smoke di `image.yml` e in `tests/plugins.py` (47 righe).

**Soluzione.** Un validatore Python con una funzione per invariante e l'ID di spec nel messaggio. Valida il config _composto_ (#1).

**Benefici**

- Ogni requisito diventa un'asserzione.
- Il Dockerfile perde il controllo duplicato.

---

## 5. Patch `stable_birth` e import interni di Hermes nei plugin — Worth exploring (patch) / Speculative (plugin)

**Dipendenze:** ports & adapters, con l'API plugin di Hermes come port.

**File**

- `rooms/lab/patches/stable_birth.py` (102)
- `plugins/dojo-kanban-archive/__init__.py` (80)
- `plugins/dojo-spec-only/__init__.py` (68)

**Patch.** È un monkey-patch testuale su `hermes_cli/process_identity.py`, con un buon fail-fast (`count(OLD) != 1`). Non è un seam:

- presume che il modulo importi già `os`;
- serve solo per WSL2/Docker Desktop, mentre la produzione è il mini PC Linux.

Deletion test: candidata alla rimozione, oppure a diventare uno switch solo-WSL o una correzione upstream.

**Plugin**

- `register_hook` e `register_tool` sono seam veri.
- `kanban-archive` però importa interni privati, tra cui `tools.kanban_tools._check_kanban_orchestrator_mode`, dentro un `try/except ImportError` silenzioso. Se Hermes rinomina la funzione, il tool diventa visibile ai worker, contro quanto dice la docstring. Va reso fail-fast.
- `spec-only` ha `allowed()` e `check()` pure, testabili subito con pytest in locale.

---

## 6. Checkout, immagine e compose disallineati — Worth exploring

**Dipendenze:** local-substitutable (il container di test della CI).

**File**

- `scripts/dojo.sh`:
  - `tutti` e `wait_seed` leggono `profiles/` dal **checkout**;
  - `status` (325) ha una lista di servizi fissa.
- `rooms/lab/compose.yaml` (178): `DOJO_TAG:-main`, Watchtower.
- `rooms/lab/Dockerfile` (110): i path `/opt/dojo/*`, ripetuti anche in compose e nei config.

**Problema.** L'immagine segue `main` tramite Watchtower, mentre il checkout può essere più vecchio o più nuovo. Ne seguono due guasti:

- un profile presente solo nel checkout fa fallire `wait_seed` dopo 2 minuti;
- un profile presente solo nell'immagine non riceve mai il suo `.env`.

**Soluzione.** L'immagine espone il proprio registro (`/opt/dojo/agents.yaml`, vedi #2) e `dojo.sh` lo legge dal container.

**Benefici**

- Locality: la verità sta nell'immagine.
- Lo smoke della CI verifica l'accordo tra `dojo.sh` e l'immagine.

---

## Termini di dominio da mettere in un GLOSSARY.md

- **Già usati:** profile, seed, room, agente acceso/spento, credenziale d'agente, toolset, approvazioni/deny, egress/allowlist, tracker, card/handoff-brief.
- **Senza nome oggi:** _registro degli agenti_ e _proiezione di `dojo.env`_.

## Possibili ADR

- Tenere la patch `stable_birth`.
- Semantica di `CHIAVI_TENUTE`.
- Chiavi di `dojo.env` filtrate per prefisso.

## Raccomandazione principale

**#1 insieme a #2: profile composti più registro degli agenti.**

Insieme eliminano quasi tutta la duplicazione che costringe a leggere 7-9 file per un agente. Correggono anche il bug latente di `CHIAVI_TENUTE`. Inoltre danno a #3 e #4 un'unica fonte su cui lavorare.
