"""Harborview shared procurement dashboard. Run: python -m streamlit run app.py"""
import io, json, zipfile
import pandas as pd
import streamlit as st
from data_loader import baseline, uploaded, validate_structure, apply_scenario, ROOT, policy
from engine import run, review, OUTPUT

st.set_page_config(page_title='Harborview | Procurement Intelligence',page_icon='🏨',layout='wide')
st.markdown('''<style>
.block-container{padding-top:2rem;max-width:1350px} [data-testid="stMetric"]{background:#fff;border:1px solid #dce5eb;padding:16px;border-radius:10px} [data-testid="stMetricLabel"]{color:#526b7e} [data-testid="stSidebar"]{background:#e9eff4} h1,h2,h3{letter-spacing:-.035em} .brand{background:#122d43;color:white;padding:18px 24px;border-radius:12px;margin-bottom:18px}.brand small{letter-spacing:.18em;color:#9bd4d7}.brand h2{margin:5px 0;color:white}.brand p{margin:0;color:#d5e1e9;font-size:.9rem}
</style>''',unsafe_allow_html=True)
if 'base_data' not in st.session_state:
    st.session_state.base_data=baseline(); st.session_state.source='Bundled Stage 3 data'; st.session_state.result=None; st.session_state.notice=''; st.session_state.source_version=0
ss=st.session_state

def table(rows,columns=None):
    if not rows: st.info('No records to display.'); return
    df=pd.DataFrame(rows)
    if columns: df=df[[x for x in columns if x in df.columns]]
    formats={c:st.column_config.NumberColumn(format="%.4f" if c in ("on_time_rate","defect_rate","occupancy_rate") else "%.2f") for c in df.select_dtypes(include="float").columns}
    st.dataframe(df,hide_index=True,use_container_width=True,column_config=formats)

def csv_download(label,rows,name,key):
    st.download_button(label,pd.DataFrame(rows).to_csv(index=False).encode(),file_name=name,mime='text/csv',key=key)

def zip_download(result):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for f in (OUTPUT/result['run_id']).iterdir():
            if f.is_file(): z.write(f,f.name)
    return b.getvalue()

def mark_source(data,source):
    ss.base_data=data; ss.source=source; ss.result=None; ss.source_version+=1

def run_agents(scenario):
    try:
        with st.spinner('Validating inputs and running both agents…'):
            ss.result=run(ss.base_data,scenario,ss.source)
        ss.notice=f'Both agents completed {scenario}. Outputs saved for run {ss.result["run_id"]}.'
    except Exception as exc: st.error(f'Run failed: {exc}')

def review_status(result,agent,record):
    return next((r['decision'] for r in result['approvals'] if r['agent']==agent and r['record_id']==record),'Pending')

with st.sidebar:
    st.markdown('### HARBORVIEW\nProcurement intelligence')
    page=st.radio('WORKSPACE',['Overview','Inventory & replenishment','Supplier evaluation','Activity & approvals','Data & scenarios'],label_visibility='collapsed')
    st.divider(); st.caption('ACTIVE DATA SOURCE'); st.write(ss.source)
    scenarios={x['scenario_id']:x for x in ss.base_data['scenarios']}
    scenario=st.selectbox('Operating scenario',list(scenarios),format_func=lambda s:f'{s} · {scenarios[s]["scenario_name"]}',key=f'scenario_{ss.source_version}')
    st.button('Run both agents',type='primary',use_container_width=True,on_click=run_agents,args=(scenario,))
    if ss.result:
        st.caption(f'Last completed: {ss.result["scenario"]}'); st.caption(f'Run ID: {ss.result["run_id"]}')
        if ss.result['scenario']!=scenario: st.warning('Selected scenario differs from displayed results. Run again to refresh.')
    st.divider(); st.caption('SIMULATION ONLY · No orders or contracts are transmitted. Human approval is mandatory.')

