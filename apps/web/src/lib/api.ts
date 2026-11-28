import axios, { AxiosInstance, AxiosError } from 'axios';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export const api: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    const message = error.response?.data?.detail || error.message;
    console.error('API Error:', message);
    return Promise.reject(error);
  }
);

// Types
export interface PixKeyResponse {
  pix_key: string;
  source: 'env' | 'runtime';
  usage: string;
  updated_at?: string;
  warning?: string;
}

export interface PixKeyUpdateRequest {
  pix_key: string;
  usage?: string;
}

export interface PlatformChannelBase {
  platform: string;
  name: string;
  url: string;
  profile_url?: string;
  link_allowed?: boolean;
  daily_limit?: number;
  anti_spam_notes?: string;
  offer_ids?: string[];
  agent_ids?: string[];
  is_active?: boolean;
  metadata?: Record<string, any>;
  saved_posts_ref_url?: string;
}

export interface PlatformChannelCreate extends PlatformChannelBase {}

export interface PlatformChannelUpdate {
  name?: string;
  url?: string;
  profile_url?: string;
  link_allowed?: boolean;
  daily_limit?: number;
  anti_spam_notes?: string;
  offer_ids?: string[];
  agent_ids?: string[];
  is_active?: boolean;
  metadata?: Record<string, any>;
  saved_posts_ref_url?: string;
}

export interface PlatformChannelResponse extends PlatformChannelBase {
  id: string;
  offer_ids: string[];
  agent_ids: string[];
  metadata: Record<string, any>;
  created_at: string;
  updated_at: string;
}

export interface PlatformChannelsListResponse {
  total: number;
  limit: number;
  offset: number;
  channels: PlatformChannelResponse[];
}

export interface PixPaymentConfirmRequest {
  order_id?: string;
  idempotency_key?: string;
  lead_id?: string;
  offer_id: string;
  context_version?: string;
  publication_id?: string;
  channel: string;
  acquisition_type: 'ORGANIC' | 'PAID';
  gross_amount: number;
  net_amount?: number;
  pix_key_used?: string;
  notes?: string;
}

export interface PixPaymentConfirmResponse {
  confirmed: boolean;
  idempotent_replay: boolean;
  order: {
    order_id: string;
    idempotency_key: string;
    lead_id?: string;
    offer_id: string;
    context_version?: string;
    publication_id?: string;
    channel: string;
    acquisition_type: string;
    gross_amount: number;
    net_amount: number;
    pix_key_used: string;
    status: string;
    paid_at: string;
  };
}

export interface OrganicPerformanceResponse {
  window_days: number;
  include_donations_in_ranking: boolean;
  commercial_summary: {
    orders_count: number;
    net_revenue: number;
  };
  donations_summary: {
    donations_count: number;
    net_amount: number;
  };
  total_organic_net_revenue: number;
  orders_considered: number;
}

export interface ActiveContextResponse {
  context_version: string;
  context_payload: {
    guardrails?: {
      min_net_margin_pct?: number;
      max_cac_payback_days?: number;
    };
    organic_config?: {
      channels?: string[];
      max_posts_per_cycle?: number;
      max_replies_per_cycle?: number;
      communities?: string[];
    };
    agent_runtime_config?: {
      tone_guidelines?: Record<string, any>;
    };
    scripts?: Record<string, any>;
  };
  valid_for_date: string;
}

// Cakto Types
export interface CaktoConfigBase {
  api_token: string;
  account_email: string;
  webhook_secret?: string;
  auto_sync_products: boolean;
  sync_interval_hours: number;
  default_commission_pct: number;
  is_active: boolean;
}

export interface CaktoConfigCreate extends CaktoConfigBase {}

export interface CaktoConfigUpdate {
  api_token?: string;
  account_email?: string;
  webhook_secret?: string;
  auto_sync_products?: boolean;
  sync_interval_hours?: number;
  default_commission_pct?: number;
  is_active?: boolean;
}

export interface CaktoConfigResponse {
  id: string;
  api_token: string;
  account_email: string;
  webhook_secret?: string;
  auto_sync_products: boolean;
  sync_interval_hours: number;
  default_commission_pct: number;
  is_active: boolean;
  last_sync_at?: string;
  products_synced: number;
  created_at: string;
  updated_at: string;
}

