// Captura errores inesperados de React para evitar pantallas en blanco.
import React from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';

// Contenedor que atrapa fallos en sus componentes hijos y muestra un botón para recargar la vista.
export class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error('ErrorBoundary capturó un error:', error, errorInfo);
  }

  handleReload = () => {
    this.setState({ hasError: false, error: null });
    window.location.reload();
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-[300px] flex items-center justify-center p-6">
          <div className="w-full max-w-md rounded-xl border border-ink-200 bg-white p-6 shadow-sm space-y-4 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-red-600">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-ink-900">Ocurrió un error al cargar la vista</h3>
              <p className="mt-1 text-xs text-ink-500">
                {this.state.error?.message || 'Error inesperado en los componentes de la interfaz.'}
              </p>
            </div>
            <div className="flex justify-center gap-2 pt-2">
              <button
                type="button"
                onClick={this.handleReload}
                className="btn btn-primary text-xs inline-flex items-center gap-1.5 cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Reintentar</span>
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary;
