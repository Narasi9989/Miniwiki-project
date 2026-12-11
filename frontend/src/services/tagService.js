import apiClient, { cleanParams } from '../api/axiosClient';
import { ENDPOINTS } from '../api/endpoints';

export const tagService = {
  async list(search, limit = 100) {
    const { data } = await apiClient.get(ENDPOINTS.tags.root, { params: cleanParams({ search, limit }) });
    return data;
  },
};
