"""Summarize v2 full and text-answerable evaluation results."""
from pathlib import Path
import csv

ROOT=Path(__file__).resolve().parents[1]
eval_dir=ROOT/'eval'
key={r['question']:r for r in csv.DictReader((eval_dir/'questions.csv').open(encoding='utf-8-sig',newline=''))}
summary=[]
for run in ('top5','top8'):
    path=eval_dir/f'results_v2_{run}.csv'
    rows=list(csv.DictReader(path.open(encoding='utf-8-sig',newline='')))
    if len(rows)!=30: raise SystemExit(f'{path} has {len(rows)} results, expected 30')
    answerable=[r for r in rows if r['expected_doc'].strip()]
    text_rows=[r for r in answerable if key[r['question']].get('evidence_type')=='text']
    unanswerable=[r for r in rows if not r['expected_doc'].strip()]
    for label, subset in [('all_answerable_25',answerable),('text_answerable_23',text_rows)]:
        hits=sum(r['retrieval_hit'].strip().lower()=='true' for r in subset)
        correct=sum(r['judged_correct'].strip().lower()=='true' for r in subset)
        summary.append({'run':run,'subset':label,'questions':len(subset),'retrieval_hits':hits,'retrieval_hit_pct':round(100*hits/len(subset),1),'judged_correct':correct,'answer_accuracy_pct':round(100*correct/len(subset),1),'correct_refusals':'','refusal_questions':''})
    refusals=sum(r['refused'].strip().lower()=='true' for r in unanswerable)
    summary.append({'run':run,'subset':'refusal_controls','questions':len(unanswerable),'retrieval_hits':'','retrieval_hit_pct':'','judged_correct':'','answer_accuracy_pct':'','correct_refusals':refusals,'refusal_questions':len(unanswerable)})
out=eval_dir/'results_v2_summary.csv'
with out.open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
for row in summary: print(row)
print(f'Saved {out}')
