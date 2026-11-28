import { useEffect, useState } from 'react';
import { fetchConfigStatus, fetchHealth } from '../services/api';

export function useSystemStatus() {
  const [status, setStatus] = useState({
    loading: true,
    connected: false,
    health: null,
    config: null,
    error: null,
  });

  useEffect(() => {
    let active = true;

    async function loadStatus() {
      try {
        const [healthData, configData] = await Promise.all([
          fetchHealth(),
          fetchConfigStatus(),
        ]);
        if (!active) return;
        setStatus({
          loading: false,
          connected: true,
          health: healthData,
          config: configData,
          error: null,
        });
      } catch (err) {
        if (!active) return;
        setStatus({
          loading: false,
          connected: false,
          health: null,
          config: null,
          error: err?.message || 'Backend unavailable',
        });
      }
    }

    loadStatus();
    return () => {
      active = false;
    };
  }, []);

  return status;
}
