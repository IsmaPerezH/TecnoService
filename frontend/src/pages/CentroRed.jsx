import React from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Network, Router, Radio } from 'lucide-react';
import { PageHeader, PageTabs } from '../components/ui';
import MikroTikView from './MikroTikView';
import DiagramaTopologiaRed from '../components/red/DiagramaTopologiaRed';
import RouteresAdmin from './RouteresAdmin';

export default function CentroRed() {
  const location = useLocation();
  const navigate = useNavigate();

  const path = location.pathname;
  const tabActiva =
    path === '/topologia' ? 'topologia' : path === '/routers' ? 'routers' : 'mikrotik';

  const cambiarTab = (id) => {
    if (id === 'topologia') navigate('/topologia');
    else if (id === 'routers') navigate('/routers');
    else navigate('/mikrotik');
  };

  return (
    <div className="space-y-5">
      <PageHeader title="Red y MikroTik" icon={Network} />

      <PageTabs
        activeTab={tabActiva}
        onTabChange={cambiarTab}
        tabs={[
          { id: 'mikrotik', label: 'MikroTik y Colas', icon: Router },
          { id: 'topologia', label: 'Topología', icon: Network },
          { id: 'routers', label: 'Routers y Antenas', icon: Radio },
        ]}
      />

      {tabActiva === 'mikrotik' && <MikroTikView embedded />}
      {tabActiva === 'topologia' && <DiagramaTopologiaRed embedded />}
      {tabActiva === 'routers' && <RouteresAdmin embedded />}
    </div>
  );
}
