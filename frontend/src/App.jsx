import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { LanguageProvider } from './context/LanguageContext';
import { useSystemStatus } from './hooks/useSystemStatus';
import MainLayout from './layouts/MainLayout';
import ElderHomePage from './pages/ElderHomePage';
import FamilyDashboardPage from './pages/FamilyDashboardPage';
import HomePage from './pages/HomePage';
import LoginPage from './pages/LoginPage';
import RegisterPage from './pages/RegisterPage';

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
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
      </Routes>
    </MainLayout>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <LanguageProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </LanguageProvider>
    </AuthProvider>
  );
}
