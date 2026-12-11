import apiClient, { cleanParams } from '../api/axiosClient';
import { ENDPOINTS } from '../api/endpoints';

export const categoryService = {
  async list(search) {
    const { data } = await apiClient.get(ENDPOINTS.categories.root, { params: cleanParams({ search }) });
    return data;
  },
  async get(id) {
    const { data } = await apiClient.get(ENDPOINTS.categories.byId(id));
    return data;
  },
  async create(payload) {
    const { data } = await apiClient.post(ENDPOINTS.categories.root, payload);
    return data;
  },
  async update(id, payload) {
    const { data } = await apiClient.put(ENDPOINTS.categories.byId(id), payload);
    return data;
  },
  async remove(id) {
    await apiClient.delete(ENDPOINTS.categories.byId(id));
  },
};
