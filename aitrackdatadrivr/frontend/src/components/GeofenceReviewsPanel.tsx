import React, { useCallback, useEffect, useState } from 'react';
import { geofenceService } from '../services/apiService';
import { useAuth } from './AuthGate';

import type { CrossingReview } from '../types/geofence';

type ReviewAgent = { agent_key: string; display_name: string; provider_code: string; model_code: string };

export default function GeofenceReviewsPanel({ onClose, onChanged }: {
  onClose: () => void; onChanged: () => void;
}) {
  const auth = useAuth();
  const canOperate = Boolean(auth?.permissions.includes('incident.operate'));
  const [status, setStatus] = useState('pending');
  const [reviews, setReviews] = useState<CrossingReview[]>([]);
  const [selected, setSelected] = useState<CrossingReview | null>(null);
  const [reason, setReason] = useState('');
  const [agents, setAgents] = useState<ReviewAgent[]>([]);
  const [agent, setAgent] = useState('');
  const [analysis, setAnalysis] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await geofenceService.getCrossingReviews(status);
      setReviews(response.data.reviews);
    } catch {
      setError('Não foi possível carregar as revisões.');
    } finally { setLoading(false); }
  }, [status]);
  useEffect(() => { void load(); setSelected(null); setAnalysis(''); }, [load]);
  useEffect(() => {
    setAgents([]); setAgent(''); setReason('');
    if (!selected || selected.status !== 'pending') return;
    let active = true;
    geofenceService.getReviewAgents(selected.id).then(response => {
      if (active) setAgents(response.data.agents);
    }).catch(() => {
      if (active) setError('Não foi possível consultar os agentes desta revisão.');
    });
    return () => { active = false; };
  }, [selected]);
  const decide = async (outcome: 'confirmed' | 'discarded') => {
    if (!selected) return;
    setBusy(true); setError('');
    try {
      const response = await geofenceService.decideCrossingReview(selected.id, {
        outcome, reason, expected_version: selected.version, idempotency_key: crypto.randomUUID(),
      });
      setSelected(response.data.review);
      await load();
      onChanged();
    } catch {
      setError('A decisão falhou ou a revisão já foi alterada. Atualize a lista antes de tentar novamente.');
    } finally { setBusy(false); }
  };
  const analyze = async () => {
    if (!selected || !agent) return;
    setBusy(true); setError('');
    try {
      const response = await geofenceService.analyzeCrossingReview(selected.id, agent);
      const run = response.data.run;
      setAnalysis(run.decision
        ? `${run.provider_code} / ${run.model_code} · ${run.decision.authorization?.execution_mode === 'simulation'
          ? 'Simulação' : 'Análise registrada'} · ${run.decision.value.summary}`
        : 'Análise indisponível. Consulte as execuções do agente e faça a revisão humana.');
      await load();
      const latest = await geofenceService.getCrossingReviews('all');
      setSelected(latest.data.reviews.find(item => item.id === selected.id) || null);
      onChanged();
    } catch { setError('O agente não concluiu a análise. A revisão permanece disponível.'); }
    finally { setBusy(false); }
  };
  return (
    <section role="dialog" aria-modal="false" aria-label="Revisões de cerca"
      className="geofence-reviews-panel">
      <header>
        <h2>Revisões de cerca</h2>
        <button type="button" onClick={onClose}>Fechar revisões</button>
      </header>
      <label>Estado da revisão
        <select value={status} onChange={event => setStatus(event.target.value)}>
          <option value="pending">Pendentes</option>
          <option value="confirmed">Confirmadas</option>
          <option value="discarded">Descartadas</option>
          <option value="all">Todas</option>
        </select>
      </label>
      <button type="button" disabled={busy} onClick={() => { setError(''); void load(); setSelected(null); }}>
        Atualizar revisões
      </button>
      {error && <p role="alert">{error}</p>}
      {loading && <p role="status">Carregando revisões…</p>}
      {!loading && reviews.length === 0 && <p>Nenhuma revisão neste estado.</p>}
      <ul>
        {reviews.map(review => <li key={review.id}>
          <button type="button" disabled={busy} onClick={() => { setSelected(review); setAnalysis(''); }}>
            Revisão #{review.id} · {review.fence_name} · {review.placa || 'Motorista'} · {review.source_code}
          </button>
        </li>)}
      </ul>
      {selected && <article>
        <h3>Revisão #{selected.id}</h3>
        <p>{selected.reason === 'unconfirmed_crossing'
          ? 'Cruzamento breve sem confirmação' : 'Deslocamento incompatível com a velocidade'}</p>
        <p>Observado em {new Date(selected.observed_at).toLocaleString('pt-BR')}</p>
        <p>Recebido em {new Date(selected.received_at).toLocaleString('pt-BR')}</p>
        <p>Posição {selected.latitude}, {selected.longitude}</p>
        <p>{Math.abs(selected.signed_distance_m).toFixed(1)} m {selected.signed_distance_m < 0
          ? 'fora da cerca' : 'dentro da cerca'}</p>
        {selected.status !== 'pending' ? <>
          <p>{selected.status === 'confirmed' ? 'Confirmada' : 'Descartada'} por {selected.decided_name}</p>
          <p>{selected.decision_reason}</p>
          {selected.incident_id && <p>Incidente #{selected.incident_id}</p>}
        </> : canOperate && <>
          <label>Motivo da decisão
            <textarea value={reason} maxLength={1000} onChange={event => setReason(event.target.value)} />
          </label>
          <button type="button" disabled={busy || reason.trim().length < 5}
            onClick={() => void decide('confirmed')}>Confirmar ocorrência</button>
          <button type="button" disabled={busy || reason.trim().length < 5}
            onClick={() => void decide('discarded')}>Descartar evidência</button>
          {agents.length ? <>
            <label>Agente para análise
              <select value={agent} onChange={event => setAgent(event.target.value)}>
                <option value="">Selecione um agente</option>
                {agents.map(item => <option key={item.agent_key} value={item.agent_key}>
                  {item.display_name} · {item.provider_code} / {item.model_code}
                </option>)}
              </select>
            </label>
            <button type="button" disabled={busy || !agent} onClick={() => void analyze()}>Analisar com agente</button>
          </> : <p>Nenhum agente ativo vinculado a este alvo e fonte.</p>}
        </>}
        {analysis && <p role="status">{analysis}</p>}
      </article>}
    </section>
  );
}
