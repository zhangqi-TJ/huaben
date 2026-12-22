"""Read-only consistency gate for current corpus, scopes, layers and exports."""
import argparse,csv,hashlib,json,sqlite3,unicodedata
from collections import Counter
from pathlib import Path
from narrative_scope import get_scope

def validate(root):
    db=sqlite3.connect((root/'huaben.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    errors=[]; counts=Counter()
    def check(ok,kind,work_id='',detail=''):
        counts[kind]+=1
        if not ok:errors.append(dict(check=kind,work_id=work_id,detail=detail))
    check(db.execute('pragma integrity_check').fetchone()[0]=='ok','sqlite_integrity')
    check(not db.execute('pragma foreign_key_check').fetchall(),'foreign_keys')
    works={x['work_id']:dict(x) for x in db.execute('select * from works')}
    layers=json.loads((root/'text_layers.json').read_text('utf-8'))
    scopes=json.loads((root/'analysis_scopes.json').read_text('utf-8'))
    check(set(works)==set(layers['works'])==set(scopes['works']),'work_sets')
    check(set(works)=={p.stem for p in (root/'texts').glob('*.txt')},'text_file_set')
    texts={}
    for wid,w in works.items():
        b=(root/w['text_file']).read_bytes();t=b.decode('utf-8');texts[wid]=t;h=hashlib.sha256(b).hexdigest()
        check('\r' not in t,'canonical_lf',wid)
        for name,record in [('works',w),('layers',layers['works'][wid]),('scopes',scopes['works'][wid])]:
            check(record.get('sha256',record.get('source_sha256'))==h,name+'_hash',wid)
        for table in ['paragraphs','text_form_spans','text_segments']:
            rows=list(db.execute(f'select * from {table} where work_id=? order by start_offset',(wid,)))
            for x in rows:
                a,b=x['start_offset'],x['end_offset']
                check(0<=a<b<=len(t) and t[a:b]==x['text'],table+'_slice',wid,str((a,b)))
            check(all(a['end_offset']<=b['start_offset'] for a,b in zip(rows,rows[1:])),table+'_nonoverlap',wid)
            if table=='text_segments':check(''.join(x['text'] for x in rows)==t,'segment_full_coverage',wid)
            if table=='paragraphs':
                mask=[False]*len(t)
                for x in rows:mask[x['start_offset']:x['end_offset']]=[True]*(x['end_offset']-x['start_offset'])
                check(all(covered or ch.isspace() for covered,ch in zip(mask,t)),'paragraph_content_coverage',wid)
        d=layers['works'][wid];sp=d.get('form_spans',d['verse_spans'])
        for s in sp:check(0<=s['start']<s['end']<=len(t) and t[s['start']:s['end']]==s['text'],'json_span_slice',wid)
        check(all(a['end']<=b['start'] for a,b in zip(sp,sp[1:])),'json_span_nonoverlap',wid)
        check(0<=d['opening_end']<=d['closing_start']<=len(t),'form_boundaries',wid)
        check(d['verse_spans']==[s for s in sp if s['genre']=='韵文'],'verse_subset',wid)
        actual=[(x['start_offset'],x['end_offset'],x['text'],x['genre'],x['form'],x['position']) for x in db.execute('select * from text_form_spans where work_id=? order by start_offset',(wid,))]
        check(actual==[(s['start'],s['end'],s['text'],s['genre'],s['form'],s['position']) for s in sp],'db_json_spans',wid)
        sc=scopes['works'][wid];row=db.execute('select * from analysis_scope_reviews where work_id=?',(wid,)).fetchone()
        check(row is not None and all(row[k]==sc.get(k) for k in ['source_sha256','narrative_start','anchor','status']) and row['scope_version']==scopes['version'],'db_json_scope',wid)
        for candidate in sc.get('candidates',[]):
            a=candidate['start'];check(t[a:a+len(candidate['anchor'])]==candidate['anchor'],'candidate_anchor',wid)
        try:
            _,_,ex=get_scope(root,wid,t,require_ready=False)
            check(True,'scope_loader',wid)
        except Exception as e:check(False,'scope_loader',wid,str(e));ex=[]
        actual=[(x['start_offset'],x['end_offset'],x['reason']) for x in db.execute('select * from analysis_exclusion_ranges where work_id=? order by start_offset',(wid,))]
        check(actual==[(x['start'],x['end'],x['reason']) for x in ex],'db_exclusions',wid)
        kept=''.join(x['text'] for x in db.execute('select * from analysis_segments where work_id=? order by start_offset',(wid,)))
        if sc['status']=='已复核':
            pieces=[];a=0
            for x in ex:pieces.append(t[a:x['start']]);a=x['end']
            pieces.append(t[a:]);check(kept==''.join(pieces),'analysis_view',wid)
        else:check(not kept,'pending_excluded',wid)
        f=db.execute('select * from work_form_features where work_id=?',(wid,)).fetchone()
        if d['full_genre_status']=='模型复核完成':
            count=lambda s:sum(unicodedata.category(ch)[0] in 'LN' for ch in s)
            total=count(t);v=sum(count(s['text']) for s in sp if s['genre']=='韵文')
            p=sum(count(s['text']) for s in sp if s['genre']=='散文' and s['form'] in ('骈偶','短联'))
            o=sum(count(s['text']) for s in sp if s['genre']=='韵文' and s['position']=='篇首')
            e=sum(count(s['text']) for s in sp if s['genre']=='韵文' and s['position']=='篇末')
            body=count(t[d['opening_end']:d['closing_start']]);bv=sum(count(s['text']) for s in sp if s['genre']=='韵文' and s['position']=='正文')
            expected=dict(total_chars=total,verse_chars=v,parallel_chars=p,opening_verse_chars=o,closing_verse_chars=e,body_chars=body,body_verse_chars=bv,verse_ratio=v/total,parallel_ratio=p/total,verse_plus_parallel_ratio=(v+p)/total,body_verse_ratio=bv/body if body else 0,boundary_verse_ratio=(o+e)/total)
            check(f is not None and all(abs(f[k]-value)<1e-12 for k,value in expected.items()) and f['layer_version']==layers['version'],'feature_recalculation',wid)
        else:check(f is None,'incomplete_form_no_features',wid)
    for table,filename in [('works','works.csv'),('text_form_spans','text_form_spans.csv'),('work_form_features','work_form_features.csv'),('analysis_scope_reviews','analysis_scope_reviews.csv'),('analysis_exclusions','analysis_exclusions.csv')]:
        with (root/filename).open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f);cols=reader.fieldnames;csvrows=list(reader)
        canonical=lambda row:tuple('' if row[k] is None else str(row[k]) for k in cols)
        dbrows=list(db.execute('select '+','.join(cols)+' from '+table))
        check(Counter(canonical(x) for x in csvrows)==Counter(canonical(x) for x in dbrows),'csv_'+table)
    with (root/'paper_ranges.csv').open(encoding='utf-8-sig',newline='') as f:
        paper=list(csv.DictReader(f))
    check(Counter(x['编号'] for x in paper)==Counter(works.keys()),'paper_works')
    for x in paper:
        wid=x['编号'];t=texts[wid];a,z=int(x['起']),int(x['止'])
        check(x['sha256']==works[wid]['sha256'] and x['来源']==works[wid]['text_file'] and x['篇名']==works[wid]['title'],'paper_source',wid)
        n=sum(c.isalnum() for c in t[a:z])
        check(0<=a<z<=len(t) and n==int(x['净字']),'paper_story',wid)
        v=sum(sum(c.isalnum() for c in t[max(a,l):min(z,r)]) for l,r in db.execute("select start_offset,end_offset from text_form_spans where work_id=? and genre='韵文'",(wid,)))
        check(n-v==int(x['散文']),'paper_prose',wid)
    report=dict(ok=not errors,works=len(works),groups=dict(Counter(w['research_group'] for w in works.values())),scope_status=dict(Counter(d['status'] for d in scopes['works'].values())),form_status=dict(Counter(d['full_genre_status'] for d in layers['works'].values())),checks=dict(counts),errors=errors)
    db.close();return report

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]/'corpus');ap.add_argument('--report',type=Path);args=ap.parse_args()
    report=validate(args.root)
    if args.report:args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2));raise SystemExit(0 if report['ok'] else 1)
