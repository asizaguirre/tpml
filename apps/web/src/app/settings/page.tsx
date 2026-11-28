'use client';

import { useEffect, useState } from 'react';
import { Settings, RefreshCw, AlertCircle, CheckCircle, ExternalLink } from 'lucide-react';
import { settingsApi, PixKeyResponse, PlatformChannelResponse } from '@/lib/api';
import { PixKeyCard } from '@/components/PixKeyCard';
import { PlatformChannelsManager } from '@/components/PlatformChannelsManager';
import { CaktoSettings } from '@/components/CaktoSettings';

export default function SettingsPage() {
  const [pixKey, setPixKey] = useState<PixKeyResponse | null>(null);
  const [channels, setChannels] = useState<PlatformChannelResponse[]>([]);
  const [loadingPix, setLoadingPix] = useState(true);
  const [loadingChannels, setLoadingChannels] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [toast, setToast] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadData = async () => {
    try {
      setLoadingPix(true);
      const pix = await settingsApi.getPixKey();
      setPixKey(pix);
    } catch {
      setToast({ type: 'error', text: 'Erro ao carregar chave Pix' });
    } finally {
      setLoadingPix(false);
    }

    try {
      setLoadingChannels(true);
      const result = await settingsApi.listPlatformChannels({ limit: 50 });
      setChannels(result.channels);
    } catch {
      setToast({ type: 'error', text: 'Erro ao carregar canais' });
    } finally {
      setLoadingChannels(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleRefresh = async () => {
    setRefreshing(true);
    await loadData();
    setRefreshing(false);
    setToast({ type: 'success', text: 'Dados atualizados' });
  };

  const handlePixUpdate = (updated: PixKeyResponse) => {
    setPixKey(updated);
    setToast({ type: 'success', text: 'Chave Pix atualizada' });
  };

  const handleChannelChange = () => {
    // Refresh channels list after changes
    settingsApi.listPlatformChannels({ limit: 50 }).then(r => setChannels(r.channels));
  };

  const handleCaktoChange = () => {
    // Trigger refresh in parent if needed
  };

  return (
    <div className="min-h-screen bg-gray-50 py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-7xl mx-auto space-y-8">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-900 flex items-center gap-3">
              <Settings className="w-8 h-8 text-blue-600" />
              Configurações do Sistema
            </h1>
            <p className="mt-1 text-gray-600">
              Gerencie a chave Pix, canais orgânicos e configurações de distribuição
            </p>
          </div>
          <button
            onClick={handleRefresh}
            disabled={refreshing}
            className="px-4 py-2 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors flex items-center gap-2"
          >
            <RefreshCw className={`w-5 h-5 ${refreshing ? 'animate-spin' : ''}`} />
            Atualizar
          </button>
        </div>

        {/* Pix Key Section */}
        <section aria-labelledby="pix-key-heading">
          <div className="mb-4 flex items-center justify-between">
            <h2 id="pix-key-heading" className="text-xl font-semibold text-gray-900 flex items-center gap-2">
              Chave Pix para Recebimentos
            </h2>
            <span className="px-2 py-1 text-xs bg-blue-100 text-blue-800 rounded-full">
              Sem domínio necessário
            </span>
          </div>
          <PixKeyCard
            initialData={pixKey || undefined}
            onUpdate={handlePixUpdate}
          />
        </section>

        {/* Platform Channels Section */}
        <section aria-labelledby="channels-heading">
          <h2 id="channels-heading" className="text-xl font-semibold text-gray-900 mb-4 flex items-center gap-2">
            Canais Orgânicos (Free Channels)
          </h2>
          <p className="text-gray-600 mb-4">
            Configure canais para distribuição orgânica. A disponibilidade de publicação automática depende da integração de cada plataforma.
          </p>
          <div className="bg-white rounded-lg border border-gray-200 p-5 mb-4">
            <h3 className="font-semibold text-gray-900">Criar contas nas plataformas</h3>
            <p className="text-sm text-gray-600 mt-1 mb-4">Cadastre sua conta diretamente na plataforma. A criação da conta não conecta nem autoriza a publicação pelo sistema.</p>
            <div className="flex flex-wrap gap-3 text-sm">
              {[
                { name: 'X', href: 'https://x.com/i/flow/signup', status: 'Integração disponível' },
                { name: 'LinkedIn', href: 'https://www.linkedin.com/signup', status: 'Canal configurável' },
                { name: 'Telegram', href: 'https://telegram.org/', status: 'Notificações; criar bot separadamente' },
                { name: 'WhatsApp', href: 'https://www.whatsapp.com/', status: 'Canal configurável; sem login integrado' },
                { name: 'Discord', href: 'https://discord.com/register', status: 'Canal configurável' },
                { name: 'Slack', href: 'https://slack.com/get-started', status: 'Canal configurável' },
                { name: 'Instagram', href: 'https://www.instagram.com/accounts/emailsignup/', status: 'Canal/modelos; publicação não confirmada' },
                { name: 'YouTube', href: 'https://accounts.google.com/signup', status: 'Canal/modelos; publicação não confirmada' },
                { name: 'TikTok', href: 'https://www.tiktok.com/signup', status: 'Canal/modelos; publicação não confirmada' },
                { name: 'Reddit', href: 'https://www.reddit.com/register/', status: 'Canal/modelos; publicação não confirmada' },
              ].map((platform) => (
                <a key={platform.name} href={platform.href} target="_blank" rel="noopener noreferrer" className="inline-flex items-start gap-2 rounded-lg border border-gray-200 px-3 py-2 text-gray-800 hover:border-blue-400 hover:text-blue-700">
                  <ExternalLink className="h-3.5 w-3.5 mt-0.5 shrink-0" /><span><span className="block">{platform.name}</span><span className="block text-xs text-gray-500">{platform.status}</span></span>
                </a>
              ))}
            </div>
          </div>
          <PlatformChannelsManager
            initialChannels={channels}
            onChange={handleChannelChange}
          />
        </section>

        {/* Cakto Integration Section */}
        <section aria-labelledby="cakto-heading">
          <CaktoSettings onChange={handleCaktoChange} />
        </section>

        {/* LinkedIn Quick Access */}
        <section className="bg-gradient-to-r from-blue-600 to-blue-800 rounded-xl p-6 text-white">
          <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
            Acesso Rápido - LinkedIn Oficial
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <a
              href="https://www.linkedin.com/in/seu-perfil/"
              target="_blank"
              rel="noopener noreferrer"
              className="bg-white/10 hover:bg-white/20 rounded-lg p-4 transition-colors border border-white/20"
            >
              <div className="flex items-center gap-3">
                <svg className="w-8 h-8 text-blue-400" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"/>
                </svg>
                <div>
                  <p className="font-medium">Perfil Oficial</p>
                  <p className="text-sm opacity-80">seu-perfil</p>
                </div>
              </div>
            </a>
            <a
              href="https://www.linkedin.com/my-items/saved-posts/"
              target="_blank"
              rel="noopener noreferrer"
              className="bg-white/10 hover:bg-white/20 rounded-lg p-4 transition-colors border border-white/20"
            >
              <div className="flex items-center gap-3">
                <svg className="w-8 h-8 text-yellow-400" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M17 3H7c-1.1 0-2 .9-2 2v16l7-3 7 3V5c0-1.1-.9-2-2-2z"/>
                </svg>
                <div>
                  <p className="font-medium">Saved Posts (Curadoria)</p>
                  <p className="text-sm opacity-80">Área interna de itens salvos</p>
                </div>
              </div>
            </a>
          </div>
          <p className="mt-4 text-sm opacity-75">
            <strong>Nota:</strong> O alcance e vendas no LinkedIn acontecem via publicações no feed do perfil,
            interações nos comentários e conversas diretas (DM). O <code>saved-posts</code> é apenas referência
            de curadoria para inspiração de conteúdo.
          </p>
        </section>

        {/* Agents Dashboard Quick Access */}
        <section className="bg-gradient-to-r from-purple-600 to-purple-800 rounded-xl p-6 text-white">
          <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
            </svg>
            Painel de Agentes IA - Buyer Intent + Product Matching
          </h3>
          <p className="text-sm opacity-80 mb-4">
            Monitore em tempo real os agentes que buscam pessoas com intenção de compra no X (Twitter)
            e encontram produtos iguais/similares no Mercado Livre com links de afiliado comissionados.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <a
              href="http://localhost:8000/dashboard-agents"
              target="_blank"
              rel="noopener noreferrer"
              className="bg-white/10 hover:bg-white/20 rounded-lg p-4 transition-colors border border-white/20 flex items-center gap-3"
            >
              <div className="w-10 h-10 rounded-lg bg-purple-500 flex items-center justify-center">
                <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
              </div>
              <div>
                <p className="font-medium">Dashboard de Agentes</p>
                <p className="text-sm opacity-75">Visão geral: métricas, tweets, matches, pipeline</p>
              </div>
            </a>
            <a
              href="http://localhost:8000/dashboard"
              target="_blank"
              rel="noopener noreferrer"
              className="bg-white/10 hover:bg-white/20 rounded-lg p-4 transition-colors border border-white/20 flex items-center gap-3"
            >
              <div className="w-10 h-10 rounded-lg bg-emerald-500 flex items-center justify-center">
                <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
                </svg>
              </div>
              <div>
                <p className="font-medium">Dashboard Operacional</p>
                <p className="text-sm opacity-75">Afiliados ML, recomendações X, cliques, receita</p>
              </div>
            </a>
          </div>
          <p className="mt-4 text-sm opacity-75">
            <strong>Endpoints da API:</strong>
            <code className="block mt-1 bg-white/10 px-3 py-2 rounded text-xs">GET /v1/social/x/scan-real</code> — Busca real no X + match catálogo<br/>
            <code className="bg-white/10 px-3 py-2 rounded text-xs">POST /v1/social/x/dynamic-pipeline</code> — Pipeline dinâmico: qualquer intenção → busca ML → resposta<br/>
            <code className="bg-white/10 px-3 py-2 rounded text-xs">POST /v1/social/x/search-ml</code> — Busca direta produto no ML<br/>
            <code className="bg-white/10 px-3 py-2 rounded text-xs">GET /v1/social/x/history</code> — Histórico de tweets processados
          </p>
        </section>

        {/* Environment Variables Reference */}
        <section>
          <h3 className="text-lg font-semibold text-gray-900 mb-4">Variáveis de Ambiente Principais</h3>
          <div className="bg-white rounded-lg border border-gray-200 p-6">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-500 border-b border-gray-200">
                    <th className="pb-2 font-medium">Variável</th>
                    <th className="pb-2 font-medium">Descrição</th>
                    <th className="pb-2 font-medium">Obrigatória</th>
                    <th className="pb-2 font-medium">Exemplo / Padrão</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  <tr>
                    <td className="py-2 font-mono text-gray-900">PIX_KEY</td>
                    <td className="py-2 text-gray-600">Chave Pix para recebimentos (doações, consultorias, sistema)</td>
                    <td className="py-2"><span className="px-2 py-0.5 text-xs bg-red-100 text-red-800 rounded">Sim</span></td>
                    <td className="py-2 font-mono text-sm bg-gray-100 px-2 py-1 rounded">SEU_PIX_KEY_AQUI</td>
                  </tr>
                  <tr>
                    <td className="py-2 font-mono text-gray-900">FASTAPI_BASE_URL</td>
                    <td className="py-2 text-gray-600">URL base da API (n8n, workers)</td>
                    <td className="py-2"><span className="px-2 py-0.5 text-xs bg-green-100 text-green-800 rounded">Sim</span></td>
                    <td className="py-2 font-mono text-sm bg-gray-100 px-2 py-1 rounded">http://localhost:8000</td>
                  </tr>
                  <tr>
                    <td className="py-2 font-mono text-gray-900">NEXT_PUBLIC_API_URL</td>
                    <td className="py-2 text-gray-600">URL da API para o frontend Next.js</td>
                    <td className="py-2"><span className="px-2 py-0.5 text-xs bg-green-100 text-green-800 rounded">Sim</span></td>
                    <td className="py-2 font-mono text-sm bg-gray-100 px-2 py-1 rounded">http://localhost:8000</td>
                  </tr>
                  <tr>
                    <td className="py-2 font-mono text-gray-900">TELEGRAM_BOT_TOKEN</td>
                    <td className="py-2 text-gray-600">Token do bot Telegram para alertas do Maestro</td>
                    <td className="py-2"><span className="px-2 py-0.5 text-xs bg-yellow-100 text-yellow-800 rounded">Opcional</span></td>
                    <td className="py-2 font-mono text-sm bg-gray-100 px-2 py-1 rounded">123456:ABC-DEF...</td>
                  </tr>
                  <tr>
                    <td className="py-2 font-mono text-gray-900">TELEGRAM_CHAT_ID</td>
                    <td className="py-2 text-gray-600">Chat ID de destino dos alertas</td>
                    <td className="py-2"><span className="px-2 py-0.5 text-xs bg-yellow-100 text-yellow-800 rounded">Opcional</span></td>
                    <td className="py-2 font-mono text-sm bg-gray-100 px-2 py-1 rounded">-1001234567890</td>
                  </tr>
                  <tr>
                    <td className="py-2 font-mono text-gray-900">CRM_LEAD_STAGE_URL</td>
                    <td className="py-2 text-gray-600">Endpoint para atualizar lead para CLOSED_WON no CRM</td>
                    <td className="py-2"><span className="px-2 py-0.5 text-xs bg-yellow-100 text-yellow-800 rounded">Opcional</span></td>
                    <td className="py-2 font-mono text-sm bg-gray-100 px-2 py-1 rounded">https://api.crm.com/leads/stage</td>
                  </tr>
                  <tr>
                    <td className="py-2 font-mono text-gray-900">CRM_BEARER_TOKEN</td>
                    <td className="py-2 text-gray-600">Token de autenticação do CRM</td>
                    <td className="py-2"><span className="px-2 py-0.5 text-xs bg-yellow-100 text-yellow-800 rounded">Opcional</span></td>
                    <td className="py-2 font-mono text-sm bg-gray-100 px-2 py-1 rounded">Bearer token...</td>
                  </tr>
                  <tr>
                    <td className="py-2 font-mono text-gray-900">CHANNEL_SEND_MESSAGE_URL</td>
                    <td className="py-2 text-gray-600">Endpoint para enviar mensagem pós-Pix ao canal</td>
                    <td className="py-2"><span className="px-2 py-0.5 text-xs bg-yellow-100 text-yellow-800 rounded">Opcional</span></td>
                    <td className="py-2 font-mono text-sm bg-gray-100 px-2 py-1 rounded">https://api.canal.com/send</td>
                  </tr>
                  <tr>
                    <td className="py-2 font-mono text-gray-900">CHANNEL_API_TOKEN</td>
                    <td className="py-2 text-gray-600">Token de autenticação do conector de canal</td>
                    <td className="py-2"><span className="px-2 py-0.5 text-xs bg-yellow-100 text-yellow-800 rounded">Opcional</span></td>
                    <td className="py-2 font-mono text-sm bg-gray-100 px-2 py-1 rounded">Bearer token...</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </section>
      </div>

      {toast && (
        <div className={`fixed bottom-4 right-4 z-50 p-4 rounded-lg shadow-lg flex items-center gap-2 ${
          toast.type === 'success' ? 'bg-green-600 text-white' : 'bg-red-600 text-white'
        }`}>
          {toast.type === 'success' ? <CheckCircle className="w-5 h-5" /> : <AlertCircle className="w-5 h-5" />}
          <span>{toast.text}</span>
        </div>
      )}
    </div>
  );
}