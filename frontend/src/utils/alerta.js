// Alertas y confirmaciones con SweetAlert2 usando la paleta y tiempos del sistema.
import Swal from 'sweetalert2';

const ICONOS_VALIDOS = new Set(['success', 'error', 'warning', 'info', 'question']);

const ICONOS_SVG = {
  success:
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>',
  error:
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/></svg>',
  warning:
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>',
  info:
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></svg>',
  question:
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/></svg>',
};

// Devuelve un ícono válido o usa el respaldo si no coincide.
export function normalizarIcono(type, fallback = 'info') {
  return ICONOS_VALIDOS.has(type) ? type : fallback;
}

// Arma las clases y estilos base de SweetAlert2 alineados al sistema.
function configBase(icon, { compact = false, danger = false } = {}) {
  return {
    icon,
    iconHtml: ICONOS_SVG[icon] || ICONOS_SVG.info,
    buttonsStyling: false,
    backdrop: 'rgba(15, 29, 51, 0.28)',
    customClass: {
      container: 'tsee-swal-backdrop',
      popup: compact ? 'tsee-swal-popup tsee-swal-popup--compact' : 'tsee-swal-popup',
      icon: `tsee-swal-icon tsee-swal-icon--${icon}`,
      title: 'tsee-swal-title',
      htmlContainer: 'tsee-swal-text',
      actions: 'tsee-swal-actions',
      confirmButton: danger ? 'tsee-swal-btn tsee-swal-btn-danger' : 'tsee-swal-btn tsee-swal-btn-primary',
      cancelButton: 'tsee-swal-btn tsee-swal-btn-secondary',
      timerProgressBar: `tsee-swal-progress tsee-swal-progress--${icon}`,
    },
    showClass: { popup: 'tsee-swal-show' },
    hideClass: { popup: 'tsee-swal-hide' },
  };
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
    ...configBase(icon, { compact: true, danger: icon === 'error' }),
    title: title || message,
    text: title && message ? message : undefined,
    showConfirmButton: true,
    confirmButtonText: 'Aceptar',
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
  const icon = tone === 'danger' ? 'warning' : 'question';
  return Swal.fire({
    ...configBase(icon, { compact: false, danger: tone === 'danger' }),
    title,
    text: message,
    showCancelButton: true,
    confirmButtonText: confirmLabel,
    cancelButtonText: cancelLabel,
    reverseButtons: true,
    focusCancel: tone === 'danger',
  });
}

// Muestra un aviso que permanece visible hasta que el usuario lo cierre.
export function alertaMensaje({ type = 'info', title, message, confirmLabel = 'Entendido' }) {
  const icon = normalizarIcono(type, 'info');
  return Swal.fire({
    ...configBase(icon, { compact: false, danger: icon === 'error' }),
    title,
    text: message,
    confirmButtonText: confirmLabel,
  });
}

export default Swal;
