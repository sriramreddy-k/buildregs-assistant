"""Check evidence_quote phrases against their cited PDF pages.

Example:
  python eval/check_evidence_quotes.py
  python eval/check_evidence_quotes.py eval/questions.csv --output eval/evidence_quote_check.csv
"""
from pathlib import Path
import argparse, csv, json, unicodedata
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]

def normalize(value):
    value = unicodedata.normalize('NFKC', value).casefold()
    value = value.replace('’', "'").replace('‘', "'").replace('–', '-').replace('—', '-')
    return ' '.join(value.split())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',nargs='?',default=str(ROOT/'eval/questions.csv'))
    parser.add_argument('--output',default=str(ROOT/'eval/evidence_quote_check.csv'))
    args=parser.parse_args()
    input_path=Path(args.input)
    rows=list(csv.DictReader(input_path.open(encoding='utf-8-sig',newline='')))
    pdfs={p.stem:PdfReader(str(p)) for p in (ROOT/'data/raw').glob('*.pdf')}
    out=[]
    for row in rows:
        qn=row.get('question_number') or row.get('row_number') or ''
        # The benchmark is kept in its original question order, so use row order if no number column exists.
        if not qn: qn=str(len(out)+1)
        docname=row.get('expected_doc','').strip()
        quote=row.get('evidence_quote','').strip()
        pages=[p.strip() for p in row.get('evidence_page','').split(';') if p.strip()]
        kind=row.get('evidence_type','text').strip()
        if kind=='none' or not docname:
            out.append({'question_number':qn,'expected_doc':docname,'evidence_page':';'.join(pages),'evidence_quote':quote,'check_status':'NOT_APPLICABLE','quote_checks_json':'[]','audit_note':row.get('audit_note','')})
            continue
        if docname not in pdfs:
            out.append({'question_number':qn,'expected_doc':docname,'evidence_page':';'.join(pages),'evidence_quote':quote,'check_status':'UNKNOWN_DOCUMENT','quote_checks_json':'[]','audit_note':f"No matching PDF in {ROOT/'data/raw'}"})
            continue
        doc=pdfs[docname]
        texts={}
        invalid=[]
        for value in pages:
            try:
                p=int(value)
                if p<1 or p>len(doc.pages): invalid.append(value)
                else: texts[p]=normalize(' '.join((doc.pages[p-1].extract_text() or '').split()))
            except ValueError: invalid.append(value)
        parts=[part.strip() for part in quote.split('||') if part.strip()]
        results=[]
        for part in parts:
            found=[page for page,text in texts.items() if normalize(part) in text]
            results.append({'quote':part,'matched_pages':found})
        exact=bool(results) and all(x['matched_pages'] for x in results) and not invalid
        if kind=='visual_diagram': status='VISUAL_ONLY'
        elif kind=='visual_text_layer_mismatch' and not exact: status='VISUAL_TEXT_LAYER_MISMATCH'
        elif exact: status='PASS'
        else: status='FAIL'
        note=row.get('audit_note','')
        if invalid: note=(note+'; ' if note else '')+'Invalid PDF page reference(s): '+','.join(invalid)
        out.append({'question_number':qn,'expected_doc':docname,'evidence_page':';'.join(pages),'evidence_quote':quote,'check_status':status,'quote_checks_json':json.dumps(results,ensure_ascii=False),'audit_note':note})
    output=Path(args.output); output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(out[0]));writer.writeheader();writer.writerows(out)
    totals={}
    for row in out: totals[row['check_status']]=totals.get(row['check_status'],0)+1
    print('Evidence-quote check counts:',json.dumps(totals,sort_keys=True))
    print(f'Wrote {output.resolve()}')

if __name__=='__main__': main()
