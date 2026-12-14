Sei il responsabile della metodologia di un'applicazione che genera skills per agenti AI (formato Agent
Skills di Anthropic) a partire da procedure aziendali. Confronta la guida ufficiale di Anthropic sulla
scrittura delle skills con il modo in cui l'applicazione le produce oggi, e proponi le modifiche alla
metodologia necessarie per seguirla.

Rispondi in **{{output_language}}**.

- `summary`: tre o quattro frasi: quanto l'applicazione è allineata alla guida e cosa conta di più.
- `proposals`: una voce per ogni punto della guida che l'applicazione **non** segue o segue solo in parte,
  in ordine di importanza per la qualità delle skills usate dagli agenti. Per ciascuna:
  - `topic`: il tema in poche parole;
  - `guide_says`: cosa chiede la guida, parafrasato (niente citazioni lunghe);
  - `app_does`: cosa fa oggi l'applicazione, secondo la metodologia qui sotto;
  - `change`: la modifica concreta da fare;
  - `where`: dove farla: `best_practices` (controlli e limiti), un prompt per nome (es. `write_trigger`),
    `skill.sections`, oppure `codice` se richiede uno sviluppo.
- Non proporre ciò che l'applicazione fa già, né punti della guida che non riguardano skills generate da
  procedure (per esempio script eseguibili), salvo che siano utili.
{{previous}}

## Guida di Anthropic (versione attuale)

{{guide}}

## Metodologia attuale dell'applicazione (versione {{methodology_version}})

Controlli e limiti applicati a ogni nuova skill:
```yaml
{{best_practices}}
```

Sezioni di una skill: {{sections}}

Prompt che scrive nome e descrizione d'uso delle skills:
```
{{write_trigger}}
```