st.markdown('<div class="brand"><small>HARBORVIEW HOTELS / MGT145</small><h2>Procurement Intelligence</h2><p>Inventory planning · Supplier evaluation · Human oversight</p></div>',unsafe_allow_html=True)
if ss.notice: st.success(ss.notice); ss.notice=''
r=ss.result
if page=='Data & scenarios':
    st.title('Data & scenarios'); st.write('Upload your existing Stage 3 workbook or ZIP package, or replace one or more named CSV tables. No code changes required.')
    files=st.file_uploader('Upload data',type=['xlsx','zip','csv'],accept_multiple_files=True,help='One complete XLSX/ZIP, or individual CSV files with their original names. Total limit 25 MB.')
    c1,c2=st.columns(2)
    if c1.button('Load & validate uploaded data',type='primary',disabled=not files):
        try:
            data,source=uploaded([(f.name,f.getvalue()) for f in files]); mark_source(data,source); ss.notice='Data loaded successfully. Select a scenario and run both agents.'; st.rerun()
        except Exception as e: st.error(f'Upload not activated: {e}')
    if c2.button('Reset to bundled Stage 3 data'):
        mark_source(baseline(),'Bundled Stage 3 data'); ss.notice='Original Stage 3 data restored.'; st.rerun()
    st.info('A complete workbook/ZIP replaces all input tables. Individual CSV uploads replace named tables against the original bundled baseline, not the previous upload. Failed uploads leave the active source unchanged. Blank values remain missing.')
    st.subheader('Active input tables')
    table([{'dataset':k,'records':len(v)} for k,v in ss.base_data.items()]); name=st.selectbox('Inspect dataset',list(ss.base_data))
    table(ss.base_data[name]); csv_download('Download selected input CSV',ss.base_data[name],name+'.csv','input_download')
    st.subheader('Scenario library'); table(ss.base_data['scenarios'])
    st.caption('Expected behavior below is a design target, not an observed result.')
    st.write(scenarios[scenario]['expected_behavior'])
    with st.expander('Preview effective data after applying selected scenario'):
        try: table(apply_scenario(ss.base_data,scenario)[name])
        except Exception as e: st.error(str(e))
    st.subheader('Data dictionary'); st.dataframe(pd.read_csv(ROOT/'data_dictionary.csv'),hide_index=True,use_container_width=True)
    st.stop()

if not r:
    st.title(page); st.info('Select an operating scenario in the sidebar and click Run both agents. Bundled Stage 3 data are ready to use. To upload or change data, open Data & scenarios.')
    st.subheader('Current inputs'); c=st.columns(4)
    for col,label,value in zip(c,['Hotels','Inventory records','Occupancy forecasts','Supplier quotations'],[len(ss.base_data[k]) for k in ['hotels','inventory','occupancy','supplier_quotes']]): col.metric(label,value)
    st.stop()

st.caption(f'Completed scenario: {r["scenario"]} | {r["source"]} | Run {r["run_id"]}')
if page=='Overview':
    st.title('Operations overview')
    c=st.columns(4); vals=[len(r['draft_requisitions']),sum(x['severity']=='Urgent' for x in r['exceptions']),sum(x['approval_status']=='Pending' for x in r['supplier_recommendations']),len(r['approvals'])]
    for col,label,value in zip(c,['Draft requisitions','Urgent stockout flags','Sourcing recommendations','Human decisions'],vals): col.metric(label,value)
    c=st.columns(3); c[0].metric('Draft purchasing value',f"${sum(x['estimated_cost'] for x in r['draft_requisitions']):,.2f}"); c[1].metric('Inventory agent compute time',f"{r['inventory_runtime_seconds']*1000:.1f} ms"); c[2].metric('Sourcing agent compute time',f"{r['sourcing_runtime_seconds']*1000:.1f} ms")
    st.caption('Compute times exclude human review and manual-process time. Draft value is not actual spend or savings.')
    left,right=st.columns(2)
    with left:
        st.subheader('Inventory decisions'); df=pd.DataFrame(r['inventory_status']);
        if not df.empty: st.bar_chart(df['status'].value_counts())
    with right:
        st.subheader('Exceptions by severity'); df=pd.DataFrame(r['exceptions']);
        if not df.empty: st.bar_chart(df['severity'].value_counts())
        else: st.success('No exceptions.')
    st.subheader('Attention required'); table([x for x in r['exceptions'] if x['severity'] in ('Urgent','Error')]); st.subheader('Sourcing recommendations'); table(r['supplier_recommendations'])
    st.download_button('Export complete run package',zip_download(r),'Harborview_'+r['run_id']+'.zip','application/zip')

