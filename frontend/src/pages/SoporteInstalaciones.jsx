import React from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Wrench, ClipboardList } from 'lucide-react';
import { PageHeader, PageTabs } from '../components/ui';
import Tickets from './Tickets';
import Instalaciones from './Instalaciones';

export default function SoporteInstalaciones() {
  const location = useLocation();
  const navigate = useNavigate();

  const tabActiva = location.pathname === '/instalaciones' ? 'instalaciones' : 'tickets';

  const cambiarTab = (id) => {
    if (id === 'instalaciones') navigate('/instalaciones');
    else navigate('/tickets');
  };

  return (
    <div className="space-y-5">
      <PageHeader title="Tickets e Instalaciones" icon={Wrench} />

      <PageTabs
        activeTab={tabActiva}
        onTabChange={cambiarTab}
        tabs={[
          { id: 'tickets', label: 'Tickets de Soporte', icon: Wrench },
          { id: 'instalaciones', label: 'Instalaciones', icon: ClipboardList },
        ]}
      />

      {tabActiva === 'tickets' && <Tickets embedded />}
      {tabActiva === 'instalaciones' && <Instalaciones embedded />}
    </div>
  );
}
