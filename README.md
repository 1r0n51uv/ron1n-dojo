<div align="center">

# ron1n-dojo

**Gli agenti di casa di ron1n: ognuno con un ruolo, i suoi strumenti e permessi stretti.**

[![CI](https://img.shields.io/github/actions/workflow/status/1r0n51uv/ron1n-dojo/ci.yml?branch=main&label=CI&style=for-the-badge)](https://github.com/1r0n51uv/ron1n-dojo/actions/workflows/ci.yml)
[![immagine Docker](https://img.shields.io/github/actions/workflow/status/1r0n51uv/ron1n-dojo/image.yml?branch=main&label=immagine%20Docker&style=for-the-badge)](https://github.com/1r0n51uv/ron1n-dojo/actions/workflows/image.yml)

[![Ultimo commit](https://img.shields.io/github/last-commit/1r0n51uv/ron1n-dojo?label=ultimo%20commit&style=flat-square)](https://github.com/1r0n51uv/ron1n-dojo/commits/main)
[![Commit al mese](https://img.shields.io/github/commit-activity/m/1r0n51uv/ron1n-dojo?label=commit%20al%20mese&style=flat-square)](https://github.com/1r0n51uv/ron1n-dojo/commits/main)
[![Hermes](https://img.shields.io/badge/Hermes-v0.22.5-FFD700?style=flat-square)](https://github.com/NousResearch/hermes-agent)
[![Modello](https://img.shields.io/badge/Modello-Claude-D97757?style=flat-square&logo=anthropic&logoColor=white)](docs/specs/models.md)
[![Docker](https://img.shields.io/badge/Docker-ghcr.io-2496ED?style=flat-square&logo=docker&logoColor=white)](#installazione)
[![Agenti](https://img.shields.io/badge/Agenti-3-555?style=flat-square)](#-gli-agenti)
[![Lingua](https://img.shields.io/badge/Lingua-italiano-009246?style=flat-square)](#-gli-agenti)

[Agenti](#-gli-agenti) · [Installazione](#installazione) · [Architettura](docs/architecture.md) · [Novità](CHANGELOG.md)

![La WebUI con la scelta dell’agente](docs/screenshots/webui.jpg)

</div>

---

Il dojo fa girare agenti [Hermes](https://github.com/NousResearch/hermes-agent) in Docker sul mini PC di casa. Ci si parla dalla WebUI, da casa o da fuori dietro Cloudflare Access, e lavorano su richiesta o a orario.

## 🥋 Gli agenti

| Agente                     | Cosa fa                                                                                                                                                                  | Strumenti                       |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------- |
| **Concierge** · Nico Robin | La tuttofare: risponde, consiglia, ricorda e indirizza da chi sa fare meglio                                                                                             | domande, liste, memoria         |
| **Chopper**                | Il benessere: legge nutrizione e allenamento da [ron1nOS](https://github.com/1r0n51uv/ron1nOS), fa il punto e cambia la dieta con la tua approvazione. Anche su Telegram | dati di ron1nOS, skill, memoria |
| **Image Chef**             | La foto di ogni ricetta di ron1nOS, generata con Cloudflare Workers AI                                                                                                   | immagini                        |

## 🔒 Come stanno al sicuro

- **Il container è il confine**: niente `docker.sock` e nessuna porta verso internet.
- **Uscita filtrata**: un proxy lascia passare solo i domini dell'[allowlist](rooms/lab/egress/allowlist.conf).
- **Strumenti minimi**: ogni agente ha solo i suoi, e nessuno di quelli di oggi ha una shell o un token GitHub.
- **Approvazioni**: le modifiche alla dieta partono solo dopo il tuo sì.

## Installazione

Sul mini PC, con Docker, un comando:

```sh
curl -fsSL https://raw.githubusercontent.com/1r0n51uv/ron1n-dojo/main/scripts/install.sh | bash
```

Clona il repo in `~/ron1n-dojo` (o `DOJO_DIR`), chiede la cartella di
lavoro e, agente per agente, se accenderlo con il suo token GitHub, e scrive le risposte in `dojo.env`. Poi scarica l'immagine da GHCR, avvia
la room, fa il login all'abbonamento Claude e controlla tutto con
`scripts/dojo.sh status`.

## Configurazione

Tutto sta in un file, `dojo.env` nella radice del repo (permessi 600, non
versionato; ogni valore è spiegato in [`dojo.env.example`](dojo.env.example)):
agenti accesi, cartella di lavoro e token di ogni agente. Dopo una modifica:

```sh
scripts/dojo.sh up       # applica dojo.env e avvia o aggiorna la room
scripts/dojo.sh status   # cosa gira e cosa manca
scripts/dojo.sh down     # spegne, i dati restano
scripts/dojo.sh claude   # login Claude, una volta sola
```

Ogni progetto su cui lavorano gli agenti ha un file in
[`projects/`](projects/README.md) (repo, tracker GitHub o Jira, stati). Con
un progetto Jira, `dojo.env` ha anche `JIRA_URL`, `JIRA_USERNAME` e un token
per agente (commentati in `dojo.env.example`) e `scripts/dojo.sh up` apre
l'egress verso Atlassian.

Per togliere il dojo dal PC, anche le versioni vecchie: `scripts/cleanup.sh`
(chiede prima se fare un backup, poi conferma ogni gruppo; ROOM-014).

Il modello di ogni agente si sceglie da Hermes (WebUI, dashboard o
`hermes model`), non dal file. Si parte da Claude; per usare anche GPT con
l'abbonamento ChatGPT (Plus o Pro) fai il login una volta dalla dashboard:
Keys › **ChatGPT or Codex Subscription**, apri il link nel browser di
Windows, accedi a ChatGPT e inserisci il codice. Il login vale per tutti gli
agenti; poi scegli un modello GPT per l'agente che vuoi dalla WebUI o dalla
dashboard. In alternativa, dal terminale in `rooms/lab`:
`docker compose exec -u hermes hermes hermes auth add openai-codex`.

Gli agenti lavorano in `~/dojo/lab` (la cartella `~/dojo` è `DOJO_ROOMS_DIR` in
`dojo.env`; ogni room ha la sua, con il suo nome), con i
tuoi permessi.
L'immagine si aggiorna da sola con Watchtower di ron1n; config e SOUL nuovi
arrivano con lei, mentre il modello scelto da Hermes resta.

- WebUI: <http://127.0.0.1:8787>, password in `rooms/lab/webui.env`; fuori
  casa `https://dojo.ron1n.space` dietro Cloudflare Access. Scegli l'agente
  dal selettore dei profili.
- Dashboard di Hermes: <http://127.0.0.1:9119>, utente `dojo`, password in
  `rooms/lab/dashboard.env`.

### WebUI e dashboard dal telefono, in rete locale o hotspot (Windows con WSL2)

Solo per le prove su Windows; sul mini PC si usa il Cloudflare Tunnel. La
WebUI ha la sua password e un terminale: aprila solo su una rete tua.

1. In `dojo.env` metti `WEBUI_BIND=0.0.0.0` (e `DASHBOARD_BIND=0.0.0.0` per la
   dashboard) e lancia `scripts/dojo.sh up`.
2. Con Docker Desktop basta il punto 3. Con Docker dentro WSL2 (Windows 11
   22H2 o più recente) metti in `%UserProfile%\.wslconfig`
   `[wsl2]` e `networkingMode=mirrored`, poi `wsl --shutdown` e riapri WSL.
3. In PowerShell come amministratore, una regola per le porte, solo sulle
   reti private (la rete di un hotspot Windows la tratta spesso come
   pubblica: in quel caso mettila privata da Impostazioni › Rete, oppure
   usa `-Profile Private,Public`):

   ```powershell
   New-NetFirewallRule -DisplayName "dojo LAN" -Direction Inbound -Protocol TCP -LocalPort 8787,9119 -Action Allow -Profile Private
   ```

   Con il networking `mirrored` serve anche, una volta:
   `Set-NetFirewallHyperVVMSetting -Name '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -DefaultInboundAction Allow`.

4. Dal telefono: `http://<indirizzo IP del PC>:8787` (WebUI) o `:9119`
   (dashboard). L'IP si legge con `ipconfig` sulla rete a cui il PC è
   collegato, anche quella dell'hotspot del telefono.

Per chiudere: togli `WEBUI_BIND` e rilancia `up`, poi
`Remove-NetFirewallRule -DisplayName "dojo LAN"` (`cleanup.sh` te lo ricorda).

## Struttura

| Cartella                      | Cosa contiene                                                       |
| ----------------------------- | ------------------------------------------------------------------- |
| [`rooms/lab/`](rooms/lab/)    | la room: `concierge`, `image-chef`, `chopper`                       |
| [`flows/`](flows/README.md)   | skill Hermes dei flows, dentro l'immagine                           |
| [`skills/`](skills/README.md) | skill Hermes di supporto (`wellness`, `grilling`, `handoff-brief`…) |
| [`scripts/`](scripts/)        | `install.sh`, `dojo.sh` (up, down, status, claude), checks          |

## Sviluppo

`npm run check` prima di consegnare: Prettier, markdownlint, shellcheck e
validazione delle rooms. La CI fa lo stesso più actionlint, e costruisce e
prova l'immagine della lab.

## 📚 Documenti

| Documento                                             | Cosa contiene                                              |
| ----------------------------------------------------- | ---------------------------------------------------------- |
| [Architettura](docs/architecture.md)                  | Com'è fatto il dojo e perché                               |
| [Specifiche](docs/specs/README.md)                    | Stanze, flussi, modelli e tracker, requisito per requisito |
| [Flussi](flows/README.md) e [skill](skills/README.md) | Le procedure degli agenti                                  |
| [Novità](CHANGELOG.md)                                | Cosa è cambiato, giorno per giorno                         |

## 🙌 Crediti

Il dojo si basa su [Hermes Agent](https://github.com/NousResearch/hermes-agent) di Nous Research e su hermes-webui. I nomi degli agenti sono un omaggio a One Piece di Eiichirō Oda. Il progetto non è affiliato a nessuno di loro.
