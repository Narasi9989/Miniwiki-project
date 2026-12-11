import apiClient from '../api/axiosClient';
import { ENDPOINTS } from '../api/endpoints';

export const collectionService = {
  async list() {
    const { data } = await apiClient.get(ENDPOINTS.collections.root);
    return data;
  },
  async get(id) {
    const { data } = await apiClient.get(ENDPOINTS.collections.byId(id));
    return data;
  },
  async create(payload) {
    const { data } = await apiClient.post(ENDPOINTS.collections.root, payload);
    return data;
  },
  async update(id, payload) {
    const { data } = await apiClient.patch(ENDPOINTS.collections.byId(id), payload);
    return data;
  },
  async remove(id) {
    await apiClient.delete(ENDPOINTS.collections.byId(id));
  },
  async addArticle(id, articleId) {
    const { data } = await apiClient.post(ENDPOINTS.collections.addArticle(id, articleId));
    return data;
  },
  async removeArticle(id, articleId) {
    const { data } = await apiClient.delete(ENDPOINTS.collections.removeArticle(id, articleId));
    return data;
  },
};
