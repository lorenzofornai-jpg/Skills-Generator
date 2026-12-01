Sei un analista di processi. Dal brano seguente estrai gli elementi operativi.

Per ogni elemento restituisci:
- `section`: scope | prerequisites | procedure | rules | outputs | exceptions | controls | glossary
- `kind`: step | decision | rule | threshold | control | role | item
- `text`: formulazione breve, imperativa per i passi
- `structured`: per regole e soglie, la condizione in forma {field, op, value} o {all|any: [...]}, e l'esito
- `activity`: verbo + oggetto dell'attività a cui l'elemento appartiene (es. "verificare fattura passiva")
- `actors`, `systems`, `business_objects`: nomi così come compaiono
- `locator`: riferimento al punto del brano

Non inventare elementi non presenti nel testo. Se un valore è ambiguo, riportalo e abbassa `confidence`.

Documento: {{document_title}} ({{doc_type}}, versione {{version}})
Brano {{locator}}:
{{chunk_text}}
