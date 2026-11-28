'use client';

import { useState, useEffect } from 'react';
import {
  Plus, Edit2, Trash2, Save, X, ExternalLink, Linkedin,
  Loader2, AlertCircle, CheckCircle, ChevronDown, ChevronUp
} from 'lucide-react';
import { settingsApi, PlatformChannelResponse, PlatformChannelCreate, PlatformChannelUpdate } from '@/lib/api';

interface PlatformChannelsManagerProps {
  initialChannels?: PlatformChannelResponse[];
}

const PLATFORM_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  LINKEDIN: Linkedin,
  DEFAULT: ExternalLink,
};

export function PlatformChannelsManager({ initialChannels }: PlatformChannelsManagerProps) {
  const [channels, setChannels] = useState<PlatformChannelResponse[]>(initialChannels || []);
  const [loading, setLoading] = useState(!initialChannels);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [pageSize] = useState(10);
  const [filterPlatform, setFilterPlatform] = useState('');
  const [filterActive, setFilterActive] = useState<'all' | 'true' | 'false'>('all');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());
  const [formData, setFormData] = useState<Partial<PlatformChannelCreate>>({
    platform: 'LINKEDIN',
    name: '',
    url: '',
    profile_url: '',
    link_allowed: true,
    daily_limit: 5,
    anti_spam_notes: '',
    offer_ids: [],
    agent_ids: [],
    is_active: true,
    metadata: {},
    saved_posts_ref_url: '',
  });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const fetchChannels = async () => {
    try {
      setLoading(true);
      const result = await settingsApi.listPlatformChannels({
        platform: filterPlatform || undefined,
        is_active: filterActive === 'all' ? undefined : filterActive === 'true',
        limit: pageSize,
        offset: page * pageSize,
      });
      setChannels(result.channels);
      setTotal(result.total);
    } catch (err) {
      setMessage({ type: 'error', text: 'Erro ao carregar canais' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchChannels();
  }, [page, filterPlatform, filterActive]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSaving(true);
      const payload: PlatformChannelCreate = {
        platform: formData.platform || 'LINKEDIN',
        name: formData.name || '',
        url: formData.url || '',
        profile_url: formData.profile_url,
        link_allowed: formData.link_allowed ?? true,
        daily_limit: formData.daily_limit ?? 5,
        anti_spam_notes: formData.anti_spam_notes,
        offer_ids: formData.offer_ids || [],
        agent_ids: formData.agent_ids || [],
        is_active: formData.is_active ?? true,
        metadata: formData.metadata || {},
        saved_posts_ref_url: formData.saved_posts_ref_url,
      };
      const result = await settingsApi.createPlatformChannel(payload);
      setChannels([result, ...channels]);
      setTotal(total + 1);
      setShowCreate(false);
      resetForm();
      setMessage({ type: 'success', text: 'Canal criado com sucesso' });
    } catch (err) {
      setMessage({ type: 'error', text: 'Erro ao criar canal' });
    } finally {
      setSaving(false);
    }
  };

  const handleUpdate = async (id: string) => {
    const channel = channels.find(c => c.id === id);
    if (!channel) return;
    try {
      setSaving(true);
      const payload: PlatformChannelUpdate = {
        name: formData.name,
        url: formData.url,
        profile_url: formData.profile_url,
        link_allowed: formData.link_allowed,
        daily_limit: formData.daily_limit,
        anti_spam_notes: formData.anti_spam_notes,
        offer_ids: formData.offer_ids,
        agent_ids: formData.agent_ids,
        is_active: formData.is_active,
        metadata: formData.metadata,
        saved_posts_ref_url: formData.saved_posts_ref_url,
      };
      const result = await settingsApi.updatePlatformChannel(id, payload);
      setChannels(channels.map(c => c.id === id ? result : c));
      setEditingId(null);
      setMessage({ type: 'success', text: 'Canal atualizado com sucesso' });
    } catch (err) {
      setMessage({ type: 'error', text: 'Erro ao atualizar canal' });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Tem certeza que deseja desativar este canal?')) return;
    try {
      setSaving(true);
      await settingsApi.deletePlatformChannel(id);
      setChannels(channels.map(c => c.id === id ? { ...c, is_active: false } : c));
      setMessage({ type: 'success', text: 'Canal desativado' });
    } catch (err) {
      setMessage({ type: 'error', text: 'Erro ao desativar canal' });
    } finally {
      setSaving(false);
    }
  };

  const startEdit = (channel: PlatformChannelResponse) => {
    setEditingId(channel.id);
    setFormData({
      platform: channel.platform,
      name: channel.name,
      url: channel.url,
      profile_url: channel.profile_url || '',
      link_allowed: channel.link_allowed,
      daily_limit: channel.daily_limit,
      anti_spam_notes: channel.anti_spam_notes || '',
      offer_ids: channel.offer_ids || [],
      agent_ids: channel.agent_ids || [],
      is_active: channel.is_active,
      metadata: channel.metadata || {},
      saved_posts_ref_url: (channel.metadata?.saved_posts_ref_url as string) || '',
    });
  };

  const cancelEdit = () => {
    setEditingId(null);
    resetForm();
  };

  const resetForm = () => {
    setFormData({
      platform: 'LINKEDIN',
      name: '',
      url: '',
      profile_url: '',
      link_allowed: true,
      daily_limit: 5,
      anti_spam_notes: '',
      offer_ids: [],
      agent_ids: [],
      is_active: true,
      metadata: {},
      saved_posts_ref_url: '',
    });
  };

  const toggleExpand = (id: string) => {
    setExpandedIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleMultiSelect = (field: 'offer_ids' | 'agent_ids', value: string) => {
    const current = formData[field] || [];
    const next = current.includes(value)
      ? current.filter(v => v !== value)
      : [...current, value];
    setFormData(prev => ({ ...prev, [field]: next }));
  };

  const predefinedOffers = ['consultoria-ia-express', 'automacao-agentes', 'doacao-apoio-sistema'];
  const predefinedAgents = ['lead-attendance', 'organic-distributor', 'engagement-agent'];

  if (loading && channels.length === 0) {
    return (
      <div className="bg-white rounded-lg border border-gray-200 p-8 text-center">
        <Loader2 className="w-8 h-8 animate-spin text-blue-600 mx-auto mb-2" />
        <p className="text-gray-500">Carregando canais...</p>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-lg border border-gray-200">
      {/* Header */}
      <div className="p-4 border-b border-gray-200 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
          <ExternalLink className="w-5 h-5 text-gray-500" />
          Canais Orgânicos (Free Channels)
        </h2>
        <div className="flex items-center gap-2">
          <select
            value={filterPlatform}
            onChange={(e) => setFilterPlatform(e.target.value)}
            className="px-3 py-1 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">Todas as plataformas</option>
            <option value="LINKEDIN">LinkedIn</option>
            <option value="TWITTER">Twitter/X</option>
            <option value="TELEGRAM">Telegram</option>
            <option value="WHATSAPP">WhatsApp</option>
            <option value="INSTAGRAM">Instagram</option>
            <option value="YOUTUBE">YouTube</option>
            <option value="TIKTOK">TikTok</option>
            <option value="REDDIT">Reddit</option>
            <option value="DISCORD">Discord</option>
            <option value="SLACK">Slack</option>
            <option value="EMAIL">Email</option>
            <option value="BLOG">Blog</option>
            <option value="OTHER">Outro</option>
          </select>
          <select
            value={filterActive}
            onChange={(e) => setFilterActive(e.target.value as 'all' | 'true' | 'false')}
            className="px-3 py-1 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="all">Todos</option>
            <option value="true">Ativos</option>
            <option value="false">Inativos</option>
          </select>
          <button
            onClick={() => { setShowCreate(true); resetForm(); }}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors flex items-center gap-2"
          >
            <Plus className="w-4 h-4" />
            Novo Canal
          </button>
        </div>
      </div>

      {/* Create/Edit Modal */}
      {(showCreate || editingId) && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto">
            <div className="p-4 border-b border-gray-200 flex items-center justify-between">
              <h3 className="text-lg font-semibold">{editingId ? 'Editar Canal' : 'Novo Canal'}</h3>
              <button onClick={() => { setShowCreate(false); setEditingId(null); resetForm(); }} className="p-1 hover:bg-gray-100 rounded">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={editingId ? () => handleUpdate(editingId) : handleCreate} className="p-4 space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Plataforma</label>
                  <select
                    value={formData.platform}
                    onChange={(e) => setFormData(prev => ({ ...prev, platform: e.target.value }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                    disabled={editingId}
                  >
                    <option value="LINKEDIN">LinkedIn</option>
                    <option value="TWITTER">Twitter/X</option>
                    <option value="TELEGRAM">Telegram</option>
                    <option value="WHATSAPP">WhatsApp</option>
                    <option value="INSTAGRAM">Instagram</option>
                    <option value="YOUTUBE">YouTube</option>
                    <option value="TIKTOK">TikTok</option>
                    <option value="REDDIT">Reddit</option>
                    <option value="DISCORD">Discord</option>
                    <option value="SLACK">Slack</option>
                    <option value="EMAIL">Email</option>
                    <option value="BLOG">Blog</option>
                    <option value="OTHER">Outro</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Nome do Canal</label>
                  <input
                    type="text"
                    value={formData.name}
                    onChange={(e) => setFormData(prev => ({ ...prev, name: e.target.value }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                    placeholder="Ex: Perfil LinkedIn Oficial"
                    required
                  />
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">URL do Canal</label>
                <input
                  type="url"
                  value={formData.url}
                  onChange={(e) => setFormData(prev => ({ ...prev, url: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                  placeholder="https://www.linkedin.com/in/alam-saldivar-izaguirre-25943823/"
                  required
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">URL do Perfil (opcional)</label>
                <input
                  type="url"
                  value={formData.profile_url}
                  onChange={(e) => setFormData(prev => ({ ...prev, profile_url: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                  placeholder="https://www.linkedin.com/in/alam-saldivar-izaguirre-25943823/"
                />
              </div>

              {formData.platform === 'LINKEDIN' && (
                <div className="bg-blue-50 border border-blue-200 rounded-lg p-3">
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Referência Saved Posts (LinkedIn)
                  </label>
                  <input
                    type="url"
                    value={formData.saved_posts_ref_url}
                    onChange={(e) => setFormData(prev => ({ ...prev, saved_posts_ref_url: e.target.value }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                    placeholder="https://www.linkedin.com/my-items/saved-posts/"
                  />
                  <p className="text-xs text-blue-800 mt-1">
                    Área interna de itens salvos do LinkedIn. O alcance/vendas acontecem via publicações no feed do perfil, interações e conversas diretas.
                  </p>
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Limite Diário</label>
                  <input
                    type="number"
                    min="1"
                    max="100"
                    value={formData.daily_limit}
                    onChange={(e) => setFormData(prev => ({ ...prev, daily_limit: parseInt(e.target.value) || 5 }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
                <div className="flex items-end">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={formData.link_allowed}
                      onChange={(e) => setFormData(prev => ({ ...prev, link_allowed: e.target.checked }))}
                      className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                    />
                    <span className="text-sm text-gray-700">Links permitidos</span>
                  </label>
                </div>
                <div className="flex items-end">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={formData.is_active}
                      onChange={(e) => setFormData(prev => ({ ...prev, is_active: e.target.checked }))}
                      className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                    />
                    <span className="text-sm text-gray-700">Ativo</span>
                  </label>
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Notas Anti-Spam</label>
                <textarea
                  value={formData.anti_spam_notes}
                  onChange={(e) => setFormData(prev => ({ ...prev, anti_spam_notes: e.target.value }))}
                  rows={2}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                  placeholder="Regras de frequência, horários, etc."
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">Ofertas Vinculadas</label>
                <div className="flex flex-wrap gap-2">
                  {predefinedOffers.map(offer => (
                    <label key={offer} className="inline-flex items-center gap-1 px-3 py-1 border rounded-full text-sm cursor-pointer hover:bg-gray-50">
                      <input
                        type="checkbox"
                        checked={formData.offer_ids?.includes(offer)}
                        onChange={(e) => handleMultiSelect('offer_ids', offer)}
                        className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                      />
                      {offer}
                    </label>
                  ))}
                </div>
                <p className="text-xs text-gray-500 mt-1">Deixe vazio para permitir todas as ofertas</p>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">Agentes Permitidos</label>
                <div className="flex flex-wrap gap-2">
                  {predefinedAgents.map(agent => (
                    <label key={agent} className="inline-flex items-center gap-1 px-3 py-1 border rounded-full text-sm cursor-pointer hover:bg-gray-50">
                      <input
                        type="checkbox"
                        checked={formData.agent_ids?.includes(agent)}
                        onChange={(e) => handleMultiSelect('agent_ids', agent)}
                        className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                      />
                      {agent}
                    </label>
                  ))}
                </div>
                <p className="text-xs text-gray-500 mt-1">Deixe vazio para permitir todos os agentes</p>
              </div>

              <div className="flex justify-end gap-2 pt-4 border-t border-gray-200">
                <button
                  type="button"
                  onClick={() => { setShowCreate(false); setEditingId(null); resetForm(); }}
                  className="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-colors"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 transition-colors flex items-center gap-2"
                >
                  {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                  {editingId ? 'Atualizar' : 'Criar'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Channels List */}
      <div className="divide-y divide-gray-200">
        {channels.length === 0 ? (
          <div className="p-8 text-center text-gray-500">
            <ExternalLink className="w-12 h-12 mx-auto text-gray-300 mb-2" />
            <p>Nenhum canal encontrado</p>
            <button
              onClick={() => { setShowCreate(true); resetForm(); }}
              className="mt-2 text-blue-600 hover:underline text-sm"
            >
              Criar primeiro canal
            </button>
          </div>
        ) : (
          channels.map(channel => {
            const isExpanded = expandedIds.has(channel.id);
            const PlatformIcon = PLATFORM_ICONS[channel.platform] || PLATFORM_ICONS.DEFAULT;
            const isLinkedIn = channel.platform === 'LINKEDIN';

            return (
              <div key={channel.id} className="p-4 hover:bg-gray-50 transition-colors">
                <div className="flex items-start justify-between gap-4">
                  <div className="flex items-center gap-3 flex-1 min-w-0">
                    <div className="p-2 bg-blue-100 rounded-lg">
                      <PlatformIcon className="w-5 h-5 text-blue-600" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <h3 className="font-medium text-gray-900 truncate">{channel.name}</h3>
                        <span className={`px-2 py-0.5 text-xs rounded-full ${
                          channel.is_active ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-600'
                        }`}>
                          {channel.is_active ? 'Ativo' : 'Inativo'}
                        </span>
                        {channel.link_allowed && (
                          <span className="px-2 py-0.5 text-xs rounded-full bg-blue-100 text-blue-800">
                            Links OK
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-gray-500 truncate">{channel.url}</p>
                      {channel.profile_url && (
                        <p className="text-xs text-gray-400 truncate">Perfil: {channel.profile_url}</p>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => toggleExpand(channel.id)}
                      className="p-1 hover:bg-gray-100 rounded"
                    >
                      {isExpanded ? <ChevronUp className="w-5 h-5" /> : <ChevronDown className="w-5 h-5" />}
                    </button>
                    {!editingId && (
                      <>
                        <button
                          onClick={() => startEdit(channel)}
                          className="p-1 hover:bg-gray-100 rounded text-gray-600 hover:text-blue-600"
                          title="Editar"
                        >
                          <Edit2 className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => handleDelete(channel.id)}
                          className="p-1 hover:bg-gray-100 rounded text-gray-600 hover:text-red-600"
                          title="Desativar"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {isExpanded && (
                  <div className="mt-4 pt-4 border-t border-gray-100 space-y-3">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-sm">
                      <div className="bg-gray-50 rounded p-3">
                        <p className="text-gray-500">Limite Diário</p>
                        <p className="font-medium">{channel.daily_limit}</p>
                      </div>
                      <div className="bg-gray-50 rounded p-3">
                        <p className="text-gray-500">Ofertas</p>
                        <p className="font-medium">{channel.offer_ids?.length || 'Todas'}</p>
                      </div>
                      <div className="bg-gray-50 rounded p-3">
                        <p className="text-gray-500">Agentes</p>
                        <p className="font-medium">{channel.agent_ids?.length || 'Todos'}</p>
                      </div>
                    </div>

                    {channel.anti_spam_notes && (
                      <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-3">
                        <p className="text-sm text-yellow-800 flex items-center gap-1">
                          <AlertCircle className="w-4 h-4" />
                          <strong>Notas Anti-Spam:</strong> {channel.anti_spam_notes}
                        </p>
                      </div>
                    )}

                    {isLinkedIn && channel.metadata?.saved_posts_ref_url && (
                      <div className="bg-blue-50 border border-blue-200 rounded-lg p-3">
                        <p className="text-sm text-blue-800 flex items-center gap-1">
                          <Linkedin className="w-4 h-4" />
                          <strong>Saved Posts Ref:</strong>{' '}
                          <a
                            href={channel.metadata.saved_posts_ref_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="underline hover:text-blue-600"
                          >
                            {channel.metadata.saved_posts_ref_url}
                          </a>
                        </p>
                        <p className="text-xs text-blue-700 mt-1">
                          Área interna de itens salvos. Alcance/vendas via feed do perfil, interações e DMs.
                        </p>
                      </div>
                    )}

                    {Object.keys(channel.metadata || {}).length > 0 && (
                      <details className="text-sm">
                        <summary className="text-gray-500 cursor-pointer">Metadados (JSON)</summary>
                        <pre className="mt-2 p-2 bg-gray-100 rounded text-xs overflow-x-auto">
                          {JSON.stringify(channel.metadata, null, 2)}
                        </pre>
                      </details>
                    )}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Pagination */}
      {total > pageSize && (
        <div className="p-4 border-t border-gray-200 flex items-center justify-between">
          <p className="text-sm text-gray-500">
            Mostrando {page * pageSize + 1} a {Math.min((page + 1) * pageSize, total)} de {total}
          </p>
          <div className="flex gap-2">
            <button
              onClick={() => setPage(p => p - 1)}
              disabled={page === 0}
              className="px-3 py-1 border border-gray-300 rounded disabled:opacity-50"
            >
              Anterior
            </button>
            <button
              onClick={() => setPage(p => p + 1)}
              disabled={(page + 1) * pageSize >= total}
              className="px-3 py-1 border border-gray-300 rounded disabled:opacity-50"
            >
              Próxima
            </button>
          </div>
        </div>
      )}

      {message && (
        <div className={`fixed bottom-4 right-4 z-50 p-4 rounded-lg shadow-lg flex items-center gap-2 ${
          message.type === 'success' ? 'bg-green-600 text-white' : 'bg-red-600 text-white'
        }`}>
          {message.type === 'success' ? <CheckCircle className="w-5 h-5" /> : <AlertCircle className="w-5 h-5" />}
          <span>{message.text}</span>
        </div>
      )}
    </div>
  );
}