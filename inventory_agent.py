"""Transparent inventory agent: forecast, decide, automatically draft, flag exceptions."""
from datetime import timedelta
from math import ceil, isfinite
from collections import defaultdict
from data_loader import policy


def run_inventory(data):
    p=policy(data); snapshot=p['as_of_date']; extra=p['extra_coverage_days']; horizon=p['forecast_days']
    rooms={r['hotel_id']:r['rooms'] for r in data['hotels']}; items={r['item_id']:r for r in data['items']}
    usage={r['item_id']:r['units_per_occupied_room_night'] for r in data['usage_rates']}
    occ={(r['hotel_id'],r['date']):r['occupancy_rate'] for r in data['occupancy']}
    stock={(r['hotel_id'],r['item_id']):r for r in data['inventory'] if r['as_of_date']==snapshot.isoformat()}
    agreements={r['item_id']:r for r in data['approved_suppliers']}; pos=defaultdict(list)
    for r in data['purchase_orders']: pos[r['hotel_id'],r['item_id']].append(r)
    status=[]; requisitions=[]; exceptions=[]; projections=[]; receipts=[]
    def flag(h,i,code,detail,severity='Warning'):
        exceptions.append(dict(agent='Inventory',hotel_id=h,item_id=i,requirement_id='',supplier_id='',severity=severity,code=code,detail=detail))
    for h in rooms:
        for i in items:
            rec=stock.get((h,i)); a=agreements.get(i); u=usage.get(i); room=rooms[h]
            row=dict(hotel_id=h,item_id=i,on_hand_units=rec['on_hand_units'] if rec else None,safety_stock_units=rec['safety_stock_units'] if rec else None,supplier_id=a['supplier_id'] if a else None,status='Blocked',projected_at_lead=None,first_prearrival_shortage=None,first_projected_shortage=None,order_units=0,estimated_cost=0.0,detail='')
            def block(code,msg):
                row['detail']=msg; flag(h,i,code,msg,'Error'); status.append(row)
            if not rec or any(rec[k] is None or rec[k]<0 for k in ['on_hand_units','safety_stock_units']): block('INVALID_STOCK','Missing or invalid inventory / reserve at snapshot; correct data.'); continue
            if room is None or room<=0 or u is None or u<0: block('INVALID_DEMAND','Missing or invalid room capacity / usage rate.'); continue
            if not a or a['approval_status']!='approved': block('NO_APPROVED_SUPPLIER','No active approved supplier; procurement must intervene.'); continue
            if any(a[k] is None or a[k]<=0 for k in ['unit_price','lead_time_days','minimum_order_units','pack_size_units']): block('INVALID_AGREEMENT','Missing or invalid supplier price, lead time, minimum or pack.'); continue
            lead=a['lead_time_days']; target=lead+extra
            if target>horizon: block('FORECAST_TOO_SHORT',f'Need {target} forecast days but policy provides {horizon}.'); continue
            dates=[(snapshot+timedelta(days=d)).isoformat() for d in range(1,horizon+1)]
            relevant=dates[:target]; bad=[d for d in relevant if occ.get((h,d)) is None or not 0<=occ[h,d]<=1]
            if bad: block('INVALID_OCCUPANCY','Missing or invalid occupancy: '+', '.join(bad)); continue
            incoming=defaultdict(int); po_error=False
            for po in pos[h,i]:
                qty=po['outstanding_units']; ordered=po['ordered_units']; arrival=po['expected_arrival_date']; reason=''
                if po['status'] in ('received','cancelled'): reason=po['status']+' — excluded'
                elif po['status']=='delayed_unconfirmed' or (po['status']=='confirmed' and arrival and arrival<=snapshot.isoformat()):
                    reason='Unconfirmed or overdue — excluded'; flag(h,i,'UNCONFIRMED_RECEIPT',f"{po['po_id']}: {reason}; confirm arrival with supplier.")
                elif po['status']!='confirmed' or qty is None or ordered is None or not 0<=qty<=ordered or not arrival:
                    reason='Invalid receipt record — blocked'; po_error=True; flag(h,i,'INVALID_RECEIPT',f"{po['po_id']}: {reason}",'Error')
                else:
                    incoming[arrival]+=qty; reason='Included in target' if arrival in relevant else 'Outside target horizon'
                receipts.append(dict(hotel_id=h,item_id=i,po_id=po['po_id'],arrival_date=arrival,outstanding_units=qty,treatment=reason))
            if po_error: row['detail']='Invalid purchase-order data; correct before planning.'; status.append(row); continue
            demand=[room*occ[h,d]*u for d in relevant]; balance=float(rec['on_hand_units']); trail=[]
            for n,(d,need) in enumerate(zip(relevant,demand),1):
                balance+=incoming[d]-need; trail.append(balance)
                projections.append(dict(hotel_id=h,item_id=i,date=d,day=n,demand_units=need,confirmed_receipts=incoming[d],projected_ending_stock=balance,safety_stock=rec['safety_stock_units']))
            reserve=rec['safety_stock_units']; atlead=trail[lead-1]
            shortage=next((d for d,b in zip(relevant,trail) if b < -1e-8),None)
            urgent=next((d for d,b in zip(relevant[:lead-1],trail[:lead-1]) if b < -1e-8),None)
            row.update(projected_at_lead=atlead,first_prearrival_shortage=urgent,first_projected_shortage=shortage)
            if urgent: flag(h,i,'URGENT_STOCKOUT',f'Unmet demand before normal arrival on {urgent}; consider expedited delivery or transfer.','Urgent')
            trigger=atlead<=reserve+1e-8
            raw=max(0,sum(demand)+reserve-rec['on_hand_units']-sum(incoming[d] for d in relevant))
            # Requisition only if Stage 3 lead-time threshold triggers and target is positive.
            if trigger and raw>1e-8:
                final=ceil((max(raw,a['minimum_order_units'])-1e-9)/a['pack_size_units'])*a['pack_size_units']
                cost=round(final*a['unit_price'],2)
                req=dict(requisition_id=f'PR-{h.replace(" ","")}-{i}',hotel_id=h,item_id=i,supplier_id=a['supplier_id'],snapshot_date=snapshot.isoformat(),normal_arrival_date=dates[lead-1],on_hand_units=rec['on_hand_units'],safety_stock_units=reserve,lead_time_days=lead,lead_time_demand=sum(demand[:lead]),target_demand=sum(demand),target_confirmed_receipts=sum(incoming[d] for d in relevant),projected_at_lead=atlead,raw_order_units=raw,minimum_order_units=a['minimum_order_units'],pack_size_units=a['pack_size_units'],rounding_adjustment_units=final-raw,order_units=final,unit_price=a['unit_price'],estimated_cost=cost,urgent=bool(urgent),approval_status='Pending',reason='Projected lead-time inventory at or below reserve; target includes lead time plus coverage and confirmed receipts.')
                requisitions.append(req); row.update(status='Urgent requisition' if urgent else 'Requisition',order_units=final,estimated_cost=cost,detail=req['reason'])
            elif trigger or urgent:
                row.update(status='Review required',detail='Urgent shortage or reserve threshold, but no positive eligible draft under policy.'); flag(h,i,'RESERVE_REVIEW',row['detail'])
            else: row.update(status='Monitor',detail='Projected lead-time inventory above reserve; continue monitoring.')
            status.append(row)
    return dict(inventory_status=status,draft_requisitions=requisitions,inventory_projection=projections,receipt_audit=receipts,exceptions=exceptions)
