import React from 'react';
import { vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AuthContext } from './AuthGate';
import type { AuthSession } from '../types/auth';
import GeofenceReviewsPanel from './GeofenceReviewsPanel';
import { geofenceService } from '../services/apiService';

vi.mock('../services/apiService', () => ({
  geofenceService: {
    getCrossingReviews: vi.fn(), getReviewAgents: vi.fn(),
    decideCrossingReview: vi.fn(), analyzeCrossingReview: vi.fn(),
  },
}));
const service = geofenceService as jest.Mocked<typeof geofenceService>;
const review = {
  id: 7, version: 1, fence_name: 'Garagem', source_code: 'tracker', placa: 'SIM001',
  status: 'pending', reason: 'unconfirmed_crossing', observed_at: '2026-12-13T15:00:00',
  received_at: '2026-12-13T15:00:10', latitude: -23.5, longitude: -46.6, signed_distance_m: -40,
};
const auth = (permissions: string[]): AuthSession => ({
  schema_version: 'auth-session.v1', permissions, roles: ['operator'],
  user: { public_id: 'op1', display_name: 'Operador', email: 'op@example.invalid' },
  tenant: { public_id: 'tenant', slug: 'empresa' }, expires_at: '',
});

beforeEach(() => {
  vi.clearAllMocks();
  service.getCrossingReviews.mockResolvedValue({ data: { reviews: [review] } } as never);
  service.getReviewAgents.mockResolvedValue({ data: { agents: [] } } as never);
});

it('exige motivo, envia versão e mantém evidência disponível ao receber conflito', async () => {
  service.decideCrossingReview.mockRejectedValue(new Error('conflito'));
  render(<AuthContext.Provider value={auth(['incident.operate'])}>
    <GeofenceReviewsPanel onClose={() => undefined} onChanged={() => undefined} />
  </AuthContext.Provider>);
  fireEvent.click(await screen.findByRole('button', { name: /Revisão #7 ·/ }));
  expect(screen.getByRole('button', { name: 'Confirmar ocorrência' })).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Motivo da decisão'), { target: { value: 'Saída confirmada pelo responsável.' } });
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar ocorrência' }));
  await screen.findByRole('alert');
  expect(service.decideCrossingReview).toHaveBeenCalledWith(7, expect.objectContaining({
    expected_version: 1, outcome: 'confirmed', reason: 'Saída confirmada pelo responsável.',
  }));
  expect(screen.getByLabelText('Motivo da decisão')).toHaveValue('Saída confirmada pelo responsável.');
});

it('permite consulta sem oferecer ações ao usuário de leitura', async () => {
  render(<AuthContext.Provider value={auth(['incident.read'])}>
    <GeofenceReviewsPanel onClose={() => undefined} onChanged={() => undefined} />
  </AuthContext.Provider>);
  fireEvent.click(await screen.findByRole('button', { name: /Revisão #7 ·/ }));
  expect(screen.getByText('Cruzamento breve sem confirmação')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Confirmar ocorrência' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Descartar evidência' })).not.toBeInTheDocument();
  await waitFor(() => expect(service.getReviewAgents).toHaveBeenCalledWith(7));
});
