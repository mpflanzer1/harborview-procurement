"""Read Stage 3 datasets from CSV, ZIP or Excel and apply one isolated scenario."""
import csv, io, json, math, zipfile
from pathlib import Path, PurePosixPath
from datetime import date, datetime
from copy import deepcopy
import pandas as pd
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parent
DICT=list(csv.DictReader((ROOT/'data_dictionary.csv').open(encoding='utf-8')))
SCHEMA={}
for r in DICT: SCHEMA.setdefault(r['dataset'],{})[r['field']]=r['type']
KEYS={'hotels':['hotel_id'],'items':['item_id'],'usage_rates':['item_id'],'occupancy':['hotel_id','date'],'inventory':['hotel_id','item_id','as_of_date'],'suppliers':['supplier_id'],'approved_suppliers':['item_id'],'purchase_orders':['po_id'],'sourcing_requirements':['requirement_id'],'supplier_quotes':['quote_id'],'supplier_performance':['supplier_id','item_id'],'policy':['parameter'],'scenarios':['scenario_id'],'scenario_overrides':['scenario_id','dataset','row_key_json','field']}
SHEETS={k:k.replace('_',' ') for k in SCHEMA}; SHEETS['scenario_overrides']='scenario changes'
SHEETS={v:k for k,v in SHEETS.items()}
LIMIT=25*1024*1024

def clean(v, typ):
    if v is None or (isinstance(v,str) and not v.strip()): return None
    if typ=='date':
        if isinstance(v,datetime): return v.date().isoformat()
        if isinstance(v,date): return v.isoformat()
        return date.fromisoformat(str(v).strip()).isoformat()
    if typ in ('decimal','integer'):
        if isinstance(v,bool): raise ValueError('boolean is not numeric')
        n=float(v)
        if not math.isfinite(n): raise ValueError('non-finite number')
        if typ=='integer':
            if not n.is_integer(): raise ValueError('whole number required')
            return int(n)
        return n
    if typ.startswith('JSON'):
        return str(v) # JSON null is a literal string here
    return str(v).strip()

def normalize(name, rows, columns):
    required=SCHEMA[name]; missing=set(required)-set(columns)
    if missing: raise ValueError(f'{name}: missing columns {sorted(missing)}')
    out=[]
    for i,row in enumerate(rows,1):
        result={}
        for field,typ in required.items():
            try: result[field]=clean(row.get(field),typ)
            except Exception as e: raise ValueError(f'{name}, record {i}, {field}: {e}') from e
        out.append(result)
    return out

def read_csv(name,blob):
    r=csv.DictReader(io.StringIO(blob.decode('utf-8-sig')))
    if not r.fieldnames: raise ValueError(f'{name}: missing CSV header')
    if len(set(r.fieldnames))!=len(r.fieldnames): raise ValueError(f'{name}: duplicate headers')
    rows=list(r)
    if any(None in row for row in rows): raise ValueError(f'{name}: extra CSV values')
    return normalize(name,rows,r.fieldnames)

def baseline():
    return {k:read_csv(k,(ROOT/'data'/f'{k}.csv').read_bytes()) for k in SCHEMA}

def from_excel(blob):
    # Read formulas separately, so edited workbook rates can be recomputed without Excel's cache.
    workbook=load_workbook(io.BytesIO(blob),read_only=True,data_only=False)
    found={}
    for sheet in workbook:
        name=SHEETS.get(sheet.title.lower(),sheet.title.lower())
        if name not in SCHEMA: continue
        rows=iter(sheet.values); fields=None; records=[]
        for row in rows:
            if fields is None:
                vals=[str(x).strip() if x is not None else '' for x in row]
                if set(SCHEMA[name]).issubset(vals): fields=vals
                continue
            record={f:row[i] for i,f in enumerate(fields) if f in SCHEMA[name] and i<len(row)}
            if not any(v is not None for v in record.values()): continue
            if name=='supplier_performance':
                for rate,num,den in [('on_time_rate','on_time_deliveries','deliveries_count'),('defect_rate','defective_units','inspected_units')]:
                    if isinstance(record.get(rate),str) and record[rate].startswith('='):
                        try: record[rate]=float(record[num])/float(record[den])
                        except (TypeError,ValueError,ZeroDivisionError): record[rate]=None
            records.append(record)
        if fields is None: raise ValueError(f'{sheet.title}: no recognizable header')
        if name in found: raise ValueError(f'Duplicate worksheet for {name}')
        found[name]=normalize(name,records,fields)
    workbook.close()
    return found

def from_zip(blob):
    found={}
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if sum(i.file_size for i in z.infolist())>LIMIT: raise ValueError('Expanded ZIP is too large (25 MB limit).')
        for i in z.infolist():
            p=PurePosixPath(i.filename); name=p.stem.lower()
            if p.suffix.lower()=='.csv' and name in SCHEMA:
                if name in found: raise ValueError(f'Duplicate dataset in ZIP: {name}')
                found[name]=read_csv(name,z.read(i))
    return found

