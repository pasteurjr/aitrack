import React, { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Marker, Popup, Polyline, CircleMarker, useMap } from 'react-leaflet';
import { divIcon } from 'leaflet';
import MapViewUpdater from './MapViewUpdater';
import L from 'leaflet';
import { dirijabemService, fleetService, positionService, trackerService } from '../services/apiService';
import { behavioralEventId } from '../types/behavioralEvent';
import type { BehavioralEvent } from '../types/behavioralEvent';
import GeofenceDesigner from './GeofenceDesigner';
import { useAuth } from './AuthGate';
import GeofenceLiveLayer from './GeofenceLiveLayer';
import { MAP_TILE_ATTRIBUTION, MAP_TILE_URL } from '../config/map';

// Controlador para seguir a rota Dirijabem automaticamente
const DirijabemMapViewUpdater: React.FC<{
    route: Array<{lat: number, lon: number}>
}> = ({ route }) => {
    const map = useMap();

    useEffect(() => {
        if (!route || route.length === 0) return;

        // Create bounds from all points in the route
        const bounds = L.latLngBounds(route.map(p => [p.lat, p.lon]));

        // Fit map to show all points with padding
        map.fitBounds(bounds, { padding: [50, 50] });

    }, [route, map]);

    return null;
};

// Controlador para centralizar no evento destacado
const EventMapController: React.FC<{
    highlightedEvent: BehavioralEvent | null,
    filterByVehicle: string | null,
    vehicles: Vehicle[]
}> = ({ highlightedEvent, filterByVehicle, vehicles }) => {
    const map = useMap();
    const [lastHighlightedId, setLastHighlightedId] = React.useState<string | null>(null);
    const [lastFilteredVehicle, setLastFilteredVehicle] = React.useState<string | null>(null);

    // Centralizar quando destaca um evento - APENAS UMA VEZ
    useEffect(() => {
        if (highlightedEvent) {
            const eventId = behavioralEventId(highlightedEvent);
            // Só centraliza se mudou o evento
            if (eventId !== lastHighlightedId) {
                setTimeout(() => {
                    map.setView([highlightedEvent.lat, highlightedEvent.lon], 17, { animate: true });
                    setLastHighlightedId(eventId);
                }, 100);
            }
        } else {
            setLastHighlightedId(null);
        }
    }, [highlightedEvent, map, lastHighlightedId]);

    // Centralizar quando filtra por veículo - APENAS UMA VEZ
    useEffect(() => {
        if (filterByVehicle && vehicles.length > 0) {
            // Só centraliza se mudou o veículo
            if (filterByVehicle !== lastFilteredVehicle) {
                const vehicle = vehicles.find(v => v.device_id === filterByVehicle);
                console.log('🎯 Centralizando no veículo filtrado:', vehicle);
                if (vehicle) {
                    setTimeout(() => {
                        map.setView([vehicle.lat, vehicle.lon], 14, { animate: true });
                        setLastFilteredVehicle(filterByVehicle);
                    }, 100);
                }
            }
        } else if (!filterByVehicle) {
            setLastFilteredVehicle(null);
        }
    }, [filterByVehicle, vehicles, map, lastFilteredVehicle]);

    return null;
};

interface TrailPoint {
    latitude: number;
    longitude: number;
    velocidade_kmh: number;
    DATAHORA: string;
}

interface Vehicle {
    device_id: string;
    veicod: number;
    lat: number;
    lon: number;
    speed: number;
    score: number;
}

interface DirijabemPoint {
    codvia: number;
    position_id: number;
    lat: number;
    lon: number;
    timestamp: string;
    speed: number;
    source_kind: 'live' | 'simulation';
    is_recent: boolean;
}

interface MapComponentProps {
    selectedVehicleId?: string | null;
    selectedUserId?: number | null;
    highlightedEvent?: BehavioralEvent | null;
    filterEventsByVehicle?: string | null;
    onClearEventHighlight?: () => void;
    onClearFilter?: () => void;
}

