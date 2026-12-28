import { vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import AgentConfigurationPanel from './AgentConfigurationPanel';
import { agentConfigurationService, monitorService } from '../services/apiService';

vi.mock('../services/apiService',()=>({agentConfigurationService:{getAgents:vi.fn(),getConfigurations:vi.fn(),getTools:vi.fn(),create:vi.fn(),addTool:vi.fn(),addAutonomy:vi.fn(),activate:vi.fn()},monitorService:{getById:vi.fn(),getVehicles:vi.fn()}}));
const api=agentConfigurationService as jest.Mocked<typeof agentConfigurationService>;

beforeEach(()=>{vi.resetAllMocks();(monitorService.getById as any).mockResolvedValue({data:{id:1,nome:"Frota de entregas",ativo:true}}); (monitorService.getVehicles as any).mockResolvedValue({data:[{id:1,device_id:"TRACKER-1",placa:"ABC1D23",tipo_veiculo:"tracker"},{id:2,device_id:"APP-12",nome_motorista:"Motorista de teste",tipo_veiculo:"dirijabem"}]});api.getAgents.mockResolvedValue({data:{schema_version:'x',count:1,agents:[{id:1,agent_key:'monitor-1',display_name:'Segurança',monitor_id:1,lifecycle_status:'active',version_count:0,active_config_id:null}]}} as any);api.getConfigurations.mockResolvedValue({data:{schema_version:'x',count:0,configurations:[]}} as any);api.getTools.mockResolvedValue({data:{schema_version:'x',tools:['vehicle.get','position.latest']}} as any)});

test('shows persisted empty state and versioned form without model defaults',async()=>{render(<AgentConfigurationPanel/>);expect(await screen.findByText('Nenhuma configuração foi criada.')).toBeInTheDocument();expect(screen.getByLabelText('Provedor')).toHaveValue('');expect(screen.getByText(/Nenhum modelo é chamado/)).toBeInTheDocument()});

test('creates draft, policies and does not activate implicitly',async()=>{api.create.mockResolvedValue({data:{id:7,version_number:1}} as any);api.addTool.mockResolvedValue({data:{id:1}} as any);api.addAutonomy.mockResolvedValue({data:{id:2}} as any);render(<AgentConfigurationPanel/>);await screen.findByText('Configurar agente de IA');fireEvent.change(screen.getByLabelText('Objetivo'),{target:{value:'Proteger veículos monitorados'}});fireEvent.change(screen.getByLabelText('Instruções'),{target:{value:'Analise somente evidências persistidas e verificáveis.'}});fireEvent.change(screen.getByLabelText('Provedor'),{target:{value:'openai'}});fireEvent.change(screen.getByLabelText('Modelo'),{target:{value:'modelo-configurado'}});fireEvent.change(screen.getByLabelText('Operador'),{target:{value:'tester'}});fireEvent.change(screen.getByLabelText('Motivo da mudança'),{target:{value:'Nova versão segura'}});fireEvent.click(screen.getByRole('checkbox',{name:/Cadastro do veículo/}));fireEvent.click(screen.getByRole('button',{name:'Salvar rascunho'}));await waitFor(()=>expect(api.addAutonomy).toHaveBeenCalled());expect(api.addTool).toHaveBeenCalled();expect(api.activate).not.toHaveBeenCalled()});

test('fills rules-v1 when choosing local simulation', async () => {
  render(<AgentConfigurationPanel/>);
  fireEvent.change(await screen.findByLabelText('Provedor'), {target:{value:'simulation-rules'}});
  expect(screen.getByLabelText('Modelo')).toHaveValue('rules-v1');
  expect(screen.getByLabelText('Modelo')).toHaveAttribute('readonly');
});


test('mostra alvos das duas fontes e traduz consultas sem expor nomes internos', async () => {
  render(<AgentConfigurationPanel />);
  const scope = await screen.findByRole('region', { name: 'Quem será acompanhado' });
  expect(await within(scope).findByText('ABC1D23')).toBeInTheDocument();
  expect(within(scope).getByText('Motorista de teste')).toBeInTheDocument();
  expect(within(scope).getByText('2 alvo(s) cadastrado(s): 1 veículo(s) Tracker e 1 motorista(s) Dirija Bem.')).toBeInTheDocument();
  expect(screen.getByRole('checkbox', { name: /Última posição recebida/ })).toBeInTheDocument();
  expect(screen.queryByText('position.latest')).not.toBeInTheDocument();
  expect(screen.queryByText('Ferramentas somente leitura')).not.toBeInTheDocument();
});

test('explica ações de simulação e limpa autorização ao voltar para observar', async () => {
  render(<AgentConfigurationPanel />);
  fireEvent.change(await screen.findByLabelText('Autonomia'), { target: { value: 'execute' } });
  fireEvent.click(screen.getByRole('checkbox', { name: /Avisar a central de monitoramento/ }));
  expect(screen.getByText(/As ações são registradas em simulação/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Salvar rascunho' })).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Ações por execução'), { target: { value: '1' } });
  expect(screen.getByRole('button', { name: 'Salvar rascunho' })).toBeEnabled();
  fireEvent.change(screen.getByLabelText('Autonomia'), { target: { value: 'observe' } });
  const summary = screen.getByRole('heading', { name: 'O que este agente vai fazer' }).closest('section')!;
  expect(within(summary).getByText('Nenhuma ação autônoma permitida')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Autonomia'), { target: { value: 'execute' } });
  expect(screen.getByRole('checkbox', { name: /Avisar a central de monitoramento/ })).not.toBeChecked();
});

test('escopo indisponível aparece como erro e pode ser consultado novamente', async () => {
  (monitorService.getVehicles as any).mockRejectedValueOnce(new Error('indisponível'));
  render(<AgentConfigurationPanel />);
  expect(await screen.findByText('Não foi possível consultar os alvos deste agente.')).toBeInTheDocument();
  const scope = screen.getByRole('region', { name: 'Quem será acompanhado' });
  expect(within(scope).queryByText('ABC1D23')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Consultar alvos novamente' }));
  expect(await within(scope).findByText('ABC1D23')).toBeInTheDocument();
});

test('troca de agente ignora consulta antiga e abre apenas o monitor selecionado', async () => {
  let resolveOld: (value: any) => void = () => undefined;
  const first = { id:1, agent_key:'monitor-1', display_name:'Segurança', monitor_id:1, lifecycle_status:'active' };
  api.getAgents.mockResolvedValue({data:{agents:[first,{...first,id:2,agent_key:'beta',display_name:'Frota Beta',monitor_id:2}]}} as any);
  (monitorService.getById as any).mockResolvedValueOnce({data:{id:1,nome:'Antigo',ativo:true}}).mockResolvedValue({data:{id:2,nome:'Monitor Beta',ativo:true}});
  (monitorService.getVehicles as any).mockImplementationOnce(()=>new Promise(resolve=>{resolveOld=resolve;})).mockResolvedValue({data:[{id:3,placa:'BET2D23',device_id:'BETA-1',tipo_veiculo:'tracker'}]});
  const open=vi.fn();
  render(<AgentConfigurationPanel onOpenMonitor={open} />);
  fireEvent.change(await screen.findByLabelText('Agente'),{target:{value:'beta'}});
  const scope=screen.getByRole('region',{name:'Quem será acompanhado'});
  expect(await within(scope).findByText('BET2D23')).toBeInTheDocument();
  await act(async()=>{resolveOld({data:[{placa:'ANTIGO',device_id:'OLD',tipo_veiculo:'tracker'}]});});
  expect(within(scope).queryByText('ANTIGO')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Ver monitor e alvos'}));
  expect(open).toHaveBeenCalledWith(2);
});

test('agente sem vínculo informa ausência de monitor e não mostra versões de outro agente', async () => {
  api.getAgents.mockResolvedValue({data:{agents:[{id:1,agent_key:'monitor-1',display_name:'Sem vínculo',monitor_id:null,lifecycle_status:'active'}]}} as any);
  api.getConfigurations.mockResolvedValue({data:{configurations:[{id:4,agent_key:'outro',objective:'Missão de outra equipe'}]}} as any);
  render(<AgentConfigurationPanel />);
  expect(await screen.findByText(/Este agente ainda não está vinculado a um monitor/)).toBeInTheDocument();
  expect(screen.queryByText('Missão de outra equipe')).not.toBeInTheDocument();
  expect(monitorService.getVehicles).not.toHaveBeenCalled();
});

test('carrega a versão ativa como base sem alterar a versão em uso ou ativar implicitamente', async () => {
  const config = {
    id: 20, agent_key: 'monitor-1', display_name: 'Segurança', status: 'active', version_number: 3,
    objective: 'Acompanhar a frota de entregas', instructions: 'Verificar os registros e encaminhar casos críticos ao operador.',
    provider_code: 'simulation-rules', model_code: 'rules-v1',
    limits: { timeout_seconds: 40, max_context_events: 50, max_actions_per_run: 1 },
    tool_policies: [{ tool_name: 'position.latest' }],
    autonomy_policy: { autonomy_level: 'execute', max_autonomous_risk: 'medium', allowed_autonomous_actions: ['notify_operator'] },
  };
  api.getConfigurations.mockResolvedValue({ data: { configurations: [config] } } as any);
  render(<AgentConfigurationPanel />);
  expect(await screen.findByRole('region', { name: 'Configuração em uso' })).toHaveTextContent('Em uso: versão 3');
  fireEvent.click(screen.getByRole('button', { name: 'Usar versão ativa como base' }));
  expect(screen.getByLabelText('Objetivo')).toHaveValue(config.objective);
  expect(screen.getByRole('checkbox', { name: /Última posição recebida/ })).toBeChecked();
  expect(screen.getByRole('checkbox', { name: /Avisar a central de monitoramento/ })).toBeChecked();
  expect(screen.getByLabelText('Autonomia')).toHaveValue('execute');
  expect(screen.getByLabelText('Ações por execução')).toHaveValue(1);
  expect(api.create).not.toHaveBeenCalled();
  expect(api.activate).not.toHaveBeenCalled();
});


test.each([['anthropic','claude-sonnet-5-5'],['deepseek','deepseek-flash'],['claude_code_api','claude-opus-5-6']])('seleciona modelo inicial do provedor %s', async (provider, model) => {
  render(<AgentConfigurationPanel />);
  fireEvent.change(await screen.findByLabelText('Provedor'), { target: { value: provider } });
  expect(screen.getByLabelText('Modelo')).toHaveValue(model);
  expect(screen.getByText(/As ações desta versão continuam em simulação/)).toBeInTheDocument();
});
