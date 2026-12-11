"""Build a read-only, individually annotated review dossier; never apply suggestions."""
import argparse
from collections import Counter
import hashlib
import html
import json
from pathlib import Path


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def build(root):
    cases = json.loads((root / 'review-input.json').read_text(encoding='utf-8'))
    decisions_file = Path(__file__).with_name('review_decisions_20261204.txt')
    decisions = {}
    for line in decisions_file.read_text(encoding='utf-8').splitlines():
        if not line or line.startswith('#'):
            continue
        number, raw, certainty, reason = line.split('|', 3)
        number = int(number)
        assert number not in decisions and certainty in ('H', 'M', 'Q')
        if raw in ('=', '?'):
            proposed = raw
        else:
            pairs = [part.split(':') for part in raw.split(',')]
            assert len({key for key, _ in pairs}) == len(pairs)
            proposed = {key: {'+': 'Positiv', '-': 'Negativ', '0': 'Neutral'}[value] for key, value in pairs}
            assert all(1 <= int(key) <= 38 for key in proposed)
        decisions[number] = proposed, certainty, reason
    assert len(cases) == 503 and set(decisions) == set(range(1, 504))
    assert len({(case['intnr'], case['month'], case['source_variable']) for case in cases}) == 503
    codebook_file = Path(__file__).resolve().parents[2] / 'AIGateway.CSS/Codebooks/css-codes.imported.json'
    labels = {str(item['number']): item for item in json.loads(codebook_file.read_text(encoding='utf-8'))['labels']}
    categories = {'keep': 'Beibehalten vorgeschlagen', 'change': 'Eindeutiger Korrekturvorschlag',
                  'internal': 'Vorschlag mit Auslegungsspielraum', 'question': 'Fachliche Klärung'}
    rows = []
    for case in cases:
        original = case['result']
        proposed, certainty, reason = decisions[case['n']]
        proposed = original['codes'] if proposed == '=' else None if proposed == '?' else proposed
        changed = None if proposed is None else proposed != original['codes']
        category = ('change' if changed else 'keep') if certainty == 'H' else 'internal' if certainty == 'M' else 'question'
        candidates = original.get('candidateCodeIds')
        absent = None if candidates is None or proposed is None else sorted(
            int(code) for code in proposed if int(code) not in candidates)
        sources = []
        for code in sorted(set(original['codes']) | set(proposed or {}), key=int):
            sources.append({'code': int(code), 'label': labels[code]['code'], 'rule': labels[code]['codingRule']})
        rows.append({
            'reviewNumber': case['n'], 'localRowId': case['id'], 'gatewayStatementId': 2100000000 + case['id'],
            'intnr': case['intnr'], 'month': case['month'], 'sourceVariable': case['source_variable'],
            'spssRow': case['SPSS_Zeile'], 'score': case['score'], 'text': case['text'],
            'existingResult': original, 'proposedCodes': proposed, 'codesWouldChange': changed,
            'category': category, 'categoryLabel': categories[category], 'certainty': certainty,
            'reason': reason, 'referenceRules': sources,
            'candidateCodeIds': candidates, 'proposedCodesAbsentFromCandidates': absent,
            'approvedForApplication': False,
        })
    counts = dict(Counter(row['categoryLabel'] for row in rows))
    warnings = Counter(warning for row in rows for warning in row['existingResult'].get('validationWarnings', []))
    extra = json.loads((root / 'price-screening-outside-review.json').read_text(encoding='utf-8'))
    questions = [
        {'title': 'Allgemeine Kommunikation und Information', 'numbers': [22, 92, 118, 161, 248, 263, 290, 305, 332, 343],
         'question': 'Sollen allgemeine Kommunikationsbewertungen ohne Mitarbeiter-, Kanal- oder Prozessbezug unter 38 Service allgemein laufen? Transparenz nur bei ausdrücklichem Inhalt unter 2; Kanalnennung allein liefert keine Appbewertung.'},
        {'title': 'Rückzahlungen ohne Dauer- oder Prozessaussage', 'numbers': [4, 56, 71, 103, 226, 364, 389, 412, 466],
         'question': 'Wie sollen bloße Nennungen von Auszahlung/Bezahlung/Rückerstattung behandelt werden, wenn weder Zahler noch Dauer oder Einfachheit erkennbar sind? Kein 19 ohne Dauer und kein 7 ohne Prämienzahlungsprozess; fachliche Standardzuordnung 18/36 bzw. Auffangcode festlegen.'},
        {'title': 'Unspezifische Verbesserung und keine Beanstandung', 'numbers': [8, 13, 43, 119, 166, 241, 284, 297, 336, 402, 432, 471],
         'question': 'Bestätigt ihr 35 neutral für besser-geht-immer ohne Sachthema und 34 neutral für nichts zu sagen/nichts Besonderes analog der bisherigen Kundenfreigabe? Nichts zu beanstanden kann hingegen implizite Zufriedenheit ausdrücken; diese Grenze bitte einheitlich festlegen.'},
        {'title': 'Unbestimmte Themen, Zusatzversicherungsprobleme und Zahlungsreferenz', 'numbers': [10, 30, 47, 49, 84, 149, 167, 183, 275, 335, 346, 439, 485],
         'question': 'Welche Auffangzuordnung ist gewünscht, wenn Hilfe, Qualität oder ein Problem genannt wird, der Bezug aber offen bleibt (etwa Beratung 4, Produkt 9, Übernahme 18, Aufnahme 11, Modell 12)? Keine konkreten Abläufe oder Ablehnungen hinzuerfinden; bei nicht auflösbarem Text einen gemeinsamen Auffangcode festlegen.'},
        {'title': 'Unbestimmte Digitalisierung und sehr kurze Fragmente', 'numbers': [236, 239, 265, 292, 344, 434, 443, 455, 472, 482],
         'question': 'Wie weit darf aus Digitalisierung, digitalem Auftritt, Prox oder Serviceumfang ein Kanal bzw. Thema erschlossen werden? Website 23, Portal 24 und Prävention 10 nur bei entsprechendem Bezug; für unauflösbare Fragmente Auffangregel festlegen.'},
        {'title': 'Gegensätzliche Wertungen desselben Codes', 'numbers': [46, 156, 269, 334, 354, 356, 391, 403, 456],
         'question': 'Ein Sentimentfeld pro Code kann positive und negative Teilbewertungen nicht gleichzeitig abbilden. Für gleichgewichtige Gegensätze schlagen wir neutral vor; bei eindeutig zeitlichem Wechsel die aktuelle Bewertung, bei klar unterschiedlichem persönlichem Bezug die relevante eigene Erfahrung priorisieren. Ist das fachlich gewünscht?'},
    ]
    lookup = {row['reviewNumber']: row for row in rows}
    for question in questions:
        question['examples'] = [{key: lookup[n][key] for key in ('reviewNumber', 'localRowId', 'intnr', 'month', 'text')}
                                for n in question['numbers']]
    assigned = {number for question in questions for number in question['numbers']}
    assert all(row['reviewNumber'] in assigned for row in rows if row['category'] == 'question')
    summary = {
        'date': '2026-12-04', 'purpose': 'Prüf- und Korrekturvorschläge, nicht freigegeben und nicht angewendet',
        'reviewedCases': len(rows), 'counts': counts,
        'withoutExistingCodes': sum(not row['existingResult']['codes'] for row in rows),
        'proposalsWithMissingCandidateCodes': sum(bool(row['proposedCodesAbsentFromCandidates']) for row in rows),
        'warnings': dict(warnings), 'additionalPriceScreeningFlags': len(extra),
        'additionalPriceFlagsWithoutCandidate6': sum(row['candidate6Missing'] is True for row in extra),
        'note': '132 Zusatztreffer sind ein lexikalisches Screening, keine 132 bestätigten Fehler; etwa Prämienverbilligung kann korrekt Code 7 sein. Der Restbestand ist damit nicht fachlich vollständig geprüft.',
        'provenance': {'decisionsSha256': sha(decisions_file), 'inputSha256': sha(root / 'review-input.json'),
                       'codebookSha256': sha(codebook_file),
                       'reference': 'CSS-Codierleitfaden 2026-10-16 und bestätigte Kundenregeln 2026-10-30/2026-11-24/2026-12-01; keine neuen Regeln angewendet'},
    }
    output = root / 'Review-20261204'
    output.mkdir(exist_ok=True)
    (output / 'Korrekturvorschlaege.json').write_text(
        json.dumps({'summary': summary, 'questions': questions, 'cases': rows}, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'Zusatzscreening-Preis.json').write_text(json.dumps(extra, ensure_ascii=False, indent=2), encoding='utf-8')
    esc = lambda value: html.escape(str(value))

    def format_codes(codes):
        if codes is None:
            return '<em>Offen – keine abschließende Zuordnung</em>'
        if not codes:
            return '<em>Keine Codes</em>'
        return '<br>'.join(f'<b>{esc(code)} / {esc(sentiment)}</b> · {esc(labels[code]["code"])}'
                          for code, sentiment in sorted(codes.items(), key=lambda item: int(item[0])))

    doc = ['''<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CSS – Prüfung und Korrekturvorschläge</title><style>
body{font:15px/1.5 system-ui,sans-serif;margin:24px;color:#183247;background:#f6f8fb}h1,h2{color:#14374e}section{background:white;padding:20px;margin:18px 0;border-radius:8px}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border:1px solid #d5dee6;padding:10px;text-align:left;vertical-align:top}th{background:#e8eff5;position:sticky;top:0;z-index:1}.controls{display:flex;gap:12px;flex-wrap:wrap;margin:15px 0}input,select,button{padding:10px;font:inherit}.tag{display:block;font-weight:650;margin-bottom:8px}.change .tag{color:#9e4b00}.keep .tag{color:#12624b}.question .tag{color:#92322b}.internal .tag{color:#605480}.small{font-size:12px;color:#536472}.notice{border-left:5px solid #cc7a24;padding:12px;background:#fff2df}details{margin-top:8px}a{color:#145c94}.wrap{overflow:auto}#search{min-width:320px;max-width:90vw}@media print{.controls{display:none}th{position:static}section{break-inside:avoid}body{margin:0}table{font-size:10px}}</style>
<h1>CSS: Prüfung der 503 auffälligen Fälle</h1><p>Stand 04.12.2026 · Vorläufige fachliche Einzelprüfung anhand des vorhandenen Leitfadens und der bestätigten Kundenregeln.</p>
<p class="notice"><b>Keine Ergebnisse geändert.</b> Alle Vorschläge benötigen eine fachliche Freigabe. Ein Beibehalten-Vorschlag hebt ein gespeichertes Review-Flag nicht automatisch auf. Dies ist keine Freigabe der SPSS-Datei.</p><section><h2>Ergebnis der Einzelprüfung</h2>''']
    doc.append('<ul>' + ''.join(f'<li><b>{count}</b> {esc(label)}</li>' for label, count in counts.items()) + '</ul>')
    doc.append('<p>Abgeglichen wurden lokale Zeilen-ID, INTNR/Monat, Aussage, KUZU, bisherige Codes, Review-/Validierungsfelder und gespeicherte Kandidatenlisten. Der Originaltext bleibt maßgeblich; KUZU wird nur für reine Preisnennungen verwendet.</p>')
    doc.append('<p>IDs: <b>lokale Zeilen-ID und Gateway-ID</b> bezeichnen diesen KI-PC-Lauf; sie sind nicht automatisch die Statement-IDs des Web-Dashboards. Zum Abgleich dienen INTNR, Monat und Text. Die SPSS-Zeile ist 1-basiert.</p>')
    doc.append('<p><a href="Korrekturvorschlaege.json" download>Vollständige Prüfdaten als JSON</a> · <a href="Zusatzscreening-Preis.json" download>Zusatzscreening als JSON</a></p></section>')
    doc.append('<section><h2>Technischer Befund und Reichweite</h2><p>Mehrere eindeutig benötigte Codes fehlten in den gespeicherten Kandidatenlisten. Der Parser akzeptiert ausschließlich Kandidaten-IDs; ein fehlender Code kann daher vom Modell nicht wirksam ausgewählt werden. Im Quellstand begrenzt das Ranking den Pool auf maximal 20; weitere Codes werden nur bei aktivierter AllCandidates-Konfiguration angehängt. Die genaue Rankingentscheidung des produktiven Laufs lässt sich aus den Ergebnisdaten allein nicht rekonstruieren.</p>')
    doc.append('<p>Beispiele: „Es ist preiswert.“ (INTNR 925060210), „preislich ist es ein problem“ (925100437), „Wird immer teurer und kann ich mir bald nicht mehr leisten.“ (926090622): jeweils Code 6 weder vergeben noch als Kandidat gespeichert.</p>')
    doc.append(f'<p>Eine zusätzliche Stichwortsuche außerhalb der 503 Fälle fand <b>{len(extra)} potenzielle Preislücken</b>; bei <b>{summary["additionalPriceFlagsWithoutCandidate6"]}</b> davon fehlt Code 6 nachweislich in der Kandidatenliste. Das sind Screeningtreffer, keine abschließend bestätigten Fehler. Allgemeine Kassenkritik kann korrekt 30 sein, Prämienverbilligung korrekt 7.</p>')
    doc.append('<p><b>Vor Kundenübergabe:</b> Die 503 Vorschläge intern freigeben, offene Regeln klären, die zusätzlichen Screeningtreffer fachlich prüfen und Kandidatenauswahl an einer getrennten Testkopie validieren. Bisherige Daten und SPSS-Datei bleiben als Vergleich erhalten. Warnungen über nicht wortgetreue Belege sind Prüfhinweise und beweisen für sich keine falsche Kodierung.</p></section>')
    doc.append('<section><h2>Gebündelte Abstimmungsfragen</h2><p>Diese sechs Themen bündeln wiederkehrende Auslegungsfragen; nicht jeder Einzelfall muss separat an den Kunden gehen.</p>')
    for i, question in enumerate(questions, 1):
        examples = '; '.join(f'#{x["localRowId"]} · INTNR {x["intnr"]} · {x["month"]}: {x["text"]}' for x in question['examples'][:3])
        doc.append(f'<h3>{i}. {esc(question["title"])}</h3><p>{esc(question["question"])}</p><p class="small">Beispiele mit lokalen IDs: {esc(examples)}</p>')
    doc.append('''</section><section><h2>Einzelprüfung aller 503 Fälle</h2><div class="controls"><input id="search" type="search" placeholder="INTNR, lokale ID, Text oder Begründung suchen"><select id="category"><option value="">Alle Gruppen</option>''')
    doc.extend(f'<option value="{key}">{esc(label)}</option>' for key, label in categories.items())
    doc.append('''</select><label><input id="empty" type="checkbox"> Bisher ohne Code</label><label><input id="missing" type="checkbox"> Vorschlag fehlt im Kandidatenpool</label><button id="reset">Filter zurücksetzen</button></div><p id="visible"></p><div class="wrap"><table><thead><tr><th>Fall / Identifikation</th><th>Aussage</th><th>Bisher</th><th>Vorschlag</th><th>Begründung / Diagnose</th></tr></thead><tbody id="cases">''')
    for row in rows:
        existing = row['existingResult']
        warning = existing.get('validationWarnings', [])
        diagnostic = ' · '.join(warning) if warning else ('Review markiert; kein Warntext gespeichert' if existing['review'] else 'Kein Review markiert')
        if row['candidateCodeIds'] is None:
            diagnostic += ' · Keine Kandidatenliste gespeichert (z. B. Oktober-Seed)'
        elif row['proposedCodesAbsentFromCandidates']:
            diagnostic += ' · Vorschlagscodes außerhalb damaliger Kandidaten: ' + ', '.join(map(str, row['proposedCodesAbsentFromCandidates']))
        references = ''.join(f'<p><b>Code {item["code"]}: {esc(item["label"])}</b><br>{esc(item["rule"])}</p>' for item in row['referenceRules'])
        searchable = esc(' '.join(str(row[key]) for key in ('localRowId', 'gatewayStatementId', 'intnr', 'month', 'text', 'reason')))
        doc.append(f'<tr class="case {row["category"]}" data-category="{row["category"]}" data-empty="{int(not existing["codes"])}" data-missing="{int(bool(row["proposedCodesAbsentFromCandidates"]))}" data-search="{searchable}">'
                   f'<td><b>Prüffall {row["reviewNumber"]}</b><br>Lokal #{row["localRowId"]}<br>INTNR {row["intnr"]}<br>Monat {row["month"]}<br><span class="small">Gateway {row["gatewayStatementId"]}<br>SPSS-Zeile {row["spssRow"]}</span></td>'
                   f'<td>{esc(row["text"])}<p class="small">KUZU: {row["score"]}/10</p></td><td>{format_codes(existing["codes"])}</td>'
                   f'<td><span class="tag">{esc(row["categoryLabel"])}</span>{format_codes(row["proposedCodes"])}</td>'
                   f'<td>{esc(row["reason"])}<p class="small">{esc(diagnostic)}</p><details><summary>Leitfaden / damalige Kandidaten</summary>{references}<p>Kandidaten: {esc(row["candidateCodeIds"])}</p></details></td></tr>')
    doc.append('''</tbody></table></div></section><section><h2>Zusatzscreening außerhalb der 503 Fälle</h2><p>Diese Liste ist ausschließlich ein technisches Screening auf Preisbegriffe ohne Code 6. Sie ist nicht als Korrekturliste freigegeben und kann korrekte Fälle enthalten.</p><details><summary>Alle Screeningtreffer anzeigen</summary><table><tr><th>Lokale ID / INTNR / Monat</th><th>Aussage</th><th>Bisher</th><th>Kandidat 6</th></tr>''')
    for row in extra:
        presence = 'Fehlt' if row['candidate6Missing'] is True else 'Vorhanden' if row['candidate6Missing'] is False else 'Nicht gespeichert'
        doc.append(f'<tr><td>#{row["id"]}<br>{row["intnr"]}<br>{row["month"]}</td><td>{esc(row["text"])}</td><td>{format_codes(row["codes"])}</td><td>{presence}</td></tr>')
    doc.append('''</table></details></section><script>
const all=[...document.querySelectorAll('tr.case')], search=document.getElementById('search'), category=document.getElementById('category'), empty=document.getElementById('empty'), missing=document.getElementById('missing');
function filter(){let count=0;const term=search.value.toLocaleLowerCase();all.forEach(row=>{let show=(!category.value||row.dataset.category===category.value)&&(!empty.checked||row.dataset.empty==='1')&&(!missing.checked||row.dataset.missing==='1')&&(!term||row.dataset.search.toLocaleLowerCase().includes(term));row.hidden=!show;if(show)count++;});document.getElementById('visible').textContent=count+' von 503 Fällen angezeigt';}
[search,category,empty,missing].forEach(el=>el.addEventListener('input',filter));document.getElementById('reset').addEventListener('click',()=>{search.value='';category.value='';empty.checked=false;missing.checked=false;filter();});filter();
</script></html>''')
    (output / 'Korrekturpruefung.html').write_text('\n'.join(doc), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(output / 'Korrekturpruefung.html')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    build(parser.parse_args().root)
