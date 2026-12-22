# Skill

Skill Hermes di supporto, che non sono flussi: un agente le usa dentro il
suo lavoro. Come `flows/`, la cartella è montata in sola lettura nelle
rooms (`/opt/dojo/skills`) e ogni profile la carica con
`skills.external_dirs` solo se gli serve.

| Skill                                             | Chi la usa                              | Cosa fa                                                                                                     |
| ------------------------------------------------- | --------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| [grilling](grilling/SKILL.md)                     | Nico Robin (`concierge`)                | intervista a turni una richiesta di lavoro vaga, finché è chiara                                            |
| [grilling-with-docs](grilling-with-docs/SKILL.md) | Shikamaru (`strategist`)                | rivede il piano di Nico Robin contro i documenti del repo, poi grilling e specifica scritta durante         |
| [kanban-card](kanban-card/SKILL.md)               | tutti gli agenti                        | domande dal worker, risposta a un blocco, card fallita, tentativi massimi, quando una card è finita         |
| [handoff-brief](handoff-brief/SKILL.md)           | chi crea una card per un altro agente   | modello fisso della consegna: obiettivo, criteri, decisioni, repo e riferimenti, con il completion contract |
| [tracker-github](tracker-github/SKILL.md)         | strategist, designer, builder, reviewer | issue di un progetto con tracker GitHub: leggere, creare, commentare, stato, assegnatario                   |
| [tracker-jira](tracker-jira/SKILL.md)             | strategist, designer, builder, reviewer | le stesse operazioni su Jira Cloud, con il server MCP `atlassian`                                           |
| [wellness](wellness/SKILL.md)                     | Chopper (`chopper`)                     | punto della situazione, criteri e modifiche alla dieta con i dati di ron1nOS                                |

Le domande a scelta multipla passano sempre dal tool `clarify`, con le
opzioni in `choices`.
