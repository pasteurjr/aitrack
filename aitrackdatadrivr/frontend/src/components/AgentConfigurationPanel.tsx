import React, { FormEvent, useEffect, useState } from 'react';
import { agentConfigurationService, monitorService } from '../services/apiService';
import type { AgentConfiguration, AgentDefinition, AutonomyLevel, AutonomousRisk } from '../types/agent';
import type { Monitor, VehicleInMonitor } from '../types/monitor';
import AsyncDataState from './AsyncDataState';
import './AgentConfigurationPanel.css';

const dataOptions: Record<string, { title: string; description: string }> = {
  'vehicle.get': { title: 'Cadastro do veículo', description: 'Consultar a identidade do veículo e suas fontes de rastreamento.' },
  'position.latest': { title: 'Última posição recebida', description: 'Consultar localização, velocidade e horário do último registro.' },
  'position.history': { title: 'Histórico de posições', description: 'Consultar o trajeto para entender o deslocamento do veículo.' },
  'geofence.list_for_vehicle': { title: 'Cercas do veículo', description: 'Consultar as áreas e regras de entrada e saída atribuídas ao veículo.' },
};
const actionOptions: Record<string, { title: string; description: string }> = {
  review_geofence: { title: 'Revisar uma ocorrência de cerca', description: 'Analisar a evidência de um cruzamento e indicar se exige revisão humana.' },
  monitor: { title: 'Continuar acompanhando', description: 'Propor acompanhamento adicional antes de concluir o caso.' },
  notify_operator: { title: 'Avisar a central de monitoramento', description: 'Propor um aviso ao operador responsável pelo atendimento.' },
  contact_owner: { title: 'Contatar o responsável pelo veículo', description: 'Propor contato com o responsável, sujeito à autorização do canal.' },
  send_message: { title: 'Enviar mensagem ao responsável', description: 'Propor uma mensagem; a entrega exige canal habilitado e confirmação.' },
  call_owner: { title: 'Ligar para o responsável', description: 'Propor ligação; a realização exige integração de voz e confirmação.' },
};
const autonomyOptions: Record<AutonomyLevel, { title: string; description: string }> = {
  observe: { title: 'Somente observar', description: 'Registrar a análise para acompanhamento do operador.' },
  recommend: { title: 'Recomendar uma resposta', description: 'Sugerir o que fazer e deixar a decisão com o operador.' },
  approval: { title: 'Pedir aprovação humana', description: 'Encaminhar a proposta para aprovação antes de uma ação.' },
  execute: { title: 'Agir dentro dos limites', description: 'Tornar elegíveis as ações permitidas, conforme risco, evidências e autorização.' },
};
const statusLabels: Record<string, string> = { draft: 'Rascunho', active: 'Ativa', superseded: 'Substituída', retired: 'Encerrada' };
const providerLabels: Record<string, string> = { 'simulation-rules': 'Regras locais de teste', claude_code_api: 'Claude Code API', anthropic: 'Anthropic', deepseek: 'DeepSeek', openai: 'OpenAI' };
const providerModels: Record<string, string> = { 'simulation-rules': 'rules-v1', claude_code_api: 'claude-opus-5-6', anthropic: 'claude-sonnet-5-5', deepseek: 'deepseek-flash' };
type Target = VehicleInMonitor & { id?: number; placa?: string | null; codusu_dirijabem?: number | null };

