import { vi } from 'vitest';
import {fireEvent,render,screen} from '@testing-library/react';
import AgentRunsPanel from './AgentRunsPanel';
import {agentRunService} from '../services/apiService';
vi.mock('../services/apiService',()=>({agentRunService:{getAll:vi.fn()}}));const api=agentRunService as jest.Mocked<typeof agentRunService>;
const run:any={id:1,public_id:'r',agent_key:'monitor-1',config_version:2,status:'succeeded',trigger_type:'event',attempt_number:1,correlation_id:'incident-9',provider_code:'openai',model_code:'configured',input:{incident_id:9},context:{vehicle_id:3},output:{},input_tokens:10,output_tokens:20,cost_usd:.01,latency_ms:400,error_code:null,error_message:null,queued_at:'x',completed_at:'x',decision:{format_version:'v1',classification:'attention',confidence:.8,risk_level:'medium',risk_score:50,context_sha256:'context-hash',evidence_manifest_sha256:'manifest-hash',evidence_count:1,evidence:[{ordinal:0,source_code:'tracker',evidence_type:'position',evidence_ref:'position:1',summary:'Posição persistida.',observed_at:null,content_sha256:'evidence-hash'}],value:{summary:'Acompanhar incidente.',risk:{rationale:'Risco moderado.'},proposed_actions:[],human_review:{required:false,reason:'Sem ação externa.'}},authorization:{autonomy_level:'recommend',actions:[]}}};
beforeEach(()=>vi.clearAllMocks());
test('shows real empty ledger',async()=>{api.getAll.mockResolvedValue({data:{schema_version:'v1',count:0,runs:[]}} as any);render(<AgentRunsPanel/>);expect(await screen.findByText(/Nenhuma execução persistida/)).toBeInTheDocument()});
test('expands structured evidence, confidence, cost and context',async()=>{api.getAll.mockResolvedValue({data:{schema_version:'v1',count:1,runs:[run]}} as any);render(<AgentRunsPanel/>);fireEvent.click(await screen.findByText(/monitor-1/));expect(screen.getByText(/confiança 80.0%/)).toBeInTheDocument();expect(screen.getByText('Posição persistida.')).toBeInTheDocument();expect(screen.getByText(/US\$ 0.010000/)).toBeInTheDocument();expect(screen.queryByText(/cadeia de pensamento/i)).toBeInTheDocument()});

test('renders a persisted simulation receipt independently of the proposed action', async () => {
 const receipt = {action_index:0, action_type:'notify_operator', recorded_at:'2026-12-10T12:00:00'};
 api.getAll.mockResolvedValue({
  data:{schema_version:'v1',count:1,runs:[{...run,decision:{...run.decision,simulated_actions:[receipt]}}]},
 } as any);
 render(<AgentRunsPanel/>);
 fireEvent.click(await screen.findByText(/monitor-1/));
 expect(screen.getByRole('region',{name:'Recibos simulados'})).toHaveTextContent('notify_operator');
});


test('separa modelo configurado do modelo efetivo e mostra identificador da chamada', async () => {
 api.getAll.mockResolvedValue({data:{runs:[{...run,provider_code:'anthropic',model_code:'modelo-configurado',
  output:{decision_provider:'anthropic',resolved_model:'claude-sonnet-5-5',provider_request_id:'msg-validacao-real'}}]}} as any);
 render(<AgentRunsPanel/>);
 fireEvent.click(await screen.findByText(/monitor-1/));
 expect(screen.getByText('anthropic / modelo-configurado')).toBeInTheDocument();
 expect(screen.getByText('anthropic / claude-sonnet-5-5')).toBeInTheDocument();
 expect(screen.getByText('msg-validacao-real')).toBeInTheDocument();
});
