// Alertas y confirmaciones con SweetAlert2 usando la paleta y tiempos del sistema.
import Swal from 'sweetalert2';

const ICONOS_VALIDOS = new Set(['success', 'error', 'warning', 'info', 'question']);
const COLOR_SISTEMA = '#2f4f9e';
const COLOR_ALERTA = '#dc2626';

// Devuelve un ícono válido o usa el respaldo si no coincide.
export function normalizarIcono(type, fallback = 'info') {
  return ICONOS_VALIDOS.has(type) ? type : fallback;
}

// Muestra una notificación rápida con cierre automático.
export function alertaToast({
  type = 'success',
  title,
  message,
  duration = 2000,
}) {
  const icon = normalizarIcono(type, 'info');
  return Swal.fire({
    icon,
    title: title || message,
    text: title && message ? message : undefined,
    showConfirmButton: true,
    confirmButtonText: 'OK',
    confirmButtonColor: icon === 'error' || icon === 'warning' ? COLOR_ALERTA : COLOR_SISTEMA,
    timer: duration && duration > 0 ? duration : 2000,
    timerProgressBar: true,
    didOpen: (popup) => {
      popup.onmouseenter = Swal.stopTimer;
      popup.onmouseleave = Swal.resumeTimer;
    },
  });
}

// Abre un cuadro de confirmación antes de ejecutar una acción importante.
export function alertaConfirmar({
  title = 'Confirmar acción',
  message,
  confirmLabel = 'Aceptar',
  cancelLabel = 'Cancelar',
  tone = 'danger',
}) {
  return Swal.fire({
    icon: tone === 'danger' ? 'warning' : 'question',
    title,
    text: message,
    showCancelButton: true,
    confirmButtonText: confirmLabel,
    cancelButtonText: cancelLabel,
    confirmButtonColor: tone === 'danger' ? COLOR_ALERTA : COLOR_SISTEMA,
    cancelButtonColor: '#6b7280',
    reverseButtons: true,
    focusCancel: tone === 'danger',
  });
}

// Muestra un aviso que permanece visible hasta que el usuario lo cierre.
export function alertaMensaje({ type = 'info', title, message, confirmLabel = 'Entendido' }) {
  const icon = normalizarIcono(type, 'info');
  return Swal.fire({
    icon,
    title,
    text: message,
    confirmButtonText: confirmLabel,
    confirmButtonColor: icon === 'error' || icon === 'warning' ? COLOR_ALERTA : COLOR_SISTEMA,
  });
}

export default Swal;
