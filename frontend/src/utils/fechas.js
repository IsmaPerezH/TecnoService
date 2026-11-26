const OPCIONES_FECHA = { day: '2-digit', month: '2-digit', year: 'numeric' };

export const DIAS_SERVICIO = [
  { id: 1, corto: 'Lun' },
  { id: 2, corto: 'Mar' },
  { id: 3, corto: 'Mié' },
  { id: 4, corto: 'Jue' },
  { id: 5, corto: 'Vie' },
  { id: 6, corto: 'Sáb' },
  { id: 7, corto: 'Dom' },
];

export const parseFechaLocal = (valor) => {
  if (!valor) return null;
  if (typeof valor === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(valor)) {
    return new Date(`${valor}T12:00:00`);
  }
  return new Date(valor);
};

export const formatearFecha = (valor) => {
  const fecha = parseFechaLocal(valor);
  return fecha ? fecha.toLocaleDateString('es-MX', OPCIONES_FECHA) : '—';
};

export const formatearFechaHora = (valor) => {
  const fecha = parseFechaLocal(valor);
  return fecha
    ? fecha.toLocaleString('es-MX', { ...OPCIONES_FECHA, hour: '2-digit', minute: '2-digit' })
    : '—';
};

export const fechaLocalISO = (fecha = new Date()) =>
  `${fecha.getFullYear()}-${String(fecha.getMonth() + 1).padStart(2, '0')}-${String(
    fecha.getDate()
  ).padStart(2, '0')}`;

export const sumarDiasISO = (isoBase, dias) => {
  if (!isoBase) return '';
  const d = new Date(`${isoBase}T12:00:00`);
  d.setDate(d.getDate() + Math.max(1, parseInt(dias, 10) || 1));
  return fechaLocalISO(d);
};

export const contarDiasEntreISO = (isoInicio, isoFin, diasSemana = []) => {
  if (!isoInicio || !isoFin) return 1;
  const ini = new Date(`${isoInicio}T12:00:00`);
  const fin = new Date(`${isoFin}T12:00:00`);
  if (fin <= ini) return 1;
  if (!diasSemana || diasSemana.length === 0 || diasSemana.length === 7) {
    return Math.max(1, Math.round((fin - ini) / 86400000));
  }
  let total = 0;
  const cursor = new Date(ini);
  while (cursor <= fin) {
    const isoDay = cursor.getDay() === 0 ? 7 : cursor.getDay();
    if (diasSemana.includes(isoDay)) total += 1;
    cursor.setDate(cursor.getDate() + 1);
  }
  return Math.max(1, total);
};
