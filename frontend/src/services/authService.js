import apiClient from '../api/axiosClient';
import { ENDPOINTS } from '../api/endpoints';

export const authService = {
  async login(email, password) {
    const { data } = await apiClient.post(ENDPOINTS.auth.login, { email, password });
    return data;
  },
  async register(payload) {
    const { data } = await apiClient.post(ENDPOINTS.auth.register, payload);
    return data;
  },
  async me() {
    const { data } = await apiClient.get(ENDPOINTS.auth.me);
    return data;
  },
  async updateProfile(payload) {
    const { data } = await apiClient.patch(ENDPOINTS.auth.me, payload);
    return data;
  },
  async logout(refreshToken) {
    if (!refreshToken) return;
    // Best-effort: the local session is cleared regardless of whether this call succeeds.
    await apiClient.post(ENDPOINTS.auth.logout, { refresh_token: refreshToken }).catch(() => {});
  },
  async forgotPassword(email) {
    const { data } = await apiClient.post(ENDPOINTS.auth.forgotPassword, { email });
    return data;
  },
  async resetPassword(token, newPassword) {
    const { data } = await apiClient.post(ENDPOINTS.auth.resetPassword, { token, new_password: newPassword });
    return data;
  },
  async changePassword(currentPassword, newPassword) {
    const { data } = await apiClient.post(ENDPOINTS.auth.changePassword, {
      current_password: currentPassword,
      new_password: newPassword,
    });
    return data;
  },
};
