import React from 'react';
import { render } from '@testing-library/react';
import { vi } from 'vitest';
import MapViewUpdater from './MapViewUpdater';

const { map, observer } = vi.hoisted(() => ({
  map: { invalidateSize: vi.fn(), fitBounds: vi.fn(), getContainer: vi.fn() },
  observer: { observe: vi.fn(), disconnect: vi.fn() },
}));
vi.mock('react-leaflet', () => ({ useMap: () => map }));
vi.mock('leaflet', () => ({ default: { latLngBounds: (points: unknown) => points } }));

it('recalcula o mapa quando o contêiner muda e libera a observação ao desmontar', () => {
  let resize: ResizeObserverCallback = () => undefined;
  const container = document.createElement('div');
  map.getContainer.mockReturnValue(container);
  vi.stubGlobal('ResizeObserver', class {
    constructor(callback: ResizeObserverCallback) { resize = callback; }
    observe = observer.observe;
    disconnect = observer.disconnect;
  });
  try {
    const view = render(<MapViewUpdater points={[]} />);
    expect(observer.observe).toHaveBeenCalledWith(container);
    resize([], {} as ResizeObserver);
    expect(map.invalidateSize).toHaveBeenCalledWith({ pan: false });
    expect(map.fitBounds).not.toHaveBeenCalled();
    view.unmount();
    expect(observer.disconnect).toHaveBeenCalledTimes(1);
  } finally { vi.unstubAllGlobals(); }
});