elif page=='Inventory & replenishment':
    st.title('Inventory & replenishment'); st.write('Agent 1 · Calculates demand, projects stock, detects exceptions and automatically creates draft requisitions.')
    status=r['inventory_status']; c=st.columns(2); hotels=sorted({x['hotel_id'] for x in status}); items=sorted({x['item_id'] for x in status})
    hotel=c[0].selectbox('Hotel',['All hotels']+hotels); item=c[1].selectbox('Product',['All products']+items)
    filtered=[x for x in status if (hotel=='All hotels' or x['hotel_id']==hotel) and (item=='All products' or x['item_id']==item)]
    table(filtered); csv_download('Export inventory status',filtered,'inventory_status.csv','inventory_download')
    st.subheader('Inventory forecast detail')
    if not filtered: st.info('No matching inventory records.')
    else:
        focus=st.selectbox('Inspect hotel / item',[(x['hotel_id'],x['item_id']) for x in filtered],format_func=lambda x:' · '.join(x)); rec=next(x for x in filtered if (x['hotel_id'],x['item_id'])==focus)
        st.write(rec['detail']); proj=[x for x in r['inventory_projection'] if (x['hotel_id'],x['item_id'])==focus]
        if proj:
            df=pd.DataFrame(proj); st.line_chart(df.set_index('date')[['projected_ending_stock','safety_stock']]); st.caption('Forecast excludes the proposed replenishment. Negative projected balances indicate unmet demand; existing confirmed deliveries arrive before daily consumption.')
            with st.expander('Daily demand and incoming receipts'): table(proj)
        with st.expander('Receipt audit'): table([x for x in r['receipt_audit'] if (x['hotel_id'],x['item_id'])==focus])
        if rec['first_prearrival_shortage']: st.error('Urgent: shortage before normal delivery on '+rec['first_prearrival_shortage'])
    st.subheader('Automatically generated draft requisitions'); drafts=[dict(x,approval_status=review_status(r,'Inventory',x['requisition_id'])) for x in r['draft_requisitions'] if (hotel=='All hotels' or x['hotel_id']==hotel) and (item=='All products' or x['item_id']==item)]
    table(drafts,['requisition_id','hotel_id','item_id','supplier_id','order_units','estimated_cost','urgent','approval_status']); csv_download('Export requisitions',drafts,'draft_requisitions.csv','draft_download')
    if drafts:
        rid=st.selectbox('Review requisition',[x['requisition_id'] for x in drafts]); d=next(x for x in drafts if x['requisition_id']==rid)
        c=st.columns(4); c[0].metric('Raw target',f"{d['raw_order_units']:,.2f}"); c[1].metric('Final order',f"{d['order_units']:,}"); c[2].metric('Estimated cost',f"${d['estimated_cost']:,.2f}"); c[3].metric('Lead-time stock',f"{d['projected_at_lead']:,.1f}")
        st.write(f"Target demand {d['target_demand']:,.2f} + reserve {d['safety_stock_units']} − stock {d['on_hand_units']} − confirmed receipts {d['target_confirmed_receipts']} = raw target {d['raw_order_units']:,.2f}. Minimum {d['minimum_order_units']}; pack size {d['pack_size_units']}; normal arrival {d['normal_arrival_date']}.")
        if d['approval_status']!='Pending': st.success('Recorded review: '+d['approval_status'])
        else:
            with st.form('inventory_review_'+r['run_id']+'_'+rid):
                reviewer=st.text_input('Reviewer name'); decision=st.selectbox('Decision',['Approved','Rejected','Override']); qty=st.number_input('Override quantity (only used for Override)',min_value=0,value=int(d['order_units']),step=int(d['pack_size_units'])); reason=st.text_area('Reason (required for rejection or override)'); submitted=st.form_submit_button('Record simulated decision',type='primary')
            if submitted:
                try: review(r,'Inventory',rid,reviewer,decision,reason,units=int(qty)); ss.notice='Requisition decision recorded. No actual order placed.'; st.rerun()
                except Exception as e: st.error(str(e))
    st.subheader('Inventory exceptions'); table([x for x in r['exceptions'] if x['agent']=='Inventory' and (hotel=='All hotels' or x['hotel_id']==hotel) and (item=='All products' or x['item_id']==item)])

