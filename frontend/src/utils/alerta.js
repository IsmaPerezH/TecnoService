import Swal from 'sweetalert2';

const ICONOS_VALIDOS = new Set(['success', 'error', 'warning', 'info', 'question']);
const COLOR_SISTEMA = '#2f4f9e';
const COLOR_ALERTA = '#dc2626';

export function normalizarIcono(type, fallback = 'info') {
  return ICONOS_VALIDOS.has(type) ? type : fallback;
}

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
