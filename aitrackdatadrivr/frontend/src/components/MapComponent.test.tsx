import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import MapComponent from './MapComponent';
import { dirijabemService, positionService } from '../services/apiService';

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: any) => <div>{children}</div>,
  TileLayer: () => null,
  Marker: ({ position, children }: any) => <div data-testid="marker" data-position={JSON.stringify(position)}>{children}</div>,
  Popup: ({ children }: any) => <div>{children}</div>,
  Polyline: () => null, CircleMarker: () => null,
  useMap: () => ({ fitBounds: vi.fn(), setView: vi.fn() }),
}));
vi.mock('leaflet', () => ({ divIcon: () => ({}), default: { latLngBounds: (points: any) => points } }));
vi.mock('./MapViewUpdater', () => ({ default: () => null }));
vi.mock('./GeofenceDesigner', () => ({ default: () => null }));
vi.mock('./GeofenceLiveLayer', () => ({ default: () => <div>Cercas da frota</div> }));
vi.mock('./AuthGate', () => ({ useAuth: () => ({ permissions: [] }) }));
vi.mock('../services/apiService', () => ({
  fleetService: { getScores: vi.fn().mockResolvedValue({ data: {} }), getEvents: vi.fn().mockResolvedValue({ data: [] }) },
  trackerService: { getPositions: vi.fn().mockResolvedValue({ data: [
    { VEICOD: 1, VEI_DEVICE_ID: 'SIM-1000', latitude: -23.55, longitude: -46.63 },
  ] }) },
  positionService: { getLatest: vi.fn() },
  dirijabemService: { getUserPosition: vi.fn(), getUserRoute: vi.fn() },
}));
const service = dirijabemService as jest.Mocked<typeof dirijabemService>;
const point = {
  codvia: 5, position_id: 10, lat: -12.65, lon: -38.07, timestamp: '2026-12-14T12:00:00',
  speed: 20, is_recent: true, source_kind: 'live',
};

it('não apresenta uma posição antiga como atual nem mistura marcadores do Tracker', async () => {
  service.getUserPosition.mockResolvedValue({ data: { ...point, is_recent: false } } as never);
  render(<MapComponent selectedUserId={1} />);
  expect(await screen.findByText('Sem telemetria recente deste usuário')).toBeInTheDocument();
  expect(screen.queryByTestId('marker')).not.toBeInTheDocument();
  expect(screen.queryByText('Cercas da frota')).not.toBeInTheDocument();
  expect(service.getUserRoute).not.toHaveBeenCalled();
});

it('exibe o ponto recente do Dirija Bem e ignora respostas de uma seleção anterior', async () => {
  let resolvePrevious: (value: any) => void = () => undefined;
  service.getUserPosition.mockImplementationOnce(() => new Promise(resolve => { resolvePrevious = resolve; }));
  service.getUserPosition.mockResolvedValue({ data: point } as never);
  service.getUserRoute.mockResolvedValue({ data: [point] } as never);
  const view = render(<MapComponent selectedUserId={1} />);
  view.rerender(<MapComponent selectedUserId={2} />);
  await waitFor(() => expect(screen.getByTestId('marker')).toHaveAttribute('data-position', '[-12.65,-38.07]'));
  resolvePrevious({ data: { ...point, lat: -19.94, lon: -43.91 } });
  await waitFor(() => expect(screen.getAllByTestId('marker')).toHaveLength(1));
  expect(screen.getByTestId('marker')).toHaveAttribute('data-position', '[-12.65,-38.07]');
});

it('não sobrepõe consultas Tracker quando a posição demora mais de um ciclo', async () => {
  const latest = vi.mocked(positionService.getLatest);
  let resolvePosition: (value: never) => void = () => undefined;
  latest.mockImplementationOnce(() => new Promise(resolve => { resolvePosition = resolve; }));
  vi.useFakeTimers();
  try {
    render(<MapComponent selectedVehicleId="SIM-1000" />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(latest).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
    expect(latest).toHaveBeenCalledTimes(1);
    await act(async () => { resolvePosition({ data: null } as never); });
    latest.mockResolvedValue({ data: null } as never);
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(latest).toHaveBeenCalledTimes(2);
  } finally { vi.useRealTimers(); }
});

it('mostra simulação apenas quando solicitada e volta ao celular ao trocar de motorista', async () => {
  const simulated = { ...point, source_kind: 'simulation', lat: -19.94, lon: -43.91 };
  service.getUserPosition.mockImplementation(async (_id, source) => ({ data: source === 'simulation' ? simulated : point }) as never);
  service.getUserRoute.mockImplementation(async (_id, source) => ({ data: [source === 'simulation' ? simulated : point] }) as never);
  const view = render(<MapComponent selectedUserId={644} />);
  expect(await screen.findByText(/Posição recebida do Dirija Bem/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Ver rota simulada' }));
  expect(await screen.findByText('Posição simulada do Dirija Bem')).toBeInTheDocument();
  expect(service.getUserPosition).toHaveBeenLastCalledWith(644, 'simulation');
  view.rerender(<MapComponent selectedUserId={1} />);
  expect(await screen.findByText(/Posição recebida do Dirija Bem/)).toBeInTheDocument();
  expect(service.getUserPosition).toHaveBeenLastCalledWith(1, 'live');
});
