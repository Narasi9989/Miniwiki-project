import apiClient from '../api/axiosClient';
import { ENDPOINTS } from '../api/endpoints';

export const dashboardService = {
  async stats() {
    const { data } = await apiClient.get(ENDPOINTS.dashboard.stats);
    return data;
  },
};
