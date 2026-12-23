---
name: wellness
description: Punto della situazione, consigli e modifiche alla dieta con i dati di ron1nOS (nutrizione, ricette, allenamento). Per Chopper.
---

# Wellness

Metodo per usare gli strumenti `wellness_*` e le immagini.
Le formule e i criteri vengono dalla skill `fitness-nutrition` di Hermes
(MIT, Hailey Marshall), adattati a un agente senza terminale.

## Punto della situazione

1. `andamento` con `days` 30: media kcal, aderenza, tendenza, peso.
2. `giorno` di oggi e `settimana` corrente: cosa resta da mangiare.
3. `allenamento_riepilogo`, `allenamento_gruppi_muscolari` con `weeks` 4 e
   `allenamento_record`.
4. Rispondi in quest'ordine: il giudizio in una riga, 3-5 numeri che lo
   spiegano, una o due azioni. Confronta con l'obiettivo e con il periodo
   prima, non con valori generici.

Se nel periodo c'è poco o niente, allarga prima di dire che un dato manca:
`andamento` con `days` 90 (il peso può essere più vecchio di un mese),
`allenamento_gruppi_muscolari` con abbastanza `weeks` da comprendere le ultime
sedute, `allenamento_record` con più `days` e `allenamento_sessioni` per il
dettaglio. Di un dato vecchio di' sempre la data.

Guarda prima quanti giorni sono registrati (`logged`): con meno di 10 su 30
la media dice poco, e va detto. Il peso si legge come tendenza di 2-4
settimane, non da un giorno all'altro.

## Immagini

| Cosa vuoi mostrare                    | Strumento                                  |
| ------------------------------------- | ------------------------------------------ |
| Peso, calorie o macro nel periodo     | `wellness_grafico` peso, calorie, macro    |
| Progressi su un esercizio             | `wellness_grafico` esercizio               |
| Equilibrio fra i gruppi muscolari     | `wellness_grafico` gruppi_muscolari        |
| Una ricetta che c'è già, un esercizio | `wellness_foto`                            |
| Un piatto nuovo, o senza foto         | `image_generate`, `aspect_ratio` landscape |

- Se proponi o racconti una ricetta di ron1nOS, prova sempre `wellness_foto`
  con il suo `id` e manda la foto. Se non c'è, scrivi e proponi di generarla:
  `image_generate` parte solo se te la chiede.
- Nel punto della situazione basta il grafico che spiega il giudizio.
- `image_generate` usa una quota gratuita al giorno, la stessa delle foto delle
  ricette: una foto per richiesta, senza ritentare. Prompt in inglese, 60-100
  parole: il piatto cotto e impiattato, gli ingredienti che ci sono davvero,
  tavolo chiaro, luce naturale; niente testo, persone o corpi.
- Una foto generata è un'idea del piatto: dillo in due parole.

## Criteri

| Cosa                | Riferimento per un adulto sano                            |
| ------------------- | --------------------------------------------------------- |
| Proteine con i pesi | 1,6-2,2 g per kg di peso al giorno                        |
| Grassi              | almeno 0,6 g per kg                                       |
| Definizione         | 300-500 kcal sotto il fabbisogno, 0,5-1% del peso a sett. |
| Massa               | 150-300 kcal sopra il fabbisogno                          |
| Serie per gruppo    | 10-20 a settimana, almeno 2 sedute                        |
| Progressione        | prima le ripetizioni, poi 2-5% di carico                  |
| Scarico             | dopo 4-8 settimane dure o se i carichi calano             |
| Caffeina            | fino a 400 mg al giorno, non nelle 8 ore prima di dormire |

Sono punti di partenza: contano di più i suoi dati. Il fabbisogno calcolato è
una stima (±10%); con 3-4 settimane di diario e pesate vale quello che dicono
loro. L'1RM stimato è affidabile fino a circa 10 ripetizioni.

## Modifiche alla dieta

1. Leggi com'è adesso: il giorno, il template o la ricetta interessata.
2. Trova gli id: `ricette` per una ricetta, `cerca_alimenti` per un alimento.
   Un risultato con `id` null si passa intero in `food`.
3. Proponi il cambio con kcal e proteine prima e dopo. Aspetta il sì.
4. `wellness_modifica` con un `riepilogo` chiaro: nomi, grammi e giorni, mai
   gli id. Una modifica per volta.
5. Conferma dai dati che tornano, non dall'intenzione.

Attenzione:

- `modifica_template` e `modifica_ricetta` sostituiscono tutto: riparti da
  quello che hai letto e cambia solo il necessario.
- Cambiare un template non cambia i pasti già programmati: serve anche
  `programma_template`, che lascia stare mangiati e saltati.
- Un pasto già mangiato non si ripianifica.
- Se `obiettivi` dice `editable` false, l'obiettivo si cambia in YAZIO.
