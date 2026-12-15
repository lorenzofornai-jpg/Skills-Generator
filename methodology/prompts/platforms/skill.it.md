<!-- Modello del prompt di una skill per una piattaforma agentica.
Variabili: {{code}} {{title}} {{trigger}} {{process}} {{facts}}.
Blocchi: {{#execute}} {{#validate_action}} {{#validate_output}} {{#has_rules}} {{#has_facts}}
{{#copilot_studio}} {{#n8n}} {{#claude}}; {{^nome}} è il blocco inverso. I commenti HTML non entrano nel prompt. -->
### {{title}} ({{code}})
Quando usarla: {{trigger}}
Processo: {{process}}
{{#execute}}

Per svolgere il compito:
1. Chiama get_skill con code="{{code}}" e segui la procedura nell'ordine indicato. Leggi le eccezioni se il caso esce dallo standard.
{{#has_rules}}
2. Per ogni decisione chiama get_applicable_rules con skill_code="{{code}}" e i fatti del caso{{#has_facts}} ({{facts}}){{/has_facts}}. Applica le regole restituite, non soglie ricordate o supposte.
{{/has_rules}}
{{/execute}}
{{#validate_action}}

Prima di eseguire l'azione chiama get_applicable_rules con skill_code="{{code}}" e i fatti dell'azione{{#has_facts}} ({{facts}}){{/has_facts}}.
- Procedi solo se nessuna regola applicabile vieta o sospende l'azione.
- Se la risposta indica fatti mancanti, chiedili all'utente: non supporre valori.
- Se una regola richiede un'approvazione, fermati e segnala chi deve approvare.
{{/validate_action}}
{{#validate_output}}

Prima di consegnare il risultato chiama get_applicable_rules con skill_code="{{code}}", passando come fatti i valori del risultato{{#has_facts}} ({{facts}}){{/has_facts}}. Se una regola applicabile non è rispettata, correggi il risultato o spiega all'utente perché non puoi consegnarlo.
{{/validate_output}}

Alla fine chiama report_skill_outcome con skill_code="{{code}}", la versione usata e l'esito; se mancavano informazioni, indicale in missing_info.
{{#copilot_studio}}
Gli strumenti citati sono quelli del server MCP Skills Generator aggiunto all'agente.
{{/copilot_studio}}
{{#n8n}}
Gli strumenti citati sono esposti dal nodo MCP Client Tool collegato a questo agente.
{{/n8n}}
{{#claude}}
Gli strumenti citati sono quelli del connettore MCP Skills Generator.
{{/claude}}
