// Escape seguro de cadenas HTML antes de insertarlas en plantillas de impresión.
const MAPA_ESCAPE = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
  '`': '&#96;',
};

// Convierte caracteres especiales a texto seguro para insertar en HTML.
export const escapeHtml = (valor) => {
  if (valor === null || valor === undefined) return '';
  return String(valor).replace(/[&<>"'`]/g, (c) => MAPA_ESCAPE[c]);
};
