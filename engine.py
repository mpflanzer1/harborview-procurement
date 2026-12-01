"""Shared orchestration and local, per-run output/approval records."""
from datetime import datetime, timezone
from pathlib import Path
import csv, json, uuid, time, hashlib
from data_loader import ROOT, apply_scenario
from inventory_agent import run_inventory
from supplier_agent import run_supplier

OUTPUT=ROOT/'outputs'
APPROVAL_FIELDS=['run_id','scenario','timestamp_utc','agent','record_id','reviewer','decision','selected_supplier','approved_units','reason']

def write_csv(path,rows,fields=None):
    fields=fields or list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',newline='',encoding='utf-8') as f:
        if fields:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def run(base,scenario,source='Bundled Stage 3 data',persist=True):
    data=apply_scenario(base,scenario); start=time.perf_counter(); a=run_inventory(data); t1=time.perf_counter()-start; start=time.perf_counter(); b=run_supplier(data); t2=time.perf_counter()-start
    exceptions=a.pop('exceptions')+b.pop('exceptions'); run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8]
    result=dict(run_id=run_id,scenario=scenario,source=source,timestamp_utc=datetime.now(timezone.utc).isoformat(),inventory_runtime_seconds=t1,sourcing_runtime_seconds=t2,**a,**b,exceptions=exceptions,approvals=[],input_hash=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest())
    if persist:
        path=OUTPUT/run_id; path.mkdir(parents=True,exist_ok=False)
        (path/'input_snapshot.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
        for k,v in result.items():
            if isinstance(v,list): write_csv(path/f'{"approval_log" if k=="approvals" else k}.csv',v,APPROVAL_FIELDS if k=='approvals' else None)
        (path/'run_metadata.json').write_text(json.dumps({k:v for k,v in result.items() if not isinstance(v,list)},indent=2),encoding='utf-8')
    return result

def review(result,agent,record_id,reviewer,decision,reason='',supplier='',units=None,persist=True):
    if not reviewer.strip(): raise ValueError('Reviewer name is required.')
    if decision not in ('Approved','Rejected','Override'): raise ValueError('Invalid decision.')
    if decision!='Approved' and not reason.strip(): raise ValueError('Rejections and overrides require a reason.')
    if any(r['agent']==agent and r['record_id']==record_id for r in result['approvals']): raise ValueError('Already reviewed in this run. Run the agent again for a new decision.')
    if agent=='Inventory':
        r=next((x for x in result['draft_requisitions'] if x['requisition_id']==record_id),None)
        if not r: raise ValueError('No draft exists.')
        supplier=r['supplier_id'] if decision!='Rejected' else ''
        if decision=='Approved': units=r['order_units']
        elif decision=='Rejected': units=None
        else:
            if units is None or not isinstance(units,int) or units<r['minimum_order_units'] or units%r['pack_size_units']!=0: raise ValueError('Override quantity must meet supplier minimum and pack size.')
            if units==r['order_units']: raise ValueError('Use Approve for unchanged quantity.')
    elif agent=='Sourcing':
        r=next((x for x in result['supplier_recommendations'] if x['requirement_id']==record_id),None)
        if not r or r['approval_status']=='Blocked': raise ValueError('No eligible sourcing recommendation.')
        eligible={x['supplier_id'] for x in result['supplier_scorecards'] if x['requirement_id']==record_id and x['eligible']}
        top=set(r['top_suppliers'].split(', ')); units=None
        if decision=='Rejected': supplier=''
        elif supplier not in eligible: raise ValueError('Only eligible suppliers may be selected.')
        elif decision=='Approved' and supplier not in top: raise ValueError('Use Override for a lower-ranked eligible supplier.')
        elif decision=='Override' and supplier in top: raise ValueError('Use Approve for a top-ranked supplier.')
    else: raise ValueError('Unknown agent.')
    entry=dict(run_id=result['run_id'],scenario=result['scenario'],timestamp_utc=datetime.now(timezone.utc).isoformat(),agent=agent,record_id=record_id,reviewer=reviewer.strip(),decision=decision,selected_supplier=supplier,approved_units=units,reason=reason.strip())
    if persist:
        path=OUTPUT/result['run_id']/'approval_log.csv'
        with path.open('a',newline='',encoding='utf-8') as f: csv.DictWriter(f,fieldnames=APPROVAL_FIELDS).writerow(entry)
    result['approvals'].append(entry)
    return entry