const MapComponent: React.FC<MapComponentProps> = ({
    selectedVehicleId,
    selectedUserId,
    highlightedEvent,
    filterEventsByVehicle,
    onClearEventHighlight,
    onClearFilter
}) => {
    const auth = useAuth();
    const canManageGeofences = !auth || auth.permissions.includes('geofence.manage');
    const [vehicles, setVehicles] = useState<Vehicle[]>([]);
    const [events, setEvents] = useState<BehavioralEvent[]>([]);
    const [trail, setTrail] = useState<TrailPoint[]>([]);
    const [selectedVeicod, setSelectedVeicod] = useState<number | null>(null);
    const [dirijabemRoute, setDirijabemRoute] = useState<DirijabemPoint[]>([]);
    const [dirijabemStatus, setDirijabemStatus] = useState('loading');
    const [lastObservedAt, setLastObservedAt] = useState<string | null>(null);
    const [simulationUserId, setSimulationUserId] = useState<number | null>(null);
    const simulationSelected = selectedUserId != null && simulationUserId === selectedUserId;
    const dirijabemSource = simulationSelected ? 'simulation' : 'live';

    useEffect(() => { setSimulationUserId(null); }, [selectedUserId]);

    const getMarkerColor = (score: number): string => {
        if (score >= 75) return '#10b981';
        if (score >= 50) return '#f59e0b';
        return '#ef4444';
    };

    const getVehicleIcon = (score: number, isSelected: boolean = false) => {
        const color = getMarkerColor(score);
        const borderColor = isSelected ? '#10b981' : 'white';
        const borderWidth = isSelected ? '4px' : '3px';
        const size = isSelected ? 50 : 40;

        return divIcon({
            html: `
                <div style="
                    background: ${color};
                    border-radius: 50%;
                    width: ${size}px;
                    height: ${size}px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    color: white;
                    font-weight: bold;
                    font-size: ${isSelected ? 18 : 14}px;
                    border: ${borderWidth} solid ${borderColor};
                    box-shadow: 0 2px 8px rgba(0,0,0,0.4);
                ">
                    ${Math.round(score)}
                </div>
            `,
            iconSize: [size, size],
            className: 'vehicle-marker'
        });
    };

    const getEventIcon = (event: BehavioralEvent, isHighlighted: boolean = false) => {
        const colors: {[key: string]: string} = {
            'harsh_accel': '#f59e0b',
            'harsh_brake': '#ef4444',
            'speeding': '#dc2626',
            'sharp_turn': '#f97316'
        };

        const size = isHighlighted ? 45 : 30;
        const borderWidth = isHighlighted ? '4px' : '2px';
        const borderColor = isHighlighted ? '#10b981' : 'white';

        return divIcon({
            html: `
                <div style="
                    font-size: ${isHighlighted ? 28 : 20}px;
                    background: ${colors[event.type] || '#666'};
                    border-radius: 50%;
                    width: ${size}px;
                    height: ${size}px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    border: ${borderWidth} solid ${borderColor};
                    box-shadow: 0 ${isHighlighted ? 4 : 2}px ${isHighlighted ? 8 : 4}px rgba(0,0,0,${isHighlighted ? 0.5 : 0.3});
                    ${isHighlighted ? 'animation: pulse 1.5s infinite;' : ''}
                ">
                    ${event.icon}
                </div>
                ${isHighlighted ? `<style>
                    @keyframes pulse {
                        0%, 100% { transform: scale(1); }
                        50% { transform: scale(1.1); }
                    }
                </style>` : ''}
            `,
            iconSize: [size, size],
            className: 'event-marker'
        });
    };

    // Buscar veículos e eventos - MAS NÃO atualiza se tem evento destacado
    useEffect(() => {
        const fetchData = async () => {
            try {
                const scoresResponse = await fleetService.getScores();
                const scores = scoresResponse.data;

                // Buscar veículos do banco
                const positionsResponse = await trackerService.getPositions<any[]>();
                const vehiclesFromDB = positionsResponse.data;

                const vehiclesWithScores: Vehicle[] = vehiclesFromDB.filter((v: any) => Number.isFinite(v.latitude) && Number.isFinite(v.longitude)).map((v: any) => ({
                    device_id: v.VEI_DEVICE_ID || `VEI-${v.VEICOD}`,
                    veicod: v.VEICOD,
                    lat: v.latitude,
                    lon: v.longitude,
                    speed: v.velocidade_kmh || 0,
                    score: scores[v.VEI_DEVICE_ID] || 85
                }));

                setVehicles(vehiclesWithScores);

                // IMPORTANTE: Só busca novos eventos se NÃO tem evento destacado
                if (!highlightedEvent) {
                    const eventsResponse = await fleetService.getEvents<BehavioralEvent[]>(20);
                    setEvents(eventsResponse.data);
                }

            } catch (error) {
                console.error("Erro ao buscar dados:", error);
            }
        };

        fetchData();
        // Só atualiza automaticamente se NÃO tem evento destacado
        if (!highlightedEvent) {
            const intervalId = setInterval(fetchData, 3000);
            return () => clearInterval(intervalId);
        }
    }, [highlightedEvent]);

    // Quando seleciona veículo, mapear device_id -> veicod
    useEffect(() => {
        if (selectedVehicleId) {
            const vehicle = vehicles.find(v => v.device_id === selectedVehicleId);
            setSelectedVeicod(vehicle?.veicod ?? null);
        } else {
            setSelectedVeicod(null);
        }
    }, [selectedVehicleId, vehicles]);

    // Uma consulta lenta não deve gerar requisições simultâneas no mesmo mapa.
    useEffect(() => {
        setTrail([]);

        if (selectedVeicod === null) return;
        let active = true;
        let pending = false;

        const fetchLatestPosition = async () => {
            if (!active || pending) return;
            pending = true;
            try {
                const response = await positionService.getLatest<TrailPoint>(selectedVeicod);
                const latestPoint = response.data;
                if (active && latestPoint) {
                    setTrail(prevTrail => {
                        // Só adiciona se mudou o timestamp
                        if (prevTrail.length === 0 || prevTrail[prevTrail.length - 1].DATAHORA !== latestPoint.DATAHORA) {
                            return [...prevTrail, latestPoint].slice(-5000);
                        }
                        return prevTrail;
                    });
                }
            } catch (error) {
                if (active) console.error("Erro ao buscar última posição:", error);
            } finally {
                pending = false;
            }
        };

        fetchLatestPosition();
        const intervalId = setInterval(fetchLatestPosition, 5000);
        return () => { active = false; clearInterval(intervalId); };

    }, [selectedVeicod]);

    // Uma seleção só recebe respostas da sua própria consulta. A posição do
    // celular precisa estar recente e fora das viagens dos geradores legados.
    useEffect(() => {
        let active = true;
        let pending = false;
        let tripId: number | null = null;
        setDirijabemRoute([]);
        setDirijabemStatus('loading');
        setLastObservedAt(null);
        if (selectedUserId === null || selectedUserId === undefined) return;
        const refresh = async () => {
            if (pending) return;
            pending = true;
            try {
                const response = await dirijabemService.getUserPosition<DirijabemPoint>(selectedUserId, dirijabemSource);
                if (!active) return;
                const latest = response.data;
                setLastObservedAt(latest.timestamp);
                if (!latest.is_recent || latest.source_kind !== dirijabemSource) {
                    setDirijabemStatus('stale');
                    setDirijabemRoute([]);
                    tripId = null;
                    return;
                }
                if (tripId !== latest.codvia) {
                    const route = await dirijabemService.getUserRoute<DirijabemPoint[]>(selectedUserId, dirijabemSource);
                    if (!active) return;
                    const points = route.data.filter(point => point.codvia === latest.codvia && point.source_kind === dirijabemSource);
                    setDirijabemRoute(points.length ? points : [latest]);
                    tripId = latest.codvia;
                } else {
                    setDirijabemRoute(previous => previous[previous.length - 1]?.position_id === latest.position_id
                        ? previous : [...previous, latest].slice(-5000));
                }
                setDirijabemStatus('recent');
            } catch (error) {
                if (!active) return;
                setDirijabemRoute([]);
                setDirijabemStatus('unavailable');
                tripId = null;
            } finally { pending = false; }
        };
        void refresh();
        const interval = setInterval(refresh, 5000);
        return () => { active = false; clearInterval(interval); };
    }, [selectedUserId, dirijabemSource]);

    const lastPoint = trail.length > 0 ? trail[trail.length - 1] : null;
    const displayedDirijabemRoute = dirijabemRoute.filter(point => point.source_kind === dirijabemSource);
    const lastDirijabemPoint = displayedDirijabemRoute[displayedDirijabemRoute.length - 1] ?? null;

    const eventLabels: {[key: string]: string} = {
        'harsh_accel': 'Aceleração Brusca',
        'harsh_brake': 'Frenagem Brusca',
        'speeding': 'Excesso de Velocidade',
        'sharp_turn': 'Curva Brusca'
    };

    // Calcular quantos eventos estão sendo exibidos
    const displayedEventsCount = filterEventsByVehicle
        ? events.filter(e => e.device_id === filterEventsByVehicle).length
        : events.length;
    const renderedEvents = selectedUserId !== null && selectedUserId !== undefined
        ? [] : highlightedEvent ? [highlightedEvent] : events;

    return (
        <div style={{ position: 'relative', height: '100%', width: '100%' }}>
            {selectedUserId != null && <button type="button" aria-pressed={simulationSelected}
                style={{ position: 'absolute', top: 12, right: 12, zIndex: 1300, padding: '8px 14px', borderRadius: 6, border: '1px solid #64748b', background: '#172033', color: '#fff' }}
                onClick={() => setSimulationUserId(simulationSelected ? null : selectedUserId)}>
                {simulationSelected ? 'Simulação Dirija Bem · Voltar ao celular' : 'Ver rota simulada'}
            </button>}
            {selectedUserId != null && dirijabemStatus !== 'recent' && (
                <div role="status" aria-label="Estado da telemetria Dirija Bem" style={{
                    position: 'absolute', inset: 0, zIndex: 1200, background: '#111827',
                    color: '#e5e7eb', display: 'grid', placeContent: 'center', padding: 24, textAlign: 'center',
                }}>
                    <h3>{dirijabemStatus === 'loading' ? 'Consultando a posição do Dirija Bem…'
                        : dirijabemStatus === 'stale' ? 'Sem telemetria recente deste usuário'
                        : 'A posição do Dirija Bem está indisponível'}</h3>
                    {lastObservedAt && <p>Último registro recebido em {new Date(lastObservedAt).toLocaleString('pt-BR')}.</p>}
                    <p>{simulationSelected ? 'Acompanhando os registros do simulador Dirija Bem.' : 'A tela acompanha os registros do Dirija Bem enviados pelo celular.'}</p>
                </div>
            )}
            {/* Banner - Evento único destacado */}
            {highlightedEvent && (
                <div style={{
                    position: 'absolute',
                    top: '10px',
                    left: '50%',
                    transform: 'translateX(-50%)',
                    zIndex: 1000,
                    backgroundColor: '#ef4444',
                    color: 'white',
                    padding: '10px 20px',
                    borderRadius: '8px',
                    boxShadow: '0 2px 8px rgba(0,0,0,0.3)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    fontSize: '14px',
                    fontWeight: 'bold'
                }}>
                    <span>{highlightedEvent.icon} Visualizando episódio específico</span>
                    <span style={{
                        backgroundColor: 'white',
                        color: '#ef4444',
                        padding: '2px 8px',
                        borderRadius: '12px',
                        fontSize: '12px'
                    }}>
                        {highlightedEvent.device_id}
                    </span>
                    <button
                        onClick={onClearEventHighlight}
                        style={{
                            backgroundColor: 'white',
                            color: '#ef4444',
                            border: 'none',
                            borderRadius: '50%',
                            width: '24px',
                            height: '24px',
                            cursor: 'pointer',
                            fontWeight: 'bold',
                            fontSize: '16px',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center'
                        }}
                        title="Limpar seleção"
                    >
                        ×
                    </button>
                </div>
            )}

            {/* Filtro ativo - Banner informativo - NÃO mostra se tem evento destacado */}
            {filterEventsByVehicle && !highlightedEvent && (
                <div style={{
                    position: 'absolute',
                    top: '10px',
                    left: '50%',
                    transform: 'translateX(-50%)',
                    zIndex: 1000,
                    backgroundColor: '#10b981',
                    color: 'white',
                    padding: '10px 20px',
                    borderRadius: '8px',
                    boxShadow: '0 2px 8px rgba(0,0,0,0.3)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    fontSize: '14px',
                    fontWeight: 'bold'
                }}>
                    <span>🔍 Filtrando eventos de {filterEventsByVehicle}</span>
                    <span style={{
                        backgroundColor: 'white',
                        color: '#10b981',
                        padding: '2px 8px',
                        borderRadius: '12px',
                        fontSize: '12px'
                    }}>
                        {displayedEventsCount} eventos
                    </span>
                    <button
                        onClick={onClearFilter}
                        style={{
                            backgroundColor: 'white',
                            color: '#10b981',
                            border: 'none',
                            borderRadius: '50%',
                            width: '24px',
                            height: '24px',
                            cursor: 'pointer',
                            fontWeight: 'bold',
                            fontSize: '16px',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center'
                        }}
                        title="Limpar filtro"
                    >
                        ×
                    </button>
                </div>
            )}

            <MapContainer center={[-23.55, -46.63]} zoom={13} style={{ height: '100%', width: '100%' }}>
                <TileLayer
                    url={MAP_TILE_URL}
                    attribution={MAP_TILE_ATTRIBUTION}
                />

                {(selectedUserId === null || selectedUserId === undefined) && <GeofenceLiveLayer />}
                {canManageGeofences && <GeofenceDesigner showExisting={false} />}

                {/* MapViewUpdater DESABILITADO quando tem evento destacado */}
                <MapViewUpdater points={highlightedEvent ? [] : trail} />

                <EventMapController
                    highlightedEvent={highlightedEvent || null}
                    filterByVehicle={filterEventsByVehicle || null}
                    vehicles={vehicles}
                />

                {displayedDirijabemRoute.length > 0 && !highlightedEvent && (
                    <DirijabemMapViewUpdater route={displayedDirijabemRoute} />
                )}

            {/* Marcadores de Veículos (se NÃO tem selecionado E NÃO tem filtro E NÃO tem evento destacado) */}
            {!selectedVehicleId && selectedUserId == null && !filterEventsByVehicle && !highlightedEvent && vehicles.map((vehicle) => (
                <Marker
                    key={vehicle.device_id}
                    position={[vehicle.lat, vehicle.lon]}
                    icon={getVehicleIcon(vehicle.score, false)}
                >
                    <Popup>
                        <div style={{ minWidth: '200px' }}>
                            <h3 style={{
                                margin: '0 0 10px 0',
                                color: getMarkerColor(vehicle.score),
                                fontSize: '16px'
                            }}>
                                {vehicle.device_id}
                            </h3>
                            <div style={{ fontSize: '14px', lineHeight: '1.6' }}>
                                <strong>Score:</strong> {Math.round(vehicle.score)}/100<br/>
                                <strong>Status:</strong> {
                                    vehicle.score >= 75 ? '🟢 Seguro' :
                                    vehicle.score >= 50 ? '🟡 Atenção' :
                                    '🔴 Alto Risco'
                                }<br/>
                                <strong>Velocidade:</strong> {vehicle.speed.toFixed(1)} km/h
                            </div>
                        </div>
                    </Popup>
                </Marker>
            ))}

            {/* Marcadores de Eventos */}
            {renderedEvents.map((event) => {
                // Se tem veículo selecionado E NÃO tem filtro, não mostra eventos (mostra trilha)
                if (selectedVehicleId && !filterEventsByVehicle && !highlightedEvent) {
                    return null;
                }

                // Filtrar eventos se filterEventsByVehicle está ativo
                if (filterEventsByVehicle && event.device_id !== filterEventsByVehicle) {
                    return null;
                }

                const eventVehicle = vehicles.find(v => v.device_id === event.device_id);
                const isHighlighted = Boolean(highlightedEvent);

                return (
                    <Marker
                        key={`event-${behavioralEventId(event)}`}
                        position={[event.lat, event.lon]}
                        icon={getEventIcon(event, isHighlighted)}
                    >
                        <Popup>
                            <div style={{
                                minWidth: '280px',
                                ...(isHighlighted && {
                                    border: '3px solid #10b981',
                                    borderRadius: '8px',
                                    padding: '10px',
                                    backgroundColor: '#ecfdf5'
                                })
                            }}>
                                {isHighlighted && (
                                    <div style={{
                                        backgroundColor: '#10b981',
                                        color: 'white',
                                        padding: '5px 10px',
                                        borderRadius: '4px',
                                        marginBottom: '10px',
                                        fontSize: '11px',
                                        fontWeight: 'bold',
                                        textAlign: 'center'
                                    }}>
                                        ⭐ EVENTO SELECIONADO NA TIMELINE
                                    </div>
                                )}
                                <h3 style={{
                                    margin: '0 0 10px 0',
                                    fontSize: '16px',
                                    borderBottom: '2px solid #ef4444',
                                    paddingBottom: '5px',
                                    display: 'flex',
                                    alignItems: 'center',
                                    gap: '8px'
                                }}>
                                    <span style={{ fontSize: '24px' }}>{event.icon}</span>
                                    <span>{eventLabels[event.type] || event.type}</span>
                                </h3>

                                <div style={{ fontSize: '13px', lineHeight: '1.8', marginBottom: '10px' }}>
                                    <strong>🚗 Veículo:</strong> {event.device_id}<br/>
                                    <strong>🕒 Horário:</strong> {new Date(event.timestamp).toLocaleString()}<br/>
                                    <strong>⚠️ Severidade:</strong> {
                                        event.severity === 'high' ? '🔴 Alta' :
                                        event.severity === 'medium' ? '🟡 Média' :
                                        '🟢 Baixa'
                                    }
                                </div>

                                {/* Detalhes específicos do evento */}
                                <div style={{
                                    backgroundColor: '#fef3c7',
                                    padding: '10px',
                                    borderRadius: '4px',
                                    marginBottom: '10px',
                                    fontSize: '12px'
                                }}>
                                    <strong>📈 Detalhes Técnicos:</strong><br/>
                                    {event.type === 'harsh_accel' && (event as any).acceleration_ms2 && (
                                        <>
                                            Aceleração: {(event as any).acceleration_ms2} m/s²<br/>
                                            Delta velocidade: {(event as any).delta?.toFixed(1)} km/h
                                        </>
                                    )}
                                    {event.type === 'harsh_brake' && (event as any).deceleration_ms2 && (
                                        <>
                                            Desaceleração: {(event as any).deceleration_ms2} m/s²<br/>
                                            Delta velocidade: {(event as any).delta?.toFixed(1)} km/h
                                        </>
                                    )}
                                    {event.type === 'speeding' && (event as any).excess && (
                                        <>
                                            Velocidade: {(event as any).speed?.toFixed(1)} km/h<br/>
                                            Limite: {(event as any).speed_limit} km/h<br/>
                                            Excesso: +{(event as any).excess.toFixed(1)} km/h
                                        </>
                                    )}
                                    {event.type === 'sharp_turn' && (event as any).heading_change && (
                                        <>
                                            Mudança de direção: {(event as any).heading_change.toFixed(0)}°<br/>
                                            Velocidade na curva: {(event as any).speed?.toFixed(1)} km/h
                                        </>
                                    )}
                                </div>

                                {eventVehicle && (
                                    <div style={{
                                        backgroundColor: '#f3f4f6',
                                        padding: '8px',
                                        borderRadius: '4px',
                                        fontSize: '12px'
                                    }}>
                                        <strong>📊 Score Atual do Veículo:</strong>
                                        <div style={{
                                            fontSize: '20px',
                                            fontWeight: 'bold',
                                            color: getMarkerColor(eventVehicle.score),
                                            textAlign: 'center',
                                            margin: '5px 0'
                                        }}>
                                            {Math.round(eventVehicle.score)}/100
                                        </div>
                                    </div>
                                )}

                                <div style={{ fontSize: '10px', color: '#6b7280', marginTop: '8px', fontStyle: 'italic' }}>
                                    📍 {event.lat.toFixed(5)}, {event.lon.toFixed(5)}
                                </div>
                            </div>
                        </Popup>
                    </Marker>
                );
            })}

            {/* TRILHA EM TEMPO REAL (IGUAL AO ORIGINAL) - só mostra se NÃO tem evento destacado */}
            {trail.length > 0 && !highlightedEvent && (
                <>
                    <Polyline
                        positions={trail.map(p => [p.latitude, p.longitude])}
                        color="red"
                        weight={3}
                    />

                    {trail.slice(0, -1).map((point, index) => {
                        const currentVehicle = vehicles.find(v => v.veicod === selectedVeicod);
                        const eventsAtPoint = events.filter(e =>
                            Math.abs(e.lat - point.latitude) < 0.001 &&
                            Math.abs(e.lon - point.longitude) < 0.001
                        );

                        return (
                            <CircleMarker
                                key={index}
                                center={[point.latitude, point.longitude]}
                                radius={eventsAtPoint.length > 0 ? 5 : 3}
                                color={eventsAtPoint.length > 0 ? '#ef4444' : '#dc2626'}
                                fillColor={eventsAtPoint.length > 0 ? '#fca5a5' : '#ef4444'}
                                fillOpacity={eventsAtPoint.length > 0 ? 0.9 : 0.6}
                            >
                                <Popup>
                                    <div style={{ minWidth: '250px' }}>
                                        <h4 style={{ margin: '0 0 10px 0', borderBottom: '2px solid #ef4444', paddingBottom: '5px' }}>
                                            📍 Ponto da Trilha #{index + 1}
                                        </h4>

                                        <div style={{ fontSize: '13px', lineHeight: '1.6', marginBottom: '10px' }}>
                                            <strong>🕒 Horário:</strong> {new Date(point.DATAHORA).toLocaleString()}<br/>
                                            <strong>🚗 Velocidade:</strong> {point.velocidade_kmh.toFixed(1)} km/h
                                        </div>

                                        {currentVehicle && (
                                            <div style={{
                                                backgroundColor: '#f3f4f6',
                                                padding: '8px',
                                                borderRadius: '4px',
                                                marginBottom: '10px'
                                            }}>
                                                <strong>📊 Score Comportamental:</strong>
                                                <div style={{
                                                    fontSize: '24px',
                                                    fontWeight: 'bold',
                                                    color: getMarkerColor(currentVehicle.score),
                                                    textAlign: 'center',
                                                    margin: '5px 0'
                                                }}>
                                                    {Math.round(currentVehicle.score)}/100
                                                </div>
                                                <div style={{ fontSize: '11px', textAlign: 'center' }}>
                                                    {currentVehicle.score >= 75 ? '🟢 Seguro' :
                                                     currentVehicle.score >= 50 ? '🟡 Atenção' : '🔴 Alto Risco'}
                                                </div>
                                            </div>
                                        )}

                                        {eventsAtPoint.length > 0 && (
                                            <div style={{
                                                backgroundColor: '#fee2e2',
                                                padding: '8px',
                                                borderRadius: '4px',
                                                border: '1px solid #ef4444'
                                            }}>
                                                <strong>⚠️ Eventos Detectados ({eventsAtPoint.length}):</strong>
                                                {eventsAtPoint.map((evt, i) => (
                                                    <div key={i} style={{
                                                        marginTop: '5px',
                                                        fontSize: '12px',
                                                        paddingLeft: '10px',
                                                        borderLeft: '3px solid #ef4444'
                                                    }}>
                                                        <strong>{evt.icon} {eventLabels[evt.type]}</strong><br/>
                                                        Severidade: {evt.severity === 'high' ? '🔴 Alta' :
                                                                    evt.severity === 'medium' ? '🟡 Média' : '🟢 Baixa'}
                                                    </div>
                                                ))}
                                            </div>
                                        )}

                                        <div style={{ fontSize: '10px', color: '#6b7280', marginTop: '8px', fontStyle: 'italic' }}>
                                            📍 Lat: {point.latitude.toFixed(5)}, Lon: {point.longitude.toFixed(5)}
                                        </div>
                                    </div>
                                </Popup>
                            </CircleMarker>
                        );
                    })}

                    {lastPoint && (
                        <Marker
                            position={[lastPoint.latitude, lastPoint.longitude]}
                            icon={getVehicleIcon(vehicles.find(v => v.veicod === selectedVeicod)?.score || 85, true)}
                        >
                            <Popup>
                                <div>
                                    <strong>Velocidade:</strong> {lastPoint.velocidade_kmh.toFixed(1)} km/h<br/>
                                    <strong>Horário:</strong> {new Date(lastPoint.DATAHORA).toLocaleString()}
                                </div>
                            </Popup>
                        </Marker>
                    )}
                </>
            )}

            {/* DIRIJABEM ROUTE (GREEN) - só mostra se NÃO tem evento destacado */}
            {displayedDirijabemRoute.length > 0 && !highlightedEvent && (
                <>
                    <Polyline
                        positions={displayedDirijabemRoute.map(p => [p.lat, p.lon])}
                        color="#10b981"
                        weight={3}
                    />

                    {displayedDirijabemRoute.slice(0, -1).map((point, index) => (
                        <CircleMarker
                            key={`dirijabem-${index}`}
                            center={[point.lat, point.lon]}
                            radius={3}
                            color="#10b981"
                            fillColor="#34d399"
                            fillOpacity={0.6}
                        >
                            <Popup>
                                <div style={{ minWidth: '250px' }}>
                                    <h4 style={{ margin: '0 0 10px 0', borderBottom: '2px solid #10b981', paddingBottom: '5px' }}>
                                        🏁 Ponto Dirijabem #{index + 1}
                                    </h4>

                                    <div style={{ fontSize: '13px', lineHeight: '1.6', marginBottom: '10px' }}>
                                        <strong>🕒 Horário:</strong> {new Date(point.timestamp).toLocaleString()}<br/>
                                        <strong>🚗 Velocidade:</strong> {point.speed.toFixed(1)} km/h
                                    </div>

                                    <div style={{ fontSize: '10px', color: '#6b7280', marginTop: '8px', fontStyle: 'italic' }}>
                                        📍 Lat: {point.lat.toFixed(5)}, Lon: {point.lon.toFixed(5)}
                                    </div>
                                </div>
                            </Popup>
                        </CircleMarker>
                    ))}

                    {lastDirijabemPoint && (
                        <Marker
                            position={[lastDirijabemPoint.lat, lastDirijabemPoint.lon]}
                            icon={divIcon({
                                html: `
                                    <div style="
                                        background: #10b981;
                                        border-radius: 50%;
                                        width: 50px;
                                        height: 50px;
                                        display: flex;
                                        align-items: center;
                                        justify-content: center;
                                        color: white;
                                        font-weight: bold;
                                        font-size: 18px;
                                        border: 4px solid white;
                                        box-shadow: 0 2px 8px rgba(0,0,0,0.4);
                                    ">
                                        🏁
                                    </div>
                                `,
                                iconSize: [50, 50],
                                className: 'dirijabem-marker'
                            })}
                        >
                            <Popup>
                                <div>
                                    <strong>{simulationSelected ? 'Posição simulada do Dirija Bem' : 'Posição recebida do Dirija Bem'}</strong><br/>
                                    <strong>Velocidade:</strong> {lastDirijabemPoint.speed.toFixed(1)} km/h<br/>
                                    <strong>Horário:</strong> {new Date(lastDirijabemPoint.timestamp).toLocaleString()}
                                </div>
                            </Popup>
                        </Marker>
                    )}
                </>
            )}
            </MapContainer>
        </div>
    );
};

export default MapComponent;