export default function AgentConfigurationPanel({ onOpenMonitor }: { onOpenMonitor?: (id: number) => void }) {
  const [agents, setAgents] = useState<AgentDefinition[]>([]);
  const [configs, setConfigs] = useState<AgentConfiguration[]>([]);
  const [tools, setTools] = useState<string[]>([]);
  const [selectedTools, setSelectedTools] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [agentKey, setAgentKey] = useState('');
  const [objective, setObjective] = useState('');
  const [instructions, setInstructions] = useState('');
  const [provider, setProvider] = useState('');
  const [model, setModel] = useState('');
  const [actor, setActor] = useState('');
  const [reason, setReason] = useState('');
  const [timeout, setTimeoutValue] = useState(30);
  const [contextLimit, setContextLimit] = useState(100);
  const [actionLimit, setActionLimit] = useState(0);
  const [autonomy, setAutonomy] = useState<AutonomyLevel>('observe');
  const [risk, setRisk] = useState<AutonomousRisk>('none');
  const [actions, setActions] = useState<string[]>([]);
  const [monitor, setMonitor] = useState<Monitor | null>(null);
  const [targets, setTargets] = useState<Target[]>([]);
  const [scopeStatus, setScopeStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [scopeRetry, setScopeRetry] = useState(0);
  const selectedAgent = agents.find(item => item.agent_key === agentKey);
  const selectedConfigs = configs.filter(item => item.agent_key === agentKey);
  const activeConfig = selectedConfigs.find(item => item.status === 'active');

  const load = async () => {
    setLoading(true); setError('');
    try {
      const [a, c, t] = await Promise.all([
        agentConfigurationService.getAgents(), agentConfigurationService.getConfigurations(), agentConfigurationService.getTools(),
      ]);
      setAgents(a.data.agents); setConfigs(c.data.configurations); setTools(t.data.tools);
      setAgentKey(value => a.data.agents.some(item => item.agent_key === value) ? value : a.data.agents[0]?.agent_key || '');
    } catch { setError('Não foi possível carregar as configurações dos agentes.'); }
    finally { setLoading(false); }
  };
  useEffect(() => { void load(); }, []);

  useEffect(() => {
    let active = true;
    // Limpa o escopo antes da consulta para nunca exibir os alvos do agente anterior.
    setMonitor(null); setTargets([]);
    if (!selectedAgent?.monitor_id) { setScopeStatus('ready'); return; }
    setScopeStatus('loading');
    Promise.all([monitorService.getById(selectedAgent.monitor_id), monitorService.getVehicles(selectedAgent.monitor_id)])
      .then(([m, v]) => { if (active) { setMonitor(m.data); setTargets(v.data); setScopeStatus('ready'); } })
      .catch(() => { if (active) setScopeStatus('error'); });
    return () => { active = false; };
  }, [selectedAgent?.monitor_id, scopeRetry]);

  const toggle = (value: string, current: string[], set: (values: string[]) => void) =>
    set(current.includes(value) ? current.filter(item => item !== value) : [...current, value]);
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setSaving(true); setError(''); setMessage('');
    try {
      const created = await agentConfigurationService.create({
        agent_key: agentKey, objective, instructions, provider_code: provider, model_code: model,
        decision_policy: { temperature: 0, require_evidence: true },
        limits: { timeout_seconds: timeout, max_context_events: contextLimit, max_actions_per_run: actionLimit },
        created_by: actor, change_reason: reason,
      });
      const id = created.data.id as number;
      for (const tool of selectedTools) {
        const single = tool === 'vehicle.get' || tool === 'position.latest';
        await agentConfigurationService.addTool(id, {
          tool_name: tool, constraints: { allowed_arguments: single ? ['vehicle_id'] : ['vehicle_id', 'limit'],
            allowed_sources: ['tracker', 'dirijabem'], max_limit: single ? 1 : contextLimit }, actor, reason,
        });
      }
      await agentConfigurationService.addAutonomy(id, {
        policy: { autonomy_level: autonomy, execution_mode: 'simulation',
          max_autonomous_risk: autonomy === 'execute' ? risk : 'none',
          allowed_autonomous_actions: autonomy === 'execute' ? actions : [] }, actor, reason,
      });
      setMessage(`Versão ${created.data.version_number} salva como rascunho. Revise o resumo antes de ativar.`);
      await load();
    } catch (err: any) { setError(err?.response?.data?.error || 'Não foi possível concluir a configuração. O rascunho permanece inativo para correção.'); }
    finally { setSaving(false); }
  };
  const activate = async (config: AgentConfiguration) => {
    setSaving(true); setError('');
    try {
      await agentConfigurationService.activate(config.id, { actor, reason });
      setMessage(`Versão ${config.version_number} ativada.`); await load();
    } catch (err: any) { setError(err?.response?.data?.error || 'Não foi possível ativar a versão.'); }
    finally { setSaving(false); }
  };
  const useAsBase = (config: AgentConfiguration) => {
    setObjective(config.objective); setInstructions(config.instructions);
    setProvider(config.provider_code); setModel(config.model_code);
    setTimeoutValue(config.limits.timeout_seconds); setContextLimit(config.limits.max_context_events);
    setActionLimit(config.limits.max_actions_per_run);
    setSelectedTools(config.tool_policies.map(item => item.tool_name).filter(tool => tools.includes(tool)));
    setAutonomy(config.autonomy_policy?.autonomy_level || 'observe');
    setRisk(config.autonomy_policy?.max_autonomous_risk || 'none');
    setActions(config.autonomy_policy?.allowed_autonomous_actions.filter(action => actionOptions[action]) || []);
    setMessage(`Versão ${config.version_number} carregada como base. Ao salvar, uma nova versão será criada.`);
  };

  if (loading) return <AsyncDataState variant="loading" message="Carregando agentes..." />;
  if (error && !agents.length) return <AsyncDataState variant="error" message={error} onRetry={load} />;
  const vehicleCount = targets.filter(item => item.tipo_veiculo === 'tracker').length;
  const driverCount = targets.filter(item => item.tipo_veiculo === 'dirijabem').length;
  const eligibleActions = autonomy === 'execute' ? actions : [];

  return <div className="agent-config-page">
    <header className="agent-config-heading">
      <div><p className="agent-config-eyebrow">Central de monitoramento · Agentes</p>
        <h1>Configurar agente de IA</h1>
        <p>Defina quem o agente acompanha, quais informações pode consultar e como deve responder às ocorrências.</p></div>
      <span className="agent-config-badge">Ambiente desta versão: simulação</span>
    </header>
    <div className="agent-config-notice"><strong>O agente acompanha os alvos do seu monitor.</strong>
      <p>Pode analisar ocorrências de direção perigosa, localização e cercas, conforme os detectores e dados disponíveis.
        Cada ocorrência precisa de evidência. A configuração define o papel do agente; o resultado de cada análise aparece em Execuções IA.</p></div>
    {error && <div role="alert" className="agent-config-error">{error}</div>}
    {message && <div role="status" className="agent-config-success">{message}</div>}
    <div className="agent-config-layout">
      <form className="agent-config-form" onSubmit={submit}>
        <section className="agent-config-section" aria-labelledby="agent-mission-title">
          <div className="agent-config-section-title"><span>1</span><div><h2 id="agent-mission-title">Missão e conjunto monitorado</h2><p>Um agente pode acompanhar vários veículos e motoristas.</p></div></div>
          <label className="agent-config-field">Agente<select aria-label="Agente" value={agentKey} onChange={event => setAgentKey(event.target.value)} required disabled={!agents.length}>
            <option value="" disabled>Selecione um agente cadastrado</option>
            {agents.map(item => <option key={item.id} value={item.agent_key}>{item.display_name}{item.lifecycle_status === 'inactive' ? ' (inativo)' : ''}</option>)}
          </select></label>
          {!agents.length && <p className="agent-config-warning">Nenhum agente cadastrado para esta empresa.</p>}
          {activeConfig && <div className="agent-config-active" role="region" aria-label="Configuração em uso">
            <strong>Em uso: versão {activeConfig.version_number}</strong>
            <p>{activeConfig.objective}</p>
            <p className="agent-config-help">{providerLabels[activeConfig.provider_code] || activeConfig.provider_code} · {activeConfig.model_code} · {activeConfig.autonomy_policy ? autonomyOptions[activeConfig.autonomy_policy.autonomy_level].title : 'Autonomia pendente'}</p>
            <button type="button" className="agent-config-secondary" onClick={() => useAsBase(activeConfig)}>Usar versão ativa como base</button>
          </div>}
          <div className="agent-config-scope" role="region" aria-label="Quem será acompanhado">
            <h3>Quem será acompanhado</h3>
            {scopeStatus === 'loading' ? <p role="status">Consultando os alvos do monitor...</p>
              : scopeStatus === 'error' ? <div role="alert"><p>Não foi possível consultar os alvos deste agente.</p><button type="button" className="agent-config-secondary" onClick={() => setScopeRetry(value => value + 1)}>Consultar alvos novamente</button></div>
              : !monitor ? <p>Este agente ainda não está vinculado a um monitor. O conjunto de alvos precisa ser definido antes de acompanhar ocorrências.</p>
              : <><div className="agent-config-scope-heading"><strong>{monitor.nome}</strong><span className="agent-config-badge">{monitor.ativo ? 'Monitor ativo' : 'Monitor inativo'}</span></div>
                <p>{targets.length} alvo(s) cadastrado(s): {vehicleCount} veículo(s) Tracker e {driverCount} motorista(s) Dirija Bem.</p>
                {targets.length ? <ul className="agent-config-targets">{targets.map((target, index) => <li key={target.id ?? `${target.device_id}:${index}`}>
                  <strong>{target.nome_motorista || target.placa || target.device_id}</strong><span>{target.tipo_veiculo === 'tracker' ? 'Tracker' : 'Dirija Bem'}{target.placa && target.device_id ? ` · ${target.device_id}` : ''}</span>
                </li>)}</ul> : <p className="agent-config-warning">Nenhum alvo atribuído. Este monitor ainda não fornece um conjunto para acompanhar.</p>}
                {onOpenMonitor && <button type="button" className="agent-config-secondary" onClick={() => onOpenMonitor(monitor.id)}>Ver monitor e alvos</button>}
              </>}
            <p className="agent-config-help">O escopo é definido pelos vínculos do monitor. Autorizar uma consulta não dá acesso ao restante da frota.</p>
          </div>
          <label className="agent-config-field">Objetivo<textarea aria-label="Objetivo" value={objective} onChange={event => setObjective(event.target.value)} minLength={10} required rows={3} placeholder="Ex.: acompanhar a frota de entregas e identificar ocorrências que exigem atendimento." /></label>
          <label className="agent-config-field">Instruções<textarea aria-label="Instruções" value={instructions} onChange={event => setInstructions(event.target.value)} minLength={20} required rows={4} placeholder="Descreva o que avaliar, quais evidências considerar e quando encaminhar ao operador." /></label>
        </section>

        <section className="agent-config-section" aria-labelledby="agent-data-title">
          <div className="agent-config-section-title"><span>2</span><div><h2 id="agent-data-title">Informações que pode consultar</h2><p>Selecione os dados necessários para fundamentar a análise.</p></div></div>
          <div className="agent-config-options">{tools.map(tool => {
            const option = dataOptions[tool];
            return <label className="agent-config-option" key={tool}><input type="checkbox" checked={selectedTools.includes(tool)} onChange={() => toggle(tool, selectedTools, setSelectedTools)} />
              <span><strong>{option?.title || 'Consulta adicional'}</strong><small>{option?.description || 'Recurso de consulta disponibilizado pelo ambiente. Consulte sua finalidade antes de autorizar.'}</small></span></label>;
          })}</div>
          {!tools.length && <p>Nenhuma consulta disponível neste ambiente.</p>}
          <p className="agent-config-help">Essas consultas fornecem contexto. As ocorrências são produzidas pelos detectores e vinculadas ao monitor.</p>
        </section>

        <section className="agent-config-section" aria-labelledby="agent-response-title">
          <div className="agent-config-section-title"><span>3</span><div><h2 id="agent-response-title">Autonomia e resposta</h2><p>Defina em que momento o operador precisa participar.</p></div></div>
          <label className="agent-config-field">Autonomia<select value={autonomy} onChange={event => {
            const value = event.target.value as AutonomyLevel; setAutonomy(value);
            if (value !== 'execute') { setRisk('none'); setActions([]); } else if (risk === 'none') setRisk('low');
          }}>{Object.entries(autonomyOptions).map(([key, value]) => <option value={key} key={key}>{value.title}</option>)}</select></label>
          <p className="agent-config-help">{autonomyOptions[autonomy].description}</p>
          {autonomy === 'execute' && <><div className="agent-config-grid"><label className="agent-config-field">Risco autônomo máximo<select value={risk} onChange={event => setRisk(event.target.value as AutonomousRisk)}><option value="low">Baixo</option><option value="medium">Médio</option></select></label>
            <label className="agent-config-field">Ações por execução<input type="number" min="1" max="20" value={actionLimit} onChange={event => setActionLimit(Number(event.target.value))} /></label></div>
            <fieldset className="agent-config-action-fieldset"><legend>Ações permitidas</legend><div className="agent-config-options">{Object.entries(actionOptions).map(([key, option]) =>
              <label className="agent-config-option" key={key}><input type="checkbox" checked={actions.includes(key)} onChange={() => toggle(key, actions, setActions)} /><span><strong>{option.title}</strong><small>{option.description}</small></span></label>)}</div></fieldset></>}
          <div className="agent-config-notice"><strong>Como funcionam as ações nesta versão</strong><p>As ações são registradas em simulação. Mensagens e ligações não são enviadas por esta configuração. Uma proposta de contato não comprova entrega ao responsável.</p></div>
        </section>

        <section className="agent-config-section" aria-labelledby="agent-model-title">
          <div className="agent-config-section-title"><span>4</span><div><h2 id="agent-model-title">Como a análise será feita</h2><p>Escolha regras de teste ou um provedor de modelo de linguagem.</p></div></div>
          <div className="agent-config-grid"><label className="agent-config-field">Provedor<select value={provider} onChange={event => { const value = event.target.value; setProvider(value); setModel(providerModels[value] || ''); }} required>
            <option value="">Selecione o provedor</option><option value="claude_code_api">Claude Code API</option><option value="simulation-rules">Regras locais de teste</option><option value="anthropic">Anthropic — Claude Sonnet 5.5</option><option value="deepseek">DeepSeek — V4.1 Flash</option><option value="openai">OpenAI — modelo de linguagem</option>
          </select></label><label className="agent-config-field">Modelo<input value={model} onChange={event => setModel(event.target.value)} readOnly={provider === 'simulation-rules'} required placeholder="Identificador do modelo habilitado" /></label></div>
          {provider === 'simulation-rules' && <p className="agent-config-help">A triagem usa regras predefinidas e não chama um modelo de linguagem. As instruções não transformam essas regras em uma IA externa.</p>}
          {provider && provider !== 'simulation-rules' && <p className="agent-config-warning">A análise externa depende de chave e integração habilitadas no ambiente. Confirme em Execuções IA o provedor e o modelo que realmente responderam. As ações desta versão continuam em simulação.</p>}
          <details className="agent-config-advanced"><summary>Limites da análise</summary><div className="agent-config-grid">
            {provider === 'claude_code_api' ? <p className="agent-config-help">Análise em fila, com até 40 minutos por tentativa.</p> : <label className="agent-config-field">Tempo máximo da análise (segundos)<input type="number" min="1" max="300" value={timeout} onChange={event => setTimeoutValue(Number(event.target.value))} /></label>}
            <label className="agent-config-field">Registros de contexto por consulta<input type="number" min="1" max="500" value={contextLimit} onChange={event => setContextLimit(Number(event.target.value))} /></label>
          </div></details>
        </section>

        <section className="agent-config-section" aria-labelledby="agent-save-title">
          <div className="agent-config-section-title"><span>5</span><div><h2 id="agent-save-title">Revisar e salvar</h2><p>Salvar cria um rascunho. A ativação acontece após a revisão.</p></div></div>
          <div className="agent-config-grid"><label className="agent-config-field">Operador<input value={actor} onChange={event => setActor(event.target.value)} required /></label><label className="agent-config-field">Motivo da mudança<input value={reason} onChange={event => setReason(event.target.value)} minLength={5} required /></label></div>
          <p className="agent-config-help">Nenhum modelo é chamado ao salvar. Uma nova versão preserva o histórico das anteriores.</p>
          <button className="agent-config-primary" disabled={saving || !agentKey || (autonomy === 'execute' && (risk === 'none' || !actions.length || actionLimit < 1))}>{saving ? 'Salvando configuração...' : 'Salvar rascunho'}</button>
          {autonomy === 'execute' && actionLimit < 1 && <p className="agent-config-warning">Defina ao menos uma ação por execução na seção Autonomia e resposta para habilitar as ações permitidas.</p>}
        </section>
      </form>

      <aside className="agent-config-aside">
        <section className="agent-config-section agent-config-summary" aria-labelledby="agent-summary-title"><p className="agent-config-eyebrow">Resumo da nova versão</p><h2 id="agent-summary-title">O que este agente vai fazer</h2>
          <dl><dt>Agente</dt><dd>{selectedAgent?.display_name || 'Selecione um agente'}</dd><dt>Acompanhamento</dt><dd>{scopeStatus === 'loading' ? 'Consultando alvos...' : scopeStatus === 'error' ? 'Alvos indisponíveis' : monitor ? `${monitor.nome} · ${targets.length} alvo(s)` : 'Sem monitor vinculado'}</dd>
            <dt>Missão</dt><dd>{objective.trim() || 'Descreva o objetivo no formulário.'}</dd><dt>Dados autorizados</dt><dd>{selectedTools.length ? selectedTools.map(tool => dataOptions[tool]?.title || 'Consulta adicional').join(', ') : 'Nenhuma consulta selecionada'}</dd>
            <dt>Participação do operador</dt><dd>{autonomyOptions[autonomy].title}</dd><dt>Ações elegíveis</dt><dd>{eligibleActions.length ? eligibleActions.map(action => actionOptions[action].title).join(', ') : 'Nenhuma ação autônoma permitida'}</dd>
            <dt>Análise</dt><dd>{provider ? `${providerLabels[provider]}${model ? ` · ${model}` : ''}` : 'Escolha como analisar'}</dd></dl>
          <p className="agent-config-help">Este resumo descreve o formulário. A versão ativa aparece abaixo. A execução depende de monitor ativo, alvo correspondente e disparo disponível no ambiente.</p>
        </section>
        <section className="agent-config-section" aria-labelledby="agent-versions-title"><h2 id="agent-versions-title">Versões deste agente</h2>
          {selectedConfigs.length === 0 ? <AsyncDataState variant="empty" message="Nenhuma configuração foi criada." /> : selectedConfigs.map(config => <article className="agent-config-version" key={config.id}>
            <header><strong>Versão {config.version_number}</strong><span className="agent-config-badge">{statusLabels[config.status] || config.status}</span></header><p>{config.objective}</p>
            <dl><dt>Análise</dt><dd>{providerLabels[config.provider_code] || config.provider_code} · {config.model_code}</dd><dt>Dados autorizados</dt><dd>{config.tool_policies.map(item => dataOptions[item.tool_name]?.title || 'Consulta adicional').join(', ') || 'Nenhuma consulta'}</dd><dt>Autonomia</dt><dd>{config.autonomy_policy ? autonomyOptions[config.autonomy_policy.autonomy_level].title : 'Ainda não definida'}</dd><dt>Ações elegíveis</dt><dd>{config.autonomy_policy?.allowed_autonomous_actions.map(action => actionOptions[action]?.title || 'Ação adicional').join(', ') || 'Nenhuma ação autônoma'}</dd></dl>
            {config.status === 'draft' && config.autonomy_policy && <button type="button" className="agent-config-secondary" disabled={saving || !actor || reason.length < 5} onClick={() => activate(config)}>Ativar esta versão</button>}
          </article>)}
        </section>
      </aside>
    </div>
  </div>;
}
