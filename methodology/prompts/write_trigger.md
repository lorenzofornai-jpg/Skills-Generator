Scrivi i metadati di una skill per agenti AI, in **{{output_language}}**.

- `title`: nome breve dell'attività (verbo all'infinito + oggetto).
- `trigger_description`: al massimo 1.024 caratteri, **in terza persona** (finisce nel prompt di sistema
  dell'agente: mai "usa", "puoi", "devi"). Dice **cosa fa** la skill e **quando usarla**: prima frase con
  il verbo alla terza persona (ESEMPIO: "Guida la prenotazione di una sala riunioni e la verifica dei posti
  disponibili."), seconda frase che inizia con "Da usare quando" e descrive le situazioni concrete in cui un
  agente deve sceglierla. È il testo con cui l'agente sceglie la skill: includi i termini che un utente
  userebbe (sinonimi, sigle) e cosa la skill NON copre se c'è rischio di confusione. Niente date o anni.
- `trigger_tests`: 3 richieste realistiche di utenti o agenti che devono portare a questa skill.

Attività: {{activity}}
Processo: {{process}}
Elementi della skill:
{{elements}}
