// Pantalla unificada de respaldos automáticos de Base de Datos y MikroTik.
import React, { useState, useEffect } from 'react';
import { Database, Router } from 'lucide-react';
import api from '../services/api';
import { PageHeader, PageTabs } from '../components/ui';
import TabRespaldosBD from '../components/configuracion/TabRespaldosBD';
import TabRespaldosMikrotik from '../components/red/TabRespaldosMikrotik';

// Permite alternar entre respaldos de la base de datos y de los routers MikroTik.
export default function Respaldos() {
  const [tabActiva, setTabActiva] = useState('bd');
  const [routers, setRouters] = useState([]);

  useEffect(() => {
    let activo = true;
    api
      .get('/routers')
      .then((res) => {
        if (activo) setRouters(res.data || []);
      })
      .catch(() => {});
    return () => {
      activo = false;
    };
  }, []);

  return (
    <div className="space-y-5">
      <PageHeader title="Respaldos" icon={Database} />

      <PageTabs
        activeTab={tabActiva}
        onTabChange={setTabActiva}
        tabs={[
          { id: 'bd', label: 'Base de Datos', icon: Database },
          { id: 'mikrotik', label: 'MikroTik', icon: Router },
        ]}
      />

      {tabActiva === 'bd' && <TabRespaldosBD embedded />}
      {tabActiva === 'mikrotik' && <TabRespaldosMikrotik routers={routers} />}
    </div>
  );
}
