// Etiquetas y resolución del modo de control (colas/PPPoE) y corte de cada router.
export const MODOS_CONTROL_ROUTER = [
  {
    value: 'simple_queue',
    label: 'Colas Simples (/queue/simple)',
    corto: 'Colas Simples',
    detalle: 'Crea una cola individual por cliente con su IP fija.',
  },
  {
    value: 'pppoe',
    label: 'PPPoE Secrets (/ppp/secret)',
    corto: 'PPPoE',
    detalle: 'Asigna perfil PPPoE con rate-limit al usuario.',
  },
  {
    value: 'pcq_address_list',
    label: 'PCQ + Address List por Plan',
    corto: 'PCQ por Plan',
    detalle: 'Agrupa clientes en Address List por plan con Mangle + Queue Tree PCQ.',
  },
  {
    value: 'queue_tree_cliente',
    label: 'Árbol de Colas + Mangle por Cliente',
    corto: 'Árbol de Colas (Cliente)',
    detalle: 'Reglas Mangle + Queue Tree Down/Up por suscriptor.',
  },
  {
    value: 'solo_corte',
    label: 'Solo Cortes (Sin limitar velocidad)',
    corto: 'Solo Cortes',
    detalle: 'Solo agrega o quita al cliente de la lista de corte al suspender/activar.',
  },
];

export const MODOS_CORTE_ROUTER = [
  {
    value: 'address_list',
    label: 'Address List (Morosos / Walled Garden)',
    corto: 'Address List',
  },
  {
    value: 'pppoe_disable',
    label: 'Deshabilitar Secret PPPoE y desconectar',
    corto: 'Deshabilitar PPPoE',
  },
  {
    value: 'pppoe_address_list',
    label: 'Perfil Morosos PPPoE (Walled Garden)',
    corto: 'Perfil Morosos PPPoE',
  },
];

export const MODOS_CONEXION_CLIENTE = [
  {
    value: 'auto',
    label: 'Según configuración del router (Recomendado)',
    corto: 'Heredado del router',
  },
  ...MODOS_CONTROL_ROUTER,
];

const _MAP_CONTROL = Object.fromEntries(MODOS_CONTROL_ROUTER.map((m) => [m.value, m]));
const _MAP_CORTE = Object.fromEntries(MODOS_CORTE_ROUTER.map((m) => [m.value, m]));

// Devuelve el nombre legible del modo de control de velocidad del router.
export function etiquetaModoControl(valor, corto = false) {
  const item = _MAP_CONTROL[valor];
  if (!item) return valor || 'Colas Simples';
  return corto ? item.corto : item.label;
}

// Devuelve el nombre legible del método de corte configurado en el router.
export function etiquetaModoCorte(valor, corto = false) {
  const item = _MAP_CORTE[valor];
  if (!item) return valor || 'Address List';
  return corto ? item.corto : item.label;
}

// Devuelve la etiqueta del tipo de conexión asignado a un cliente.
export function etiquetaTipoConexion(valor, corto = false) {
  if (!valor || valor === 'auto') {
    return corto ? 'Según router' : 'Según configuración del router';
  }
  return etiquetaModoControl(valor, corto);
}

// Resuelve qué modo aplica a un cliente si hereda la configuración de su router.
export function resolverModoEfectivoCliente(tipoConexion, router) {
  if (!tipoConexion || tipoConexion === 'auto') {
    return router?.modo_control || 'simple_queue';
  }
  return tipoConexion;
}
