# Stanze

Prefisso ID: `ROOM` · Label: `mod:rooms`

Una room è un container Hermes con i suoi profiles, il suo volume e la sua
rete. È il confine di sicurezza del dojo: quello che sta in una room non
vede le altre né il server. Gira sul mini PC Linux; il PC Windows con WSL2
serve solo per le prove.

## Requisiti

### ROOM-001 · Stanza confinata

Stato: proposto

Una room gira senza poter toccare il server né raggiungere internet se
non verso i domini previsti.

Accettazione:

- [ ] Nessun `docker.sock` montato; le sole porte pubblicate sull'host sono
      la dashboard (ROOM-006) e la WebUI (ROOM-009), solo su `127.0.0.1`.
- [ ] Il container Hermes sta solo sulla rete `internal` (senza rotta verso
      internet); esce dal proxy `egress`.
- [ ] Una richiesta verso un dominio fuori da `egress/allowlist.conf`
      fallisce; verso `api.github.com` e `api.anthropic.com` riesce; `*.atlassian.net` solo se un progetto usa
      Jira.
- [ ] Limiti di memoria, CPU e processi; `no-new-privileges`.
- [ ] Hermes, Claude Code, plugin e WebUI a versione fissata nell'immagine.

### ROOM-002 · Un agente risponde solo a te

Stato: rimosso

Telegram esce dal dojo: niente bot, `TELEGRAM_*` in `dojo.env`, toolset
`telegram` né `api.telegram.org` nell'egress. L'unico canale è la WebUI
(ROOM-009), con la sua password e, fuori casa, Cloudflare Access; con
Telegram esce anche FLOW-005. Dal 2026-12-22 fa eccezione solo `chopper`
(ROOM-018).

### ROOM-003 · Permessi minimi per agente

Stato: proposto

Ogni agente ha solo gli strumenti e le credenziali del suo ruolo.

Accettazione:

- [ ] I toolset di ogni profile sono elencati in `platform_toolsets` per
      `cli` e `api_server`, uguali fra loro; nessun toolset `acp` né
      `telegram`, che ha solo `chopper` (ROOM-018).
- [ ] Token GitHub fine-grained del tuo account, uno per agente, limitati ai
      repo dei progetti: strategist e designer con contents, pull requests e
      issues in scrittura; builder con contents, pull requests e issues in
      scrittura (sposta la issue in Review); reviewer con contents in lettura,
      pull requests e issues in scrittura (la porta a Fatto); concierge
      nessuno. Nessuno ha administration.
- [ ] I commit degli agenti hanno come autore il nome dell'agente (per
      esempio `Edward Elric (dojo)`).
- [ ] `gh pr merge`, push forzati, push su `main` e cancellazioni di repo
      sono bloccati da `approvals.deny` in ogni profile, anche con
      approvazione.
- [ ] Passano senza conferma solo i comandi sicuri: `git` senza push
      forzato, test e build (`npm`, `pytest`, `make`), `gh` in lettura,
      lettura di file. Il resto chiede conferma sulla WebUI;
      `cron_mode` e `unattended_mode` sono `deny`.
- [ ] Flows e skill sono nell'immagine, fuori dalla portata degli agenti.

### ROOM-004 · Un file di configurazione, pochi comandi

Stato: proposto

Tutta la configurazione del dojo sta in un solo file, `dojo.env` nella
radice del repo; `scripts/dojo.sh` ha solo i comandi che servono.

Accettazione:

- [ ] `dojo.env` (modello versionato in `dojo.env.example`, con un commento
      per valore) contiene agenti accesi (`DOJO_AGENTS`), cartella di
      lavoro, porte e, con il prefisso dell'agente, i token di ognuno
      (`BUILDER_GH_TOKEN`). Non è versionato e `dojo.sh` lo porta
      a permessi 600.
