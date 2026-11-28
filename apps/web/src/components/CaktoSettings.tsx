'use client';

import { useEffect, useState } from 'react';
import {
  Plus,
  RefreshCw,
  Trash2,
  Edit2,
  Eye,
  EyeOff,
  Loader2,
  AlertCircle,
  CheckCircle,
  ExternalLink,
  Database,
  Zap,
  Settings,
  Package,
} from 'lucide-react';
import { settingsApi, CaktoConfigResponse, CaktoConfigCreate, CaktoConfigUpdate, CaktoProduct, CaktoSyncResponse } from '@/lib/api';

interface CaktoSettingsProps {
  onChange?: () => void;
}

export function CaktoSettings({ onChange }: CaktoSettingsProps) {
  const [configs, setConfigs] = useState<CaktoConfigResponse[]>([]);
  const [products, setProducts] = useState<CaktoProduct[]>([]);
  const [loadingConfigs, setLoadingConfigs] = useState(true);
  const [loadingProducts, setLoadingProducts] = useState(false);
  const [syncing, setSyncing] = useState<string | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingConfig, setEditingConfig] = useState<CaktoConfigResponse | null>(null);
  const [showProductModal, setShowProductModal] = useState(false);
  const [selectedConfigProducts, setSelectedConfigProducts] = useState<CaktoProduct[]>([]);
  const [toast, setToast] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Form state for create/edit
  const [formData, setFormData] = useState<CaktoConfigCreate>({
    api_token: '',
    account_email: '',
    webhook_secret: '',
    auto_sync_products: true,
    sync_interval_hours: 6,
    default_commission_pct: 10,
    is_active: true,
  });
  const [showToken, setShowToken] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const loadConfigs = async () => {
    try {
      setLoadingConfigs(true);
      const result = await settingsApi.listCaktoConfigs({ limit: 50 });
      setConfigs(result.configs);
    } catch {
      setToast({ type: 'error', text: 'Erro ao carregar configurações Cakto' });
    } finally {
      setLoadingConfigs(false);
    }
  };

  const loadProducts = async (configId?: string) => {
    try {
      setLoadingProducts(true);
      const result = await settingsApi.listCaktoProducts({ config_id: configId, limit: 100 });
      setProducts(result.products);
      if (configId) {
        setSelectedConfigProducts(result.products);
      }
    } catch {
      setToast({ type: 'error', text: 'Erro ao carregar produtos Cakto' });
    } finally {
      setLoadingProducts(false);
    }
  };

  const handleSync = async (configId: string) => {
    try {
      setSyncing(configId);
      const result = await settingsApi.syncCaktoProducts(configId);
      if (result.success) {
        setToast({ type: 'success', text: `Sincronizado: ${result.products_found} produtos encontrados, ${result.products_created} criados, ${result.products_updated} atualizados` });
      } else {
        setToast({ type: 'error', text: `Sincronização parcial: ${result.errors.join('; ')}` });
      }
      await loadConfigs();
      await loadProducts(configId);
    } catch {
      setToast({ type: 'error', text: 'Erro ao sincronizar produtos' });
    } finally {
      setSyncing(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSubmitting(true);
      await settingsApi.createCaktoConfig(formData);
      setToast({ type: 'success', text: 'Conta Cakto cadastrada com sucesso' });
      setShowCreateModal(false);
      resetForm();
      await loadConfigs();
      onChange?.();
    } catch {
      setToast({ type: 'error', text: 'Erro ao cadastrar conta Cakto' });
    } finally {
      setSubmitting(false);
    }
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingConfig) return;
    try {
      setSubmitting(true);
      const updateData: CaktoConfigUpdate = { ...formData };
      // Don't send empty api_token to avoid overwriting
      if (!updateData.api_token) delete updateData.api_token;
      await settingsApi.updateCaktoConfig(editingConfig.id, updateData);
      setToast({ type: 'success', text: 'Conta Cakto atualizada' });
      setEditingConfig(null);
      resetForm();
      await loadConfigs();
      onChange?.();
    } catch {
      setToast({ type: 'error', text: 'Erro ao atualizar conta Cakto' });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (configId: string) => {
    if (!confirm('Tem certeza que deseja desativar esta conta Cakto?')) return;
    try {
      await settingsApi.deleteCaktoConfig(configId);
      setToast({ type: 'success', text: 'Conta Cakto desativada' });
      await loadConfigs();
      onChange?.();
    } catch {
      setToast({ type: 'error', text: 'Erro ao desativar conta Cakto' });
    }
  };

  const handleEdit = (config: CaktoConfigResponse) => {
    setEditingConfig(config);
    setFormData({
      api_token: '', // Don't pre-fill token for security
      account_email: config.account_email,
      webhook_secret: config.webhook_secret || '',
      auto_sync_products: config.auto_sync_products,
      sync_interval_hours: config.sync_interval_hours,
      default_commission_pct: config.default_commission_pct,
      is_active: config.is_active,
    });
    setShowToken(false);
  };

  const resetForm = () => {
    setFormData({
      api_token: '',
      account_email: '',
      webhook_secret: '',
      auto_sync_products: true,
      sync_interval_hours: 6,
      default_commission_pct: 10,
      is_active: true,
    });
    setShowToken(false);
  };

  const openCreateModal = () => {
    resetForm();
    setEditingConfig(null);
    setShowCreateModal(true);
  };

  useEffect(() => {
    loadConfigs();
  }, []);

  useEffect(() => {
    if (configs.length > 0) {
      loadProducts(configs[0].id);
    }
  }, [configs]);

  const activeConfig = configs.find(c => c.is_active);

  return (
    <section aria-labelledby="cakto-heading" className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 id="cakto-heading" className="text-xl font-semibold text-gray-900 flex items-center gap-2">
            <Settings className="w-6 h-6 text-purple-600" />
            Integração Cakto
          </h2>
          <p className="mt-1 text-gray-600 text-sm">
            Sincronize automaticamente seus produtos do Cakto.com.br para usar como ofertas no sistema.
            Produtos sincronizados ficam disponíveis para seleção em canais orgânicos e agentes.
          </p>
        </div>
        <button
          onClick={openCreateModal}
          disabled={loadingConfigs || submitting}
          className="px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 transition-colors flex items-center gap-2 disabled:opacity-50"
        >
          <Plus className="w-5 h-5" />
          Nova Conta Cakto
        </button>
      </div>

      {/* Stats Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white rounded-lg border border-gray-200 p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-purple-100 rounded-lg">
              <Database className="w-5 h-5 text-purple-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Contas Cadastradas</p>
              <p className="text-2xl font-bold text-gray-900">{configs.length}</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-lg border border-gray-200 p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-green-100 rounded-lg">
              <CheckCircle className="w-5 h-5 text-green-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Contas Ativas</p>
              <p className="text-2xl font-bold text-gray-900">{configs.filter(c => c.is_active).length}</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-lg border border-gray-200 p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-blue-100 rounded-lg">
              <Package className="w-5 h-5 text-blue-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Produtos Sincronizados</p>
              <p className="text-2xl font-bold text-gray-900">{products.length}</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-lg border border-gray-200 p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-orange-100 rounded-lg">
              <Zap className="w-5 h-5 text-orange-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Última Sincronização</p>
              <p className="text-sm font-medium text-gray-900">
                {activeConfig?.last_sync_at ? new Date(activeConfig.last_sync_at).toLocaleString('pt-BR') : 'Nunca'}
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Configs Table */}
      <div className="bg-white rounded-lg border border-gray-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Conta</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Auto Sync</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Intervalo</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Produtos</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Última Sync</th>
                <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Ações</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {loadingConfigs ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-gray-500">
                    <Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-gray-400" />
                    Carregando...
                  </td>
                </tr>
              ) : configs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-gray-500">
                    Nenhuma conta Cakto cadastrada. Clique em "Nova Conta Cakto" para começar.
                  </td>
                </tr>
              ) : (
                configs.map(config => (
                  <tr key={config.id} className="hover:bg-gray-50">
                    <td className="px-4 py-4">
                      <div>
                        <p className="font-medium text-gray-900">{config.account_email}</p>
                        <p className="text-xs text-gray-500 font-mono">{config.id}</p>
                      </div>
                    </td>
                    <td className="px-4 py-4">
                      <span className={`inline-flex px-2 py-1 text-xs font-medium rounded-full ${
                        config.is_active ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'
                      }`}>
                        {config.is_active ? 'Ativa' : 'Inativa'}
                      </span>
                    </td>
                    <td className="px-4 py-4">
                      <span className={`inline-flex items-center gap-1 px-2 py-1 text-xs font-medium rounded-full ${
                        config.auto_sync_products ? 'bg-blue-100 text-blue-800' : 'bg-gray-100 text-gray-800'
                      }`}>
                        {config.auto_sync_products ? (
                          <>
                            <Zap className="w-3 h-3" /> Automático
                          </>
                        ) : (
                          'Manual'
                        )}
                      </span>
                    </td>
                    <td className="px-4 py-4 text-sm text-gray-900">
                      {config.sync_interval_hours}h
                    </td>
                    <td className="px-4 py-4 text-sm text-gray-900">
                      {config.products_synced}
                    </td>
                    <td className="px-4 py-4 text-sm text-gray-500">
                      {config.last_sync_at
                        ? new Date(config.last_sync_at).toLocaleString('pt-BR')
                        : 'Nunca'}
                    </td>
                    <td className="px-4 py-4 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => handleSync(config.id)}
                          disabled={syncing === config.id}
                          className="px-3 py-1.5 text-sm bg-purple-100 text-purple-700 rounded-lg hover:bg-purple-200 transition-colors flex items-center gap-1 disabled:opacity-50"
                        >
                          {syncing === config.id ? (
                            <Loader2 className="w-4 h-4 animate-spin" />
                          ) : (
                            <RefreshCw className="w-4 h-4" />
                          )}
                          Sincronizar
                        </button>
                        <button
                          onClick={() => {
                            handleEdit(config);
                            setShowCreateModal(true);
                          }}
                          className="px-3 py-1.5 text-sm bg-blue-100 text-blue-700 rounded-lg hover:bg-blue-200 transition-colors flex items-center gap-1"
                        >
                          <Edit2 className="w-4 h-4" />
                          Editar
                        </button>
                        <button
                          onClick={() => {
                            loadProducts(config.id);
                            setShowProductModal(true);
                          }}
                          disabled={loadingProducts}
                          className="px-3 py-1.5 text-sm bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-colors flex items-center gap-1"
                        >
                          <Package className="w-4 h-4" />
                          Produtos
                        </button>
                        {!config.is_active && (
                          <button
                            onClick={() => handleDelete(config.id)}
                            className="px-3 py-1.5 text-sm bg-red-100 text-red-700 rounded-lg hover:bg-red-200 transition-colors flex items-center gap-1"
                          >
                            <Trash2 className="w-4 h-4" />
                            Remover
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Products Section */}
      {(selectedConfigProducts.length > 0 || showProductModal) && (
        <div className="bg-white rounded-lg border border-gray-200">
          <div className="px-4 py-3 border-b border-gray-200 flex items-center justify-between">
            <h3 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
              <Package className="w-5 h-5 text-purple-600" />
              Produtos Sincronizados
              {showProductModal && activeConfig && (
                <span className="text-sm font-normal text-gray-500">- {activeConfig.account_email}</span>
              )}
            </h3>
            {showProductModal && (
              <button
                onClick={() => setShowProductModal(false)}
                className="px-3 py-1.5 text-sm bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-colors"
              >
                Fechar
              </button>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Produto</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Preço</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Comissão</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Offer ID</th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Links</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {loadingProducts ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-gray-500">
                      <Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-gray-400" />
                      Carregando produtos...
                    </td>
                  </tr>
                ) : selectedConfigProducts.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-gray-500">
                      Nenhum produto sincronizado ainda. Clique em "Sincronizar" na conta desejada.
                    </td>
                  </tr>
                ) : (
                  selectedConfigProducts.map(product => (
                    <tr key={product.product_id} className="hover:bg-gray-50">
                      <td className="px-4 py-4">
                        <p className="font-medium text-gray-900">{product.name}</p>
                        {product.description && (
                          <p className="text-xs text-gray-500 line-clamp-1">{product.description}</p>
                        )}
                      </td>
                      <td className="px-4 py-4 text-sm text-gray-900">
                        {product.currency} {product.price.toLocaleString('pt-BR', { minimumFractionDigits: 2 })}
                      </td>
                      <td className="px-4 py-4 text-sm text-gray-900">
                        {product.commission_pct}%
                      </td>
                      <td className="px-4 py-4">
                        <span className={`inline-flex px-2 py-1 text-xs font-medium rounded-full ${
                          product.status === 'active' ? 'bg-green-100 text-green-800' :
                          product.status === 'inactive' ? 'bg-yellow-100 text-yellow-800' :
                          'bg-gray-100 text-gray-800'
                        }`}>
                          {product.status}
                        </span>
                      </td>
                      <td className="px-4 py-4 text-sm font-mono text-gray-500">
                        {product.product_id}
                      </td>
                      <td className="px-4 py-4 text-right">
                        <div className="flex items-center justify-end gap-2">
                          {product.sales_page_url && (
                            <a
                              href={product.sales_page_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-purple-600 hover:text-purple-800 flex items-center gap-1 text-sm"
                            >
                              <ExternalLink className="w-4 h-4" />
                              Página
                            </a>
                          )}
                          {product.checkout_url && (
                            <a
                              href={product.checkout_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-green-600 hover:text-green-800 flex items-center gap-1 text-sm"
                            >
                              <ExternalLink className="w-4 h-4" />
                              Checkout
                            </a>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Create/Edit Modal */}
      {(showCreateModal || editingConfig) && (
        <div className="fixed inset-0 z-50 overflow-y-auto">
          <div className="flex min-h-full items-center justify-center p-4">
            <div className="fixed inset-0 bg-black/50" onClick={() => { setShowCreateModal(false); setEditingConfig(null); resetForm(); }} />
            <div className="relative bg-white rounded-xl shadow-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto">
              <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
                <h3 className="text-lg font-semibold text-gray-900">
                  {editingConfig ? 'Editar Conta Cakto' : 'Nova Conta Cakto'}
                </h3>
                <button
                  onClick={() => { setShowCreateModal(false); setEditingConfig(null); resetForm(); }}
                  className="text-gray-400 hover:text-gray-600"
                >
                  <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
              <form onSubmit={editingConfig ? handleUpdate : handleCreate} className="p-6 space-y-6">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    E-mail da Conta Cakto <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="email"
                    value={formData.account_email}
                    onChange={e => setFormData({ ...formData, account_email: e.target.value })}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-transparent"
                    required
                    placeholder="seu@email.com"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Token da API Cakto <span className="text-red-500">*</span>
                  </label>
                  <div className="relative">
                    <input
                      type={showToken ? 'text' : 'password'}
                      value={formData.api_token}
                      onChange={e => setFormData({ ...formData, api_token: e.target.value })}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-transparent pr-12"
                      required={!editingConfig}
                      placeholder={editingConfig ? 'Deixe em branco para manter o atual' : 'Cole seu token da API Cakto'}
                    />
                    <button
                      type="button"
                      onClick={() => setShowToken(!showToken)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                    >
                      {showToken ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                    </button>
                  </div>
                  <p className="mt-1 text-xs text-gray-500">
                    Encontre em: Cakto → Configurações → API → Token de Acesso
                  </p>
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Webhook Secret (opcional)
                  </label>
                  <input
                    type="password"
                    value={formData.webhook_secret}
                    onChange={e => setFormData({ ...formData, webhook_secret: e.target.value })}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-transparent"
                    placeholder="Secret para validar webhooks do Cakto"
                  />
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Intervalo de Sincronização (horas)
                    </label>
                    <input
                      type="number"
                      min="1"
                      max="168"
                      value={formData.sync_interval_hours}
                      onChange={e => setFormData({ ...formData, sync_interval_hours: parseInt(e.target.value) || 6 })}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-transparent"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Comissão Padrão (%)
                    </label>
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="0.01"
                      value={formData.default_commission_pct}
                      onChange={e => setFormData({ ...formData, default_commission_pct: parseFloat(e.target.value) || 10 })}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-transparent"
                    />
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    id="auto_sync"
                    checked={formData.auto_sync_products}
                    onChange={e => setFormData({ ...formData, auto_sync_products: e.target.checked })}
                    className="w-4 h-4 text-purple-600 border-gray-300 rounded focus:ring-purple-500"
                  />
                  <label htmlFor="auto_sync" className="text-sm text-gray-700">
                    Sincronização automática de produtos
                  </label>
                </div>

                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    id="is_active"
                    checked={formData.is_active}
                    onChange={e => setFormData({ ...formData, is_active: e.target.checked })}
                    className="w-4 h-4 text-purple-600 border-gray-300 rounded focus:ring-purple-500"
                  />
                  <label htmlFor="is_active" className="text-sm text-gray-700">
                    Conta ativa
                  </label>
                </div>

                <div className="flex justify-end gap-3 pt-4 border-t border-gray-200">
                  <button
                    type="button"
                    onClick={() => { setShowCreateModal(false); setEditingConfig(null); resetForm(); }}
                    className="px-4 py-2 text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200 transition-colors"
                  >
                    Cancelar
                  </button>
                  <button
                    type="submit"
                    disabled={submitting}
                    className="px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 transition-colors disabled:opacity-50 flex items-center gap-2"
                  >
                    {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                    {editingConfig ? 'Salvar Alterações' : 'Cadastrar Conta'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}

      {/* Toast */}
      {toast && (
        <div className={`fixed bottom-4 right-4 z-50 p-4 rounded-lg shadow-lg flex items-center gap-2 ${
          toast.type === 'success' ? 'bg-green-600 text-white' : 'bg-red-600 text-white'
        }`}>
          {toast.type === 'success' ? <CheckCircle className="w-5 h-5" /> : <AlertCircle className="w-5 h-5" />}
          <span>{toast.text}</span>
        </div>
      )}
    </section>
  );
}