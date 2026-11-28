import axios from 'axios';

const baseURL = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

export const apiClient = axios.create({
  baseURL,
  timeout: 8000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export async function fetchHealth() {
  const response = await apiClient.get('/api/health');
  return response.data;
}

export async function fetchConfigStatus() {
  const response = await apiClient.get('/api/config/status');
  return response.data;
}
