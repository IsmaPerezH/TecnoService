// Mapa interactivo (Leaflet) con ubicacion GPS de clientes y sectores.
import React, { useState, useMemo } from 'react';
import { MapContainer, TileLayer, Marker, Popup, useMapEvents, useMap } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { Edit, Trash2 } from 'lucide-react';
import { SemaforoBadge } from '../ui';

// Ajuste de íconos predeterminados de Leaflet en Vite
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png',
});

// Crea un marcador circular de Leaflet con el color del semáforo de pago.
const crearIcono = (color) =>
  new L.DivIcon({
    className: 'custom-leaflet-pin',
    html: `<div style="background-color: ${color}; width: 18px; height: 18px; border-radius: 50%; border: 3px solid white; box-shadow: 0 2px 5px rgba(0,0,0,0.4);"></div>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
  });

const iconoVerde = crearIcono('#10b981');
const iconoAmbar = crearIcono('#f59e0b');
const iconoRojo = crearIcono('#ef4444');

// Escucha los cambios de zoom del mapa para activar o desactivar la agrupación de pines.
function ZoomWatcher({ onZoomChange }) {
  const map = useMapEvents({
    zoomend: () => onZoomChange(map.getZoom()),
  });
  return null;
}

// Agrupa clientes cercanos en círculos numéricos cuando hay muchos puntos y el zoom está alejado.
function ClustersGrid({ clientesConGps, zoom }) {
  const map = useMap();

  const clusters = useMemo(() => {
    const paso =
      zoom <= 10 ? 0.08 : zoom <= 11 ? 0.04 : zoom <= 12 ? 0.02 : 0.008;
    const buckets = new Map();

    for (const c of clientesConGps) {
      const lat = Number(c.latitud);
      const lng = Number(c.longitud);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) continue;
      const key = `${Math.floor(lat / paso)}:${Math.floor(lng / paso)}`;
      let b = buckets.get(key);
      if (!b) {
        b = { key, sumLat: 0, sumLng: 0, total: 0, verde: 0, ambar: 0, rojo: 0 };
        buckets.set(key, b);
      }
      b.sumLat += lat;
      b.sumLng += lng;
      b.total += 1;
      if (c.semaforo === 'verde') b.verde += 1;
      else if (c.semaforo === 'ambar') b.ambar += 1;
      else if (c.semaforo === 'rojo') b.rojo += 1;
    }

    return Array.from(buckets.values()).map((b) => ({
      ...b,
      lat: b.sumLat / b.total,
      lng: b.sumLng / b.total,
    }));
  }, [clientesConGps, zoom]);

  return (
    <>
      {clusters.map((cluster) => {
        const size = cluster.total >= 100 ? 40 : cluster.total >= 20 ? 34 : 28;
        const borde =
          cluster.rojo > 0 && cluster.rojo >= cluster.total / 2
            ? '#dc2626'
            : cluster.ambar > 0 && cluster.ambar >= cluster.total / 2
            ? '#d97706'
            : '#0f1d33';
        const icon = L.divIcon({
          className: 'tsee-map-cluster',
          html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;background:#0f1d33;color:#fff;border:2px solid ${borde};display:flex;align-items:center;justify-content:center;font-family:'JetBrains Mono',monospace;font-size:11px;font-weight:600;box-shadow:0 1px 4px rgba(15,29,51,.35);">${cluster.total}</div>`,
          iconSize: [size, size],
          iconAnchor: [size / 2, size / 2],
        });

        return (
          <Marker
            key={cluster.key}
            position={[cluster.lat, cluster.lng]}
            icon={icon}
            eventHandlers={{
              click: () => {
                map.setView([cluster.lat, cluster.lng], Math.min(15, zoom + 2));
              },
            }}
          >
            <Popup>
              <div className="text-xs space-y-1">
                <p className="font-semibold text-ink-900 tabular">
                  Zona con {cluster.total} clientes
                </p>
                <p className="text-[11px] text-ink-600 tabular">
                  Al día: {cluster.verde} · Gracia: {cluster.ambar} · Suspendidos: {cluster.rojo}
                </p>
                <p className="text-[11px] text-ink-400">
                  Haz clic o acerca el mapa (zoom &ge; 14) para ver pines individuales.
                </p>
              </div>
            </Popup>
          </Marker>
        );
      })}
    </>
  );
}

// Mapa interactivo que ubica clientes según su estado de pago y permite abrir su ficha o editarlos.
export default function MapaClientes({
  clientesConGps,
  onVerDetalle,
  onEditar,
  onDarBaja,
}) {
  const [zoomActual, setZoomActual] = useState(13);
  const usarClusters = clientesConGps.length > 250 && zoomActual < 14;

  return (
    <div className="card p-4 space-y-3">
      <div className="flex items-center justify-end text-xs text-ink-500 px-2 gap-2">
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Al corriente
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> En gracia
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-red-500" /> Suspendido
          </span>
        </div>
      </div>

      <div className="h-[550px] w-full rounded-lg overflow-hidden border border-ink-200">
        <MapContainer
          center={[17.6978, -97.4691]}
          zoom={13}
          scrollWheelZoom={true}
          style={{ height: '100%', width: '100%' }}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          <ZoomWatcher onZoomChange={setZoomActual} />

          {usarClusters ? (
            <ClustersGrid clientesConGps={clientesConGps} zoom={zoomActual} />
          ) : (
            clientesConGps.map((c) => {
            const icono =
              c.semaforo === 'verde'
                ? iconoVerde
                : c.semaforo === 'ambar'
                ? iconoAmbar
                : iconoRojo;

            return (
              <Marker
                key={c.id}
                position={[parseFloat(c.latitud), parseFloat(c.longitud)]}
                icon={icono}
              >
                <Popup>
                  <div className="text-xs space-y-1.5 p-1 min-w-[180px]">
                    <strong className="text-ink-900 block text-sm">{c.nombre_completo}</strong>
                    <p className="text-ink-600">
                      IP: <code className="font-mono">{c.ip_asignada || 'Sin IP'}</code>
                    </p>
                    <p className="text-ink-600">Tel: {c.telefono}</p>
                    <div className="pt-1">
                      <SemaforoBadge semaforo={c.semaforo} />
                    </div>
                    <div className="flex items-center gap-1.5 mt-2">
                      <button
                        onClick={() => onVerDetalle(c)}
                        className="flex-1 py-1.5 bg-brand-600 text-white rounded-lg text-xs font-bold hover:bg-brand-700 cursor-pointer text-center"
                      >
                        Detalle
                      </button>
                      <button
                        onClick={() => onEditar(c)}
                        className="p-1.5 bg-ink-100 text-ink-700 rounded-lg text-xs font-semibold hover:bg-ink-200 cursor-pointer border border-ink-200"
                        title="Editar Cliente"
                      >
                        <Edit className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() => onDarBaja(c)}
                        className="p-1.5 bg-red-50 text-red-700 rounded-lg text-xs font-semibold hover:bg-red-100 cursor-pointer border border-red-200"
                        title="Dar de baja"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </Popup>
              </Marker>
            );
          })
          )}
        </MapContainer>
      </div>
    </div>
  );
}
