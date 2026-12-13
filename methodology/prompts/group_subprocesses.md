Sei un process analyst. Il processo «{{process}}» contiene queste skills di attività (numerate):
{{skills}}

Sottoprocessi già esistenti in questo processo (codice: nome → skills che contengono):
{{existing}}

Raggruppa le skills in **sottoprocessi**: un sottoprocesso è una sequenza coerente di attività con un
innesco riconoscibile e un risultato di valore (es. "Gestire l'acquisto d'emergenza", "Qualificare i
fornitori").

Regole:
- Ogni sottoprocesso contiene da 2 a {{max_children}} skills. Una skill che non si lega bene a nessun
  gruppo resta fuori da tutti i gruppi: non forzarla.
- Ogni skill compare al massimo in un gruppo.
- Se una skill appartiene a un sottoprocesso già esistente, usa `existing_code` con il suo codice invece
  di crearne uno nuovo.
- `name` per un nuovo gruppo: verbo all'infinito + oggetto, in {{output_language}}, che descriva l'intero
  sottoprocesso (non una sua attività). `description`: una frase su cosa comprende.
- Il flusso principale del processo (es. richiesta → approvazione → ordine → ricevimento → fattura →
  pagamento) va diviso in pochi sottoprocessi per fasi, non in un solo gruppo con tutte le attività.
- Le attività di governo del processo (KPI, audit, accessi ai sistemi, continuità) possono formare un
  sottoprocesso a sé.
