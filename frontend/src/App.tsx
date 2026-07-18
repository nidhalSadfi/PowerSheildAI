import { Route, Routes } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Header } from './components/Header';
import { Sidebar } from './components/Sidebar';
import { DashboardPage } from './pages/DashboardPage';
import { FactoryPage } from './pages/FactoryPage';
import { MachineDetailsPage } from './pages/MachineDetailsPage';
import { PowerEventsPage } from './pages/PowerEventsPage';
import { RecoveryPage } from './pages/RecoveryPage';
import { SimulatorPage } from './pages/SimulatorPage';
import { FinancialPage } from './pages/FinancialPage';
import { IncidencePage } from './pages/IncidencePage';
import { SettingsPage } from './pages/SettingsPage';

export default function App() {
  const { t } = useTranslation();
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">{t('app.skipToContent')}</a>
      <Header />
      <div className="app-body">
        <Sidebar />
        <main id="main" className="app-main">
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/factory" element={<FactoryPage />} />
            <Route path="/machines/:machineId" element={<MachineDetailsPage />} />
            <Route path="/power" element={<PowerEventsPage />} />
            <Route path="/incidence" element={<IncidencePage />} />
            <Route path="/recovery" element={<RecoveryPage />} />
            <Route path="/simulator" element={<SimulatorPage />} />
            <Route path="/financial" element={<FinancialPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
