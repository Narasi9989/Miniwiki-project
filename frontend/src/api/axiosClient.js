import axios from 'axios';

const TOKEN_KEY = 'miniwiki.token';
const REFRESH_TOKEN_KEY = 'miniwiki.refreshToken';

export const tokenStorage = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token) => localStorage.setItem(TOKEN_KEY, token),
  getRefresh: () => localStorage.getItem(REFRESH_TOKEN_KEY),
  setRefresh: (token) => localStorage.setItem(REFRESH_TOKEN_KEY, token),
  clear: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  },
};

export const UNAUTHORIZED_EVENT = 'miniwiki:unauthorized';

const AUTH_ENDPOINTS_WITHOUT_RETRY = ['/auth/login', '/auth/register', '/auth/refresh'];

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '/api',
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' },
});

apiClient.interceptors.request.use((config) => {
  const token = tokenStorage.get();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Multiple requests can 401 around the same moment (e.g. a page firing several API calls at
// once); share a single in-flight refresh so only one /auth/refresh call is ever made.
let refreshPromise = null;

function performRefresh() {
  if (!refreshPromise) {
    const refreshToken = tokenStorage.getRefresh();
    refreshPromise = axios
      .post(`${apiClient.defaults.baseURL}/auth/refresh`, { refresh_token: refreshToken })
      .then(({ data }) => {
        tokenStorage.set(data.access_token);
        tokenStorage.setRefresh(data.refresh_token);
        return data.access_token;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const status = error.response?.status;
    const url = error.config?.url || '';
    const isAuthEndpoint = AUTH_ENDPOINTS_WITHOUT_RETRY.some((path) => url.includes(path));

    if (status === 401 && !isAuthEndpoint && tokenStorage.getRefresh() && !error.config._retried) {
      try {
        const newAccessToken = await performRefresh();
        error.config._retried = true;
        error.config.headers.Authorization = `Bearer ${newAccessToken}`;
        return apiClient.request(error.config);
      } catch {
        tokenStorage.clear();
        window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
        return Promise.reject(error);
      }
    }

    if (status === 401 && !isAuthEndpoint && tokenStorage.get()) {
      tokenStorage.clear();
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    }
    return Promise.reject(error);
  },
);

/** Remove empty values so they are not sent as query params. */
export function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ''),
  );
}

/** Extract a human readable message from an API error. */
export function getErrorMessage(error, fallback = 'Something went wrong. Please try again.') {
  if (!error) return fallback;
  if (error.code === 'ECONNABORTED') return 'The request timed out. Please try again.';
  if (!error.response) return 'Unable to reach the server. Is the backend running on port 8000?';
  const data = error.response.data;
  if (typeof data?.detail === 'string') return data.detail;
  if (Array.isArray(data?.detail) && data.detail[0]?.msg) return data.detail[0].msg;
  return fallback;
}

/** Map validation errors to a { field: message } object. */
export function getFieldErrors(error) {
  const errors = error?.response?.data?.errors;
  if (!Array.isArray(errors)) return {};
  return errors.reduce((acc, item) => {
    const key = (item.field || '').split('.')[0];
    if (key && !acc[key]) acc[key] = item.message;
    return acc;
  }, {});
}

export default apiClient;
