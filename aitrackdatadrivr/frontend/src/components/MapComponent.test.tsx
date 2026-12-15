import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import MapComponent from './MapComponent';
import { dirijabemService } from '../services/apiService';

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