def uploaded(files):
    """Complete workbook/ZIP or selected CSV replacements on a fresh bundled baseline."""
    files=list(files)
    if not files: raise ValueError('Choose at least one file.')
    if sum(len(blob) for _,blob in files)>LIMIT: raise ValueError('Upload exceeds 25 MB.')
    if len(files)==1 and files[0][0].lower().endswith(('.xlsx','.zip')):
        name,blob=files[0]
        # Also bound decompressed Excel workbook size.
        if name.lower().endswith('.xlsx'):
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                if sum(i.file_size for i in z.infolist())>LIMIT: raise ValueError('Expanded workbook exceeds 25 MB.')
            data=from_excel(blob)
        else: data=from_zip(blob)
        missing=set(SCHEMA)-set(data)
        if missing: raise ValueError(f'Complete package missing: {sorted(missing)}. For partial changes upload CSV files instead.')
        source=f'Uploaded package: {name}'
    else:
        data=baseline(); replaced=set()
        for name,blob in files:
            key=Path(name).stem.lower()
            if not name.lower().endswith('.csv') or key not in SCHEMA: raise ValueError(f'Unrecognized dataset: {name}. Upload named Stage 3 CSVs, or one Excel/ZIP package.')
            if key in replaced: raise ValueError(f'Duplicate uploaded dataset: {key}')
            data[key]=read_csv(key,blob); replaced.add(key)
        source='Bundled base + CSV replacements: '+', '.join(sorted(replaced))
    validate_structure(data)
    return data,source

def validate_structure(data):
    for name,keys in KEYS.items():
        if name not in data: raise ValueError(f'Missing dataset: {name}')
        seen=set()
        for row in data[name]:
            key=tuple(row[k] for k in keys)
            if None in key: raise ValueError(f'{name}: missing primary key {key}')
            if key in seen: raise ValueError(f'{name}: duplicate key {key}')
            seen.add(key)
    # Unknown identifiers should never be silently ignored.
    for table,field,master in [
        ('inventory','hotel_id','hotels'),('occupancy','hotel_id','hotels'),('purchase_orders','hotel_id','hotels'),
        *[(t,'item_id','items') for t in ['inventory','usage_rates','approved_suppliers','purchase_orders','sourcing_requirements','supplier_performance']],
        *[(t,'supplier_id','suppliers') for t in ['approved_suppliers','purchase_orders','supplier_quotes','supplier_performance']],
        ('supplier_quotes','requirement_id','sourcing_requirements'),('scenario_overrides','scenario_id','scenarios')]:
        allowed={r[field] for r in data[master]}
        for r in data[table]:
            if r[field] not in allowed: raise ValueError(f'{table}: unknown {field} {r[field]}')
    pairs=[(r['requirement_id'],r['supplier_id']) for r in data['supplier_quotes']]
    if len(pairs)!=len(set(pairs)): raise ValueError('Duplicate supplier quotation for a requirement.')
    if 'BASE' not in {r['scenario_id'] for r in data['scenarios']}: raise ValueError('BASE scenario missing.')
    policy(data)

def policy(data):
    p={r['parameter']:r['value'] for r in data['policy']}
    p['as_of_date']=date.fromisoformat(p['as_of_date'])
    for k in ['forecast_days','extra_coverage_days','payment_cap_days']:
        p[k]=clean(p[k],'integer')
        if p[k] is None or p[k]<0 or (k!='extra_coverage_days' and p[k]==0): raise ValueError(f'Invalid policy {k}')
    for k in ['cost_weight','delivery_weight','quality_weight','minimum_quantity_weight','payment_weight']:
        p[k]=clean(p[k],'decimal')
        if p[k] is None or not 0<=p[k]<=1: raise ValueError(f'Invalid policy {k}')
    if not math.isclose(sum(v for k,v in p.items() if k.endswith('_weight')),1,abs_tol=1e-9): raise ValueError('Supplier weights must total 100%.')
    if str(p['approval_required']).lower()!='true': raise ValueError('Human approval is mandatory.')
    return p

def apply_scenario(base,scenario):
    data=deepcopy(base)
    if scenario not in {r['scenario_id'] for r in data['scenarios']}: raise ValueError('Unknown scenario')
    if scenario!='BASE':
        for r in data['scenario_overrides']:
            if r['scenario_id']!=scenario: continue
            name=r['dataset']; field=r['field']; key=json.loads(r['row_key_json'])
            if name not in SCHEMA or name in ('scenarios','scenario_overrides') or field not in SCHEMA[name] or not isinstance(key,dict) or not key: raise ValueError('Invalid scenario override')
            hits=[row for row in data[name] if all(k in row and row[k]==clean(v,SCHEMA[name][k]) for k,v in key.items())]
            if len(hits)!=1: raise ValueError(f'{scenario}: expected one match in {name}: {key}, found {len(hits)}')
            hits[0][field]=clean(json.loads(r['replacement_json']),SCHEMA[name][field])
    validate_structure(data)
    return data
