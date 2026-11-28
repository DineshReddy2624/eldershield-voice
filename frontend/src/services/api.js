import axios from 'axios';

export const TOKEN_STORAGE_KEY = 'eldershield_token';

const baseURL = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

export const apiClient = axios.create({
  baseURL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_STORAGE_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export async function fetchHealth() {
  const response = await apiClient.get('/api/health');
  return response.data;
}

export async function fetchConfigStatus() {
  const response = await apiClient.get('/api/config/status');
  return response.data;
}

export async function registerUser(payload) {
  const response = await apiClient.post('/api/auth/register', payload);
  return response.data;
}

export async function loginUser(payload) {
  const response = await apiClient.post('/api/auth/login', payload);
  return response.data;
}

export async function fetchCurrentUser() {
  const response = await apiClient.get('/api/auth/me');
  return response.data;
}