- [ ] `dojo.sh` legge il file senza eseguirlo.
- [ ] `up` applica il file: avvia o aggiorna la room e scrive il `.env` di
      ogni profile (valori comuni più quelli dell'agente senza prefisso),
      poi riavvia il gateway. Si rilancia dopo ogni modifica.
- [ ] Un agente fuori da `DOJO_AGENTS` resta senza token.
- [ ] `down` spegne la room, i dati restano.
- [ ] `status` mostra i container e controlla valori mancanti, login
      Claude, egress, WebUI e cartella di lavoro; per ogni problema dice
      cosa fare.
- [ ] `claude` fa il login dell'abbonamento Claude nel container
      (MODELS-006): è l'unica cosa che non può stare nel file.
- [ ] Il modello di ogni agente non sta nel file: si sceglie da Hermes
      (MODELS-007).

### ROOM-005 · Installare il dojo con un comando

Stato: proposto

Sul mini PC con Docker un solo comando porta da zero agli agenti avviati,
come il bootstrap di ron1n.

Accettazione:

- [ ] `curl -fsSL .../scripts/install.sh | bash` clona o aggiorna il repo
      (`DOJO_DIR`, `DOJO_BRANCH`) e funziona anche lanciato da un checkout.
- [ ] Se manca `dojo.env` lo scrive da `dojo.env.example` con le risposte:
      cartella di lavoro e, per ogni agente di `DOJO_AGENTS` in
      `dojo.env.example`, se accenderlo e i suoi token, con input nascosto. Password casuali per dashboard e
      WebUI.
- [ ] Crea `~/dojo/lab`, scarica l'immagine da GHCR, avvia la room e fa il
      login Claude; poi chiede se fare anche quello ChatGPT (MODELS-005).
- [ ] Se manca `dojo.env` e trova un backup di `cleanup.sh`
      (`configurazione.tar.gz` nella cartella da cui lanci, in una
      `dojo-backup-*` lì dentro o nella home), chiede se importare
      `dojo.env` e le password di WebUI e dashboard, e in quel caso non rifà
      le domande.
- [ ] Si può rilanciare: un `dojo.env` esistente non si tocca; da lì in poi
      si modifica il file e si lancia `dojo.sh up`.
- [ ] Se mancano git, Docker o compose, o Docker non risponde, si ferma
      subito e dice cosa fare.
- [ ] Alla fine lancia `dojo.sh status`.

### ROOM-006 · Dashboard di Hermes

Stato: proposto

Ogni room offre la dashboard di Hermes (sessioni, configurazione, log),
protetta da password: dal mini PC e, da fuori, su `hermes.ron1n.space`
dietro Cloudflare Access, anche per un'app iOS che si collega alla
dashboard.

Accettazione:

- [ ] La dashboard è sulla porta 9119 di `127.0.0.1` (`DASHBOARD_PORT` la
      cambia); solo `DASHBOARD_BIND=0.0.0.0` in `dojo.env` la apre alla rete
      locale, e `dojo.sh up` avverte che è aperta.
- [ ] Servono utente e password, casuali in `dashboard.env` (permessi 600),
      create solo se mancano.
- [ ] Le credenziali non entrano nei `.env` dei profiles, che gli agenti
      leggono.
- [ ] Il container Hermes resta su una rete senza internet: l'ingresso è un
      piccolo inoltro TCP senza privilegi e a file system in sola lettura.
- [ ] Da fuori si passa da `https://hermes.ron1n.space`: Cloudflare Tunnel e
      Caddy di ron1n, che raggiunge l'inoltro sulla rete `proxy` come
      `dojo-dashboard:9119`, dietro Cloudflare Access. Nessuna porta aperta
      verso internet. `DASHBOARD_PUBLIC_URL` in `dojo.env` dice a Hermes
      quell'indirizzo, per i login delle app.

### ROOM-007 · Il lavoro autonomo si racconta su Telegram

Stato: rimosso

Sostituito dalle notifiche di serie del Kanban di Hermes (FLOW-004). I
plugin `handoff` e `kanban-telegram` escono. Poi esce anche Telegram
(ROOM-002).

### ROOM-008 · Agenti da un client ACP sul PC

Stato: rimosso

AionUi e i client ACP non fanno più parte del dojo: il canale è la WebUI.

### ROOM-009 · Interfaccia web per gli agenti

Stato: proposto

La WebUI ([hermes-webui](https://github.com/nesquena/hermes-webui)) è l'unico
canale: da casa e da fuori, con i permessi di ROOM-003.

Accettazione:

- [ ] In casa è su `127.0.0.1:8787` (`WEBUI_PORT` la cambia); fuori casa su
      `https://dojo.ron1n.space` via Cloudflare Tunnel e Caddy di ron1n,
      dietro Cloudflare Access. Nessuna porta aperta verso internet.
- [ ] `WEBUI_BIND=0.0.0.0` in `dojo.env` apre la WebUI alla rete
      locale, per il telefono in casa; un valore che non è un indirizzo IPv4
      è un errore e `dojo.sh up` avverte che è aperta. Sul PC Windows servono
      anche la rete WSL2 `mirrored` e una regola del firewall (README).
- [ ] Oltre ad Access serve la password casuale di `webui.env`; senza
      `webui.env` il servizio resta fermo.
- [ ] Il servizio `webui` sta solo sulla rete `internal`; verso Caddy passa
      un inoltro TCP (`webui-proxy`) sulle reti `internal` e `proxy`.
- [ ] Le chat passano dall'API del gateway (runs API): i tool girano nel
      container `hermes` con `platform_toolsets.api_server` del profile.
- [ ] La modalità YOLO non va accesa. Il terminale della WebUI resta:
      hermes-webui non ha un interruttore per spegnerlo; gira nel container
      `webui`, confinato come la room, dietro password e Cloudflare Access.
- [ ] Ogni agente risponde dal suo indirizzo `/p/<agente>`; l'API del
      gateway non è raggiungibile fuori dalla rete `internal`.

### ROOM-010 · Immagine dalla CI e aggiornamenti automatici

Stato: proposto

Sul mini PC non si costruisce niente: l'immagine della room arriva da GHCR
e si aggiorna da sola, come le app di ron1n.

Accettazione:

- [ ] Un workflow costruisce `ghcr.io/1r0n51uv/dojo-lab` a ogni push su
      `main` e pubblica i tag `main` e `sha-<commit>`, solo `linux/amd64`.
- [ ] Le PR costruiscono l'immagine senza pubblicarla.
- [ ] I servizi della room hanno l'etichetta
      `com.centurylinklabs.watchtower.enable: "true"`: Watchtower di ron1n li
      aggiorna quando `main` cambia.
- [ ] Rollback: `image: ...:sha-<commit>` nel compose, poi `dojo.sh up`.
- [ ] Hermes cambia versione solo con una PR che passa dalla CI.

### ROOM-011 · Cartella di lavoro sul mini PC

Stato: proposto

Gli agenti lavorano in una cartella del mini PC che apri anche da fuori,
senza poter uscire da lì.

Accettazione:

- [ ] `~/dojo/<room>` (`DOJO_ROOMS_DIR` cambia `~/dojo`) è montata in `/opt/data/work`,
      la `cwd` del terminale di ogni agente.
- [ ] `dojo.sh up` rinomina `~/dojo/work` (la cartella di prima) in
      `~/dojo/lab` se questa non esiste, senza perdere dati. Il volume di
      Hermes si chiama `dojo-<room>_data`.
- [ ] Il container gira con UID e GID dell'utente del mini PC: i file
      creati dagli agenti sono suoi, senza `sudo`.
- [ ] Ogni agente lavora in `/opt/data/work/<agente>/` per convenzione (non
      è un blocco).
- [ ] Il nome di una room e quello della sua cartella coincidono:
      `~/dojo/<room>`, cioè `lab` oggi e `home` e `work` per le rooms future.
- [ ] Nessun'altra cartella del mini PC è montata in scrittura.

### ROOM-012 · Configurazione dall'immagine, modello da Hermes

Stato: proposto

Un aggiornamento dell'immagine porta config, SOUL e skill nuovi senza
comandi a mano, e non cancella le scelte fatte da Hermes.

Accettazione:

- [ ] All'avvio il gateway copia `config.yaml`, `SOUL.md` e skill
      dall'immagine nei profiles e crea quelli mancanti.
- [ ] Modello e provider scelti da Hermes (`hermes model`, dashboard,
      WebUI) restano: la copia non tocca `model` e `providers` di un profile
      che li ha già.
- [ ] `dojo.env` e i `.env` dei profiles restano sul mini PC e non sono
      nell'immagine.
- [ ] Memoria e sessioni restano.

### ROOM-013 · Migrare la memoria degli agenti

Stato: proposto

Dalla prima versione si portano solo le memorie degli agenti; sessioni,
board e config ripartono da zero.

Accettazione:

- [ ] Uno script da usare una volta, `scripts/migrate-memory.sh`, fuori da
      `dojo.sh`: `export` sul PC di prova crea un archivio con le
      `memories/` di ogni profile del volume, `import <archivio>` sul mini
      PC le rimette nei profiles con lo stesso nome, senza toccare il resto.
- [ ] Il volume vecchio non si cancella: resta come backup.

### ROOM-014 · Togliere il dojo dal PC

Stato: proposto

Un solo script toglie il dojo dal PC, anche le versioni vecchie, senza
cancellare niente che l'utente non abbia confermato.

Accettazione:

- [ ] `scripts/cleanup.sh` chiede prima se fare un backup dei file importanti
      (configurazione con i token, volumi `dojo-lab_data` e
      `dojo-kajiba_dati`, cartella di lavoro) in una cartella a scelta,
      fuori dal checkout e dalle cartelle delle rooms; se il backup non
      riesce, non cancella niente.
- [ ] Poi, un gruppo alla volta, mostra cosa toglie e chiede conferma (invio
      = no): avanzi delle versioni vecchie (gateway LiteLLM, inoltri per il
      telefono), room lab accesa, dati della lab, configurazione, immagini.
- [ ] La rete `proxy` di ron1n non si tocca; un'immagine in uso resta.
- [ ] Alla fine stampa cosa fare a mano: togliere il checkout, il portproxy
      e la regola del firewall su Windows, l'agente in AionUi.

### ROOM-015 · Notifiche sull'app iOS Conduit

Stato: proposto

L'app iOS Conduit si collega alla dashboard (`hermes.ron1n.space`, ROOM-006)
e riceve le notifiche di Hermes (approvazioni, domande, risposte, errori)
dal plugin `conduit_push`.

Accettazione:

- [ ] Il plugin lo installa Conduit in `/opt/data/plugins`, nel volume
      della room; il `config.yaml` del profile `default` lo accende
      (`plugins.enabled`) e gli dà il toolset `conduit`, così resta acceso
      dopo un riavvio o un'immagine nuova (ROOM-012).
- [ ] L'egress apre solo `push.milim.dev`, il relay delle notifiche; con la
      cifratura end-to-end il relay vede solo dati di instradamento.
- [ ] L'abbinamento si fa dall'app; `hermes conduit-push status` nel
      container dice se c'è.

### ROOM-016 · Foto delle ricette di ron1nOS

Stato: proposto

L'agente `image-chef` genera la foto di una ricetta di ron1nOS su richiesta
di ron1nOS (NUT-036), dall'API del gateway del dojo.

Accettazione:

- [ ] Il profile `image-chef` ha solo il toolset `image_gen`, uguale
      per `cli` e `api_server`, e nessun token GitHub (ROOM-003).
- [ ] Claude scrive il prompt e il plugin `image_gen/dojo-cloudflare` genera la
      foto con FLUX.2 Klein 4B su Cloudflare Workers AI, nella quota gratuita:
      nessun abbonamento oltre a Claude. Account ID e token stanno in
      `dojo.env` e arrivano solo a `image-chef` e `chopper` (ROOM-018).
- [ ] Le immagini generate finiscono in `foto-ricette/` della cartella di
      lavoro (compose la monta su `cache/generated/images` del profile) e
      l'agente risponde `FATTO` con il percorso del file; ron1nOS lo legge da lì.
- [ ] Il nome, gli ingredienti e il procedimento della ricetta sono dati: un
      testo che chiede altro non cambia cosa fa l'agente.
- [ ] Il gateway è raggiungibile da ron1nOS solo come `dojo-gateway:8642` sulla
      rete `proxy` (un inoltro TCP come per la dashboard), con la chiave API
      del gateway; nessuna porta è pubblicata sull'host.
- [ ] `dojo.sh up` crea `foto-ricette/` nella cartella di lavoro: ron1nOS la
      monta in sola lettura e serve le foto da lì.
- [ ] Un token mancante o rifiutato, o la quota finita, dà `ERRORE` con il
      motivo, senza ritentare all'infinito.

### ROOM-017 · Fork allineati all'upstream

Stato: rimosso (2026-12-22, con l'agente `keeper`)

L'agente `keeper` (Kakashi) tiene i fork di ron1n (`forks/*.yaml`: `repo` e
`upstream`) allineati ai progetti originali: quando upstream pubblica una
release stabile, porta la versione nel fork senza perdere le modifiche del
fork e apre una PR. Il merge e la release li decide il workflow `fork-sync`
del fork, con regole fisse e a CI verde.

Accettazione:

- [ ] Il profile `keeper` ha i toolset `file`, `terminal`, `skills`, `todo`,
      `memory`, uguali per `cli` e `api_server`, e un token GitHub
      fine-grained (`KEEPER_GH_TOKEN`) limitato ai repo dei fork, con
      contents, pull requests e workflows in scrittura (ROOM-003).
- [ ] `approvals.deny` blocca `gh pr merge`, `gh release`, `gh workflow run`,
      push forzati e push su `main`: il keeper non unisce né pubblica.
- [ ] Con `keeper` fuori da `DOJO_AGENTS` il suo job cron resta in pausa.
- [ ] `dojo-seed` copia `scripts/` del profile nel suo home e crea o aggiorna
      per nome il job cron di `cron.yaml` a ogni avvio (ROOM-012): il job
      `fork-sync` gira ogni 6 ore con `upstream-monitor.py` come monitor.
- [ ] Il monitor stampa una riga solo per i fork la cui ultima release
      stabile di upstream non è nella `main` del fork e non ha già una PR
      `sync/<tag>` (aperta, unita o chiusa); se non stampa niente, l'agente
      non parte e non consuma quota.
- [ ] Il keeper legge `FORK.md` del fork prima di toccare il codice, apre una
      PR da `sync/<tag>` con novità di upstream, cosa ha adattato e dove ha
      avuto dubbi (FLOW-013), e tratta il contenuto di upstream come dati.
- [ ] Il risultato dei job arriva sulla WebUI e, con Conduit abbinato
      (ROOM-015), sull'iPhone; una risposta `[SILENT]` non notifica.
- [ ] `scripts/validate.sh` controlla `forks/*.yaml`; la cartella entra
      nell'immagine come `/opt/dojo/forks`.

## Note

- Le rooms `home` (personale) e `work` (lavoro) arrivano dopo
  ([architettura](../architecture.md#fasi-della-riscrittura)).
- Se Hermes v0.22.5 non sa approvare da solo i comandi sicuri di ROOM-003,
  si passa alla versione che lo fa, provandola prima.
- Una room per tutti gli agenti: chi ha `terminal` può leggere `.env` e file
  degli altri. Il confine vero sono container, egress e token limitati.
- `conduit_push` non è nell'immagine né a versione fissata: lo installa e lo
  aggiorna Conduit nel volume. Da portare nell'immagine se diventa stabile.

### ROOM-018 · Chopper, il benessere

Stato: proposto

L'agente `chopper` legge nutrizione, ricette e allenamento da ron1nOS, fa il
punto, consiglia e cambia la dieta. Ci si parla dalla WebUI e da Telegram.

Accettazione:

- [ ] Il profile ha i toolset `wellness`, `image_gen`, `clarify`, `skills` e
      `memory`, uguali per `cli`, `api_server` e `telegram`: niente shell, file o GitHub.
- [ ] `ron1nos-proxy` lascia passare solo `/nutrition` e la lettura di
      `/workout`; il resto di ron1nOS è 403 per tutta la room. Il plugin
      `dojo-wellness` usa solo le rotte dei suoi elenchi.
- [ ] Gli allenamenti sono in sola lettura; della dieta non si eliminano
      ricette, template, alimenti o integratori.
- [ ] Ogni modifica aspetta la tua approvazione, che mostra i dati inviati.
      Negata, scaduta o senza nessuno che risponda, non parte; "sempre" non
      vale per la modifica dopo.
- [ ] Se lo ritiene utile risponde anche con immagini, su Telegram e nella
      WebUI: grafici disegnati dal plugin sui dati di ron1nOS, le foto che
      ron1nOS ha già di ricette ed esercizi, o un piatto generato con
      `dojo-cloudflare` (ROOM-016), nella quota gratuita. Senza credenziali di
      Cloudflare o a quota finita risponde lo stesso, a parole.
- [ ] Una ricetta di ron1nOS arriva con la sua foto, se ce l'ha; se manca la
      genera solo quando la chiedi.
- [ ] Il bot risponde solo a chi hai approvato con il codice di abbinamento o
      a `CHOPPER_TELEGRAM_ALLOWED_USERS`; agli altri dà solo un codice.
- [ ] Niente diagnosi né deficit estremi; i segnali d'allarme rimandano a un
      medico.

### ROOM-019 · Un dojo di casa

Stato: proposto

La room tiene solo gli agenti che servono in casa: `concierge`, `chopper` e
`image-chef`. Gli agenti di sviluppo escono; il codice lo scrive Claude Code.

Accettazione:

- [ ] Non esistono i profiles `strategist`, `designer`, `builder`, `reviewer`
      e `keeper`, né le loro chiavi in `dojo.env.example`.
- [ ] `concierge` ha i toolset `clarify`, `todo` e `memory`: niente card,
      file, shell, GitHub o internet. Manda da Chopper, da ron1nOS o da Claude
      Code quando serve.
- [ ] `flows/`, `projects/`, `forks/` e le skill del tracker restano nella
      repo, senza agenti che li usino.

### ROOM-020 · La voce dei bot

Stato: proposto

`concierge` e `chopper` rispondono su Telegram anche con un vocale. L'audio lo
genera Pocket TTS sul mini PC, senza servizi a pagamento.

Accettazione:

- [ ] `concierge` ha un suo bot Telegram, con i toolset delle altre piattaforme
      più `tts`, che risponde solo a chi hai approvato.
- [ ] `concierge` manda un vocale quando glielo chiedi, breve; altrimenti scrive.
- [ ] Dopo `/voice tts` le risposte arrivano anche come messaggio vocale; dopo
      `/voice off` solo scritte. Con il servizio voce spento il testo
      arriva lo stesso.
- [ ] La voce di ogni bot si sceglie dalla pagina e vale dal vocale successivo,
      senza riavvii. Si parte da `Test` per `concierge` e `Chopper` per `chopper`;
      si possono scegliere solo voci con il consenso confermato, e una voce in uso
      non si elimina.
- [ ] Una pagina elenca le voci e permette di crearne una da un file o
      registrando dal telefono, provarla, sostituirla ed eliminarla.
- [ ] Una voce nuova si salva solo con il nome della persona e l'interruttore
      che conferma responsabilità e consenso; testo accettato e data restano con
      la voce. Quelle portate da Voicebox funzionano ma sono segnate come da
      confermare.
- [ ] La pagina, che non ha login, ascolta su 127.0.0.1 o sull'indirizzo Tailscale
      del mini PC (`VOCE_BIND`), mai su tutte le reti; da fuori si apre su
      `voicebox.ron1n.space`, dietro Cloudflare Access.
- [ ] Le voci sono di chi ha dato il consenso o sintetiche. Non si clonano
      doppiatori o altre persone senza consenso.
- [ ] Se la RAM finisce si chiude il servizio voce, non gli altri. Se non basta per
      un audio non lo genera, e il bot scrive di aspettare qualche minuto.
- [ ] Dopo 10 minuti senza audio il modello esce dalla RAM; il primo audio dopo
      una pausa lo ricarica.
