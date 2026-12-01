"""Supplier agent: eligibility, delivered costs, weighted rankings and draft scorecards."""
import math
from data_loader import policy


def run_supplier(data):
    p=policy(data); perf={(r['supplier_id'],r['item_id']):r for r in data['supplier_performance']}
    names={r['supplier_id']:r['supplier_name'] for r in data['suppliers']}
    scorecards=[]; recommendations=[]; exceptions=[]
    def flag(req,supplier,code,detail,severity='Warning'):
        exceptions.append(dict(agent='Sourcing',hotel_id='',item_id=req['item_id'],requirement_id=req['requirement_id'],supplier_id=supplier,severity=severity,code=code,detail=detail))
    def valid(x,lo,hi=None): return x is not None and x>=lo and (hi is None or x<=hi)
    for req in data['sourcing_requirements']:
        rid=req['requirement_id']; qty=req['required_units']; item=req['item_id']; rows=[]
        if not valid(qty,1) or not valid(req['min_on_time_rate'],0,1) or not valid(req['max_defect_rate'],0,1):
            flag(req,'','INVALID_REQUIREMENT','Missing or invalid tender quantity or eligibility thresholds.','Error'); continue
        for q in data['supplier_quotes']:
            if q['requirement_id']!=rid: continue
            s=q['supplier_id']; history=perf.get((s,item)); reasons=[]
            r=dict(requirement_id=rid,item_id=item,supplier_id=s,supplier_name=names[s],required_units=qty,quoted_unit_price=q['quoted_unit_price'],shipping_cost=q['shipping_cost'],minimum_order_units=q['minimum_order_units'],payment_days=q['payment_days'],delivered_cost=None,on_time_rate=None,defect_rate=None,eligible=False,reason='',cost_score=None,delivery_score=None,quality_score=None,minimum_quantity_score=None,payment_score=None,weighted_score=None,rank=None)
            commercial=valid(q['quoted_unit_price'],1e-12) and valid(q['shipping_cost'],0) and valid(q['minimum_order_units'],1) and valid(q['payment_days'],0)
            if not commercial: reasons.append('Missing or invalid quotation terms')
            else: r['delivered_cost']=qty*q['quoted_unit_price']+q['shipping_cost']
            history_ok=False
            if history:
                dc=history['deliveries_count']; od=history['on_time_deliveries']; ins=history['inspected_units']; defects=history['defective_units']; ot=history['on_time_rate']; dr=history['defect_rate']
                history_ok=valid(dc,1) and valid(ins,1) and valid(od,0,dc) and valid(defects,0,ins) and valid(ot,0,1) and valid(dr,0,1) and bool(history['period_start'] and history['period_end'] and history['period_start']<=history['period_end']<=p['as_of_date'].isoformat())
                if history_ok: history_ok=math.isclose(ot,od/dc,abs_tol=1e-8) and math.isclose(dr,defects/ins,abs_tol=1e-8)
                if history_ok: r.update(on_time_rate=ot,defect_rate=dr)
            if not history_ok: reasons.append('Missing or inconsistent performance records')
            if commercial and q['minimum_order_units']>qty: reasons.append('Minimum order exceeds tender quantity')
            if history_ok and ot<req['min_on_time_rate']: reasons.append('On-time delivery below threshold')
            if history_ok and dr>req['max_defect_rate']: reasons.append('Defect rate above threshold')
            r['eligible']=not reasons; r['reason']='; '.join(reasons) if reasons else 'Meets all eligibility requirements'
            if reasons: flag(req,s,'SUPPLIER_EXCLUDED',r['reason'],'Error' if not commercial or not history_ok else 'Warning')
            rows.append(r)
        eligible=[r for r in rows if r['eligible']]
        if not eligible:
            flag(req,'','NO_ELIGIBLE_SUPPLIER','No supplier qualifies; procurement must review or reopen sourcing.','Error')
            recommendations.append(dict(requirement_id=rid,item_id=item,top_suppliers='',top_score=None,approval_status='Blocked',reason='No eligible supplier.'))
        else:
            lowest=min(r['delivered_cost'] for r in eligible)
            for r in eligible:
                r.update(cost_score=100*lowest/r['delivered_cost'],delivery_score=100*r['on_time_rate'],quality_score=100*(1-r['defect_rate']),minimum_quantity_score=100*(1-r['minimum_order_units']/qty),payment_score=100*min(r['payment_days']/p['payment_cap_days'],1))
                r['weighted_score']=sum(r[k+'_score']*p[k+'_weight'] for k in ['cost','delivery','quality','minimum_quantity','payment'])
            eligible.sort(key=lambda r:(-r['weighted_score'],r['supplier_id']))
            for idx,r in enumerate(eligible):
                r['rank']=eligible[idx-1]['rank'] if idx and math.isclose(r['weighted_score'],eligible[idx-1]['weighted_score'],abs_tol=1e-10,rel_tol=0) else idx+1
            top=[r for r in eligible if r['rank']==1]; winner=top[0]; ids=', '.join(r['supplier_id'] for r in top)
            reason=f"Highest weighted score: {winner['weighted_score']:.2f}. Delivered cost ${winner['delivered_cost']:,.2f}; on-time {winner['on_time_rate']:.1%}; defects {winner['defect_rate']:.1%}; minimum {winner['minimum_order_units']:,}; Net {winner['payment_days']}."
            if len(top)>1: reason='Tied top scores; human selection required. '+reason
            elif len(eligible)>1:
                runner=eligible[1]; diff=winner['delivered_cost']-runner['delivered_cost']; margin=winner['weighted_score']-runner['weighted_score']
                reason+=f" Compared with {runner['supplier_id']}, delivered cost difference ${diff:+,.2f}; weighted advantage {margin:.2f} points."
                if margin<=1: flag(req,'','CLOSE_SCORES',f'Top two scores differ by {margin:.2f} points; review tradeoffs.')
            recommendations.append(dict(requirement_id=rid,item_id=item,top_suppliers=ids,top_score=winner['weighted_score'],approval_status='Pending',reason=reason))
        scorecards.extend(sorted(rows,key=lambda r:(r['rank'] is None,r['rank'] or 999,r['supplier_id'])))
    return dict(supplier_scorecards=scorecards,supplier_recommendations=recommendations,exceptions=exceptions)