elif page=='Supplier evaluation':
    st.title('Supplier evaluation'); st.write('Agent 2 · Screens suppliers, calculates delivered cost and ranks eligible bids using weighted procurement criteria.')
    recs=r['supplier_recommendations']; table([dict(x,approval_status=review_status(r,'Sourcing',x['requirement_id']) if x['approval_status']!='Blocked' else 'Blocked') for x in recs]);
    if recs:
        rid=st.selectbox('Sourcing requirement',[x['requirement_id'] for x in recs],format_func=lambda x:x+' · '+next(y['item_id'] for y in recs if y['requirement_id']==x)); rec=next(x for x in recs if x['requirement_id']==rid); scores=[x for x in r['supplier_scorecards'] if x['requirement_id']==rid]; eligible=[x for x in scores if x['eligible']]
        st.subheader('Supplier comparison'); table(scores,['supplier_id','supplier_name','delivered_cost','on_time_rate','defect_rate','minimum_order_units','payment_days','eligible','weighted_score','rank','reason']); st.caption('Rates shown as decimal fractions (0.96 = 96%). Ranking uses full precision.')
        if eligible:
            st.bar_chart(pd.DataFrame(eligible).set_index('supplier_id')['weighted_score']); st.success('Recommended supplier(s): '+rec['top_suppliers']); st.write(rec['reason'])
            with st.expander('Score components and weights'):
                p=policy(apply_scenario(ss.base_data,r['scenario'])); table([{'criterion':k.replace('_',' '),'weight':p[k+'_weight']} for k in ['cost','delivery','quality','minimum_quantity','payment']]); table(eligible,['supplier_id','cost_score','delivery_score','quality_score','minimum_quantity_score','payment_score','weighted_score'])
            state=review_status(r,'Sourcing',rid)
            if state!='Pending': st.success('Recorded review: '+state)
            else:
                with st.form('supplier_review_'+r['run_id']+'_'+rid):
                    reviewer=st.text_input('Reviewer name'); decision=st.selectbox('Decision',['Approved','Rejected','Override']); supplier=st.selectbox('Selected eligible supplier',[x['supplier_id'] for x in eligible]); reason=st.text_area('Reason (required for rejection or override)'); submitted=st.form_submit_button('Record simulated supplier decision',type='primary')
                if submitted:
                    try: review(r,'Sourcing',rid,reviewer,decision,reason,supplier=supplier); ss.notice='Supplier decision recorded. Approved supplier agreements remain unchanged.'; st.rerun()
                    except Exception as e: st.error(str(e))
        else: st.error('No eligible supplier. Human intervention required; no selection can be approved.')
        csv_download('Export full supplier scorecards',r['supplier_scorecards'],'supplier_scorecards.csv','score_download')
    st.subheader('Sourcing exceptions'); table([x for x in r['exceptions'] if x['agent']=='Sourcing'])

elif page=='Activity & approvals':
    st.title('Activity & approvals'); st.write('The approval log records simulated human decisions, not executed purchases. Drafts and original agent scores remain intact.')
    st.subheader('Human review history — current run'); table(r['approvals']); csv_download('Export approval log',r['approvals'],'approval_log.csv','approvals_download')
    st.subheader('Exception log — current run'); table(r['exceptions']); csv_download('Export exceptions',r['exceptions'],'exception_log.csv','exception_download')
    st.download_button('Export complete run (inputs, outputs, audit)',zip_download(r),'Harborview_'+r['run_id']+'.zip','application/zip')
    st.subheader('Saved local runs'); history=[]
    for path in sorted(OUTPUT.glob('*/run_metadata.json'),reverse=True):
        try: history.append(json.loads(path.read_text(encoding='utf-8')))
        except (OSError,ValueError): continue
    table(history,['run_id','scenario','source','timestamp_utc','inventory_runtime_seconds','sourcing_runtime_seconds'])
    if history:
        old=st.selectbox('Download archived run',[x['run_id'] for x in history]); st.download_button('Download selected archive',zip_download({'run_id':old}),'Harborview_'+old+'.zip','application/zip',key='archive_download')
