import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { LanguageProvider } from './context/LanguageContext';
import { useSystemStatus } from './hooks/useSystemStatus';
import MainLayout from './layouts/MainLayout';
import ElderHomePage from './pages/ElderHomePage';
import FamilyDashboardPage from './pages/FamilyDashboardPage';
import HomePage from './pages/HomePage';

function AppRoutes() {
  const systemStatus = useSystemStatus();
  const isDemoMode = systemStatus.config?.demo_mode ?? true;

  return (
    <MainLayout isDemoMode={isDemoMode}>
      <Routes>
        <Route path="/" element={<HomePage systemStatus={systemStatus} />} />
        <Route path="/elder" element={<ElderHomePage />} />
        <Route
          path="/family"
          element={<FamilyDashboardPage systemStatus={systemStatus} />}
        />
      </Routes>
    </MainLayout>
  );
}

export default function App() {
  return (
    <LanguageProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </LanguageProvider>
  );
}
