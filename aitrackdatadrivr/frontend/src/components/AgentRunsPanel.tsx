import React,{useEffect,useState} from 'react';
import { agentRunService } from '../services/apiService';
import type { AgentRun,AgentRunStatus } from '../types/agentRun';
import AsyncDataState from './AsyncDataState';

const statuses:Array<AgentRunStatus|''>=['','queued','running','succeeded','failed','timed_out','cancelled'];
const json=(value:unknown)=>JSON.stringify(value,null,2);

export default function AgentRunsPanel(){
 const [runs,setRuns]=useState<AgentRun[]>([]);const [loading,setLoading]=useState(true);const [error,setError]=useState('');const [status,setStatus]=useState<AgentRunStatus|''>('');const [agent,setAgent]=useState('');const [correlation,setCorrelation]=useState('');const [selected,setSelected]=useState<number|null>(null);
 const load=async()=>{setLoading(true);setError('');try{const response=await agentRunService.getAll({status,agent_key:agent||undefined,correlation_id:correlation||undefined,limit:100});setRuns(response.data.runs)}catch{setError('Não foi possível consultar o ledger de execuções.')}finally{setLoading(false)}};
 useEffect(()=>{let active=true;agentRunService.getAll({limit:100}).then(response=>{if(active)setRuns(response.data.runs)}).catch(()=>{if(active)setError('Não foi possível consultar o ledger de execuções.')}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[]);// filtros posteriores só consultam ao clicar
 return <div style={s.page}><header style={s.header}><div><h2>Execuções e decisões dos agentes</h2><p>Ledger persistido; exibe justificativas estruturadas, não cadeia de pensamento.</p></div><div style={s.filters}><label>Status<select value={status} onChange={e=>setStatus(e.target.value as AgentRunStatus|'')}>{statuses.map(v=><option key={v||'all'} value={v}>{v||'Todos'}</option>)}</select></label><label>Agente<input value={agent} onChange={e=>setAgent(e.target.value)} placeholder="monitor-1"/></label><label>Correlação<input value={correlation} onChange={e=>setCorrelation(e.target.value)}/></label><button onClick={load}>Aplicar filtros</button></div></header>
 {loading?<AsyncDataState variant="loading" message="Consultando ledger..."/>:error?<AsyncDataState variant="error" message={error} onRetry={load}/>:runs.length===0?<AsyncDataState variant="empty" message="Nenhuma execução persistida corresponde aos filtros."/>:<div style={s.list}>{runs.map(run=><article key={run.id} style={s.card}><button style={s.summary} aria-expanded={selected===run.id} onClick={()=>setSelected(selected===run.id?null:run.id)}><span><strong>{run.agent_key} · v{run.config_version}</strong><small>{run.trigger_type} · tentativa {run.attempt_number} · {run.correlation_id}</small></span><span><b>{run.status}</b><small>{run.latency_ms!=null?`${run.latency_ms} ms`:'duração pendente'} · {run.cost_usd!=null?`US$ ${Number(run.cost_usd).toFixed(6)}`:'custo não informado'}</small></span></button>{selected===run.id&&<RunDetail run={run}/>}</article>)}</div>}</div>
}

function RunDetail({run}:{run:AgentRun}) {
 const decision = run.decision;
 const reviewRequired = decision?.authorization?.human_review_required ?? decision?.value.human_review.required;
 return (
  <div style={s.detail}>
   <section>
    <h3>Execução</h3>
    <dl>
     <dt>Provedor/modelo configurados</dt><dd>{run.provider_code} / {run.model_code}</dd>
     <dt>Provedor e modelo que responderam</dt><dd>{typeof run.output?.decision_provider === 'string' && typeof run.output?.resolved_model === 'string'
       ? `${run.output.decision_provider} / ${run.output.resolved_model}` : 'Não informados nesta execução'}</dd>
     <dt>Identificador da chamada</dt><dd>{typeof run.output?.provider_request_id === 'string' ? run.output.provider_request_id : 'Não informado'}</dd>
     <dt>Tokens</dt><dd>{run.input_tokens??'—'} entrada / {run.output_tokens??'—'} saída</dd>
     <dt>Erro</dt><dd>{run.error_code ? `${run.error_code}: ${run.error_message||''}` : 'Nenhum'}</dd>
    </dl>
    {run.output?.fallback_used === true && <p>Revisão humana acionada pelo fallback.</p>}
    {run.status === 'cancelled' && <p>Análise cancelada antes de registrar uma ação.</p>}
    <details><summary>Entrada e contexto usados</summary><pre>{json({input:run.input,context:run.context})}</pre></details>
   </section>
   <section>
    <h3>Decisão estruturada</h3>
    {!decision ? <p>Nenhuma decisão persistida.</p> : <>
     <p><strong>{decision.classification}</strong> · confiança {decision.confidence!=null ? `${(decision.confidence*100).toFixed(1)}%` : '—'} · risco {decision.risk_level} ({decision.risk_score??'—'})</p>
     <p>{decision.value.summary}</p>
     <p><b>Fundamento do risco:</b> {decision.value.risk.rationale}</p>
     <p><b>Revisão humana:</b> {reviewRequired ? 'Obrigatória' : 'Não exigida'} — {decision.value.human_review.reason}</p>
     <h4>Evidências ({decision.evidence_count??decision.evidence.length})</h4>
     {decision.evidence.map(e => <div key={`${e.ordinal}-${e.content_sha256}`} style={s.evidence}>
      <b>{e.source_code} · {e.evidence_type}</b><span>{e.evidence_ref}</span><p>{e.summary}</p><code>{e.content_sha256}</code>
     </div>)}
     <h4>Ações propostas/autorizadas</h4>
     {decision.value.proposed_actions.length===0 ? <p>Nenhuma ação proposta.</p> :
      decision.value.proposed_actions.map((action,index) => <p key={index}>
       <b>{action.type}</b> ({action.priority}) — {action.rationale} · {decision.authorization?.actions[index]?.disposition||'sem autorização'}
      </p>)}
     {!!decision.simulated_actions?.length && <section aria-label="Recibos simulados">
      <h4>Recibos simulados</h4>
      {decision.simulated_actions.map(receipt => <p key={receipt.action_index}>
       {receipt.action_type} · {new Date(receipt.recorded_at).toLocaleString('pt-BR')}
      </p>)}
     </section>}
     <small>Contexto: {decision.context_sha256}<br/>Manifesto: {decision.evidence_manifest_sha256}</small>
    </>}
   </section>
  </div>
 );
}

const s:Record<string,React.CSSProperties>={page:{background:'#0f172a',color:'#e2e8f0',height:'100%',overflow:'auto',padding:20,width:'100%'},header:{display:'flex',justifyContent:'space-between',gap:20},filters:{display:'flex',alignItems:'end',gap:8,flexWrap:'wrap'},list:{display:'grid',gap:10},card:{background:'#1e293b',border:'1px solid #475569',borderRadius:8},summary:{background:'transparent',border:0,color:'inherit',cursor:'pointer',display:'flex',justifyContent:'space-between',padding:14,textAlign:'left',width:'100%'},detail:{borderTop:'1px solid #475569',display:'grid',gridTemplateColumns:'1fr 1fr',gap:16,padding:14},evidence:{background:'#111827',borderRadius:5,marginBottom:8,padding:9},};