export interface CaktoConfigsListResponse {
  total: number;
  limit: number;
  offset: number;
  configs: CaktoConfigResponse[];
}

export interface CaktoProduct {
  product_id: string;
  name: string;
  description?: string;
  price: number;
  commission_pct: number;
  currency: string;
  status: string;
  sales_page_url?: string;
  checkout_url?: string;
  created_at: string;
  updated_at: string;
}

export interface CaktoProductsListResponse {
  total: number;
  limit: number;
  offset: number;
  products: CaktoProduct[];
}

export interface CaktoSyncResponse {
  success: boolean;
  products_found: number;
  products_created: number;
  products_updated: number;
  products_errors: number;
  errors: string[];
  synced_at: string;
}

// API Functions
export const settingsApi = {
  getPixKey: () => api.get<PixKeyResponse>('/v1/settings/pix').then(r => r.data),
  updatePixKey: (data: PixKeyUpdateRequest) => api.put<PixKeyResponse>('/v1/settings/pix', data).then(r => r.data),

  listPlatformChannels: (params?: { platform?: string; is_active?: boolean; limit?: number; offset?: number }) =>
    api.get<PlatformChannelsListResponse>('/v1/settings/platforms', { params }).then(r => r.data),

  getPlatformChannel: (id: string) =>
    api.get<PlatformChannelResponse>(`/v1/settings/platforms/${id}`).then(r => r.data),

  createPlatformChannel: (data: PlatformChannelCreate) =>
    api.post<PlatformChannelResponse>('/v1/settings/platforms', data).then(r => r.data),

  updatePlatformChannel: (id: string, data: PlatformChannelUpdate) =>
    api.patch<PlatformChannelResponse>(`/v1/settings/platforms/${id}`, data).then(r => r.data),

  deletePlatformChannel: (id: string) =>
    api.delete(`/v1/settings/platforms/${id}`).then(r => r.data),

  getActiveChannelsForAgent: (params?: { agent_id?: string; offer_id?: string }) =>
    api.get<{ channels: PlatformChannelResponse[] }>('/v1/settings/platforms/active/for-agent', { params }).then(r => r.data),

  // Cakto Integration
  listCaktoConfigs: (params?: { is_active?: boolean; limit?: number; offset?: number }) =>
    api.get<CaktoConfigsListResponse>('/v1/settings/cakto', { params }).then(r => r.data),

  getCaktoConfig: (id: string) =>
    api.get<CaktoConfigResponse>(`/v1/settings/cakto/${id}`).then(r => r.data),

  createCaktoConfig: (data: CaktoConfigCreate) =>
    api.post<CaktoConfigResponse>('/v1/settings/cakto', data).then(r => r.data),

  updateCaktoConfig: (id: string, data: CaktoConfigUpdate) =>
    api.patch<CaktoConfigResponse>(`/v1/settings/cakto/${id}`, data).then(r => r.data),

  deleteCaktoConfig: (id: string) =>
    api.delete(`/v1/settings/cakto/${id}`).then(r => r.data),

  syncCaktoProducts: (configId?: string) =>
    api.post<CaktoSyncResponse>('/v1/cakto/sync', null, { params: { config_id: configId } }).then(r => r.data),

  listCaktoProducts: (params?: { config_id?: string; status?: string; is_synced_to_offers?: boolean; limit?: number; offset?: number }) =>
    api.get<CaktoProductsListResponse>('/v1/cakto/products', { params }).then(r => r.data),
};

export const paymentsApi = {
  confirmPixPayment: (data: PixPaymentConfirmRequest) =>
    api.post<PixPaymentConfirmResponse>('/v1/payments/pix/confirm', data).then(r => r.data),
};

export const organicApi = {
  getPerformance: (days = 7, includeDonations = false) =>
    api.get<OrganicPerformanceResponse>('/v1/organic/performance', {
      params: { days, include_donations: includeDonations },
    }).then(r => r.data),
};

export const contextApi = {
  getActive: () => api.get<ActiveContextResponse>('/v1/context/active').then(r => r.data),
};

export default api;