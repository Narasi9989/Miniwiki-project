import apiClient, { cleanParams } from '../api/axiosClient';
import { ENDPOINTS } from '../api/endpoints';

export const userService = {
  async list(params) {
    const { data } = await apiClient.get(ENDPOINTS.users.root, { params: cleanParams(params) });
    return data;
  },
  async get(id) {
    const { data } = await apiClient.get(ENDPOINTS.users.byId(id));
    return data;
  },
  async create(payload) {
    const { data } = await apiClient.post(ENDPOINTS.users.root, payload);
    return data;
  },
  async update(id, payload) {
    const { data } = await apiClient.patch(ENDPOINTS.users.byId(id), payload);
    return data;
  },
  async remove(id) {
    await apiClient.delete(ENDPOINTS.users.byId(id));
  },
};
