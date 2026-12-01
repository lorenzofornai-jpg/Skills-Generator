Confronta un elemento candidato con un elemento esistente della stessa skill o di skill vicine.

Classifica la relazione in una sola classe:
- `identical`: stesso significato e stessi valori
- `reworded`: stesso significato, formulazione diversa
- `modified`: stesso oggetto ma valori, condizioni o attori diversi (indica quali)
- `contradiction`: le due affermazioni non possono essere vere insieme
- `new`: oggetti diversi, nessuna relazione
- `obsolete`: il candidato dichiara superato l'esistente

Presta particolare attenzione a numeri, soglie, scadenze, ruoli e negazioni.

Candidato: {{candidate}}  (fonte {{candidate_source}})
Esistente: {{existing}}  (fonti {{existing_sources}}, bloccato: {{locked}})

Rispondi in JSON: {"class": ..., "changed_fields": [...], "confidence": 0-1, "rationale": "..."}
