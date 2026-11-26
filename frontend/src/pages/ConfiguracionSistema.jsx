import React from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Settings, MessageSquare, Users, FileText, Database } from 'lucide-react';
import { PageHeader, PageTabs } from '../components/ui';
import AgenteIA from './AgenteIA';
import Usuarios from './Usuarios';
import Logs from './Logs';
import TabRespaldosBD from '../components/configuracion/TabRespaldosBD';

export default function ConfiguracionSistema() {
  const location = useLocation();
  const navigate = useNavigate();

  const path = location.pathname;
  const tabActiva =
    path === '/usuarios'
      ? 'usuarios'
      : path === '/logs'
        ? 'logs'
        : path === '/respaldos-bd'
          ? 'respaldos_bd'
          : 'whatsapp';

  const cambiarTab = (id) => {
    if (id === 'usuarios') navigate('/usuarios');
    else if (id === 'logs') navigate('/logs');
    else if (id === 'respaldos_bd') navigate('/respaldos-bd');
    else navigate('/configuracion');
  };

  return (
    <div className="space-y-5">
      <PageHeader title="Configuración" icon={Settings} />

      <PageTabs
        activeTab={tabActiva}
        onTabChange={cambiarTab}
        tabs={[
          { id: 'whatsapp', label: 'WhatsApp y Avisos', icon: MessageSquare },
          { id: 'respaldos_bd', label: 'Respaldos BD', icon: Database },
          { id: 'usuarios', label: 'Usuarios', icon: Users },
          { id: 'logs', label: 'Logs del Sistema', icon: FileText },
        ]}
      />

      {tabActiva === 'whatsapp' && <AgenteIA embedded />}
      {tabActiva === 'respaldos_bd' && <TabRespaldosBD />}
      {tabActiva === 'usuarios' && <Usuarios embedded />}
      {tabActiva === 'logs' && <Logs embedded />}
    </div>
  );
}
