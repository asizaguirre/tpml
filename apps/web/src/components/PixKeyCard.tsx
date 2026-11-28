'use client';

import { useState } from 'react';
import { Copy, Check, AlertCircle, Info, Edit2, Lock, Unlock } from 'lucide-react';
import { settingsApi, PixKeyResponse, PixKeyUpdateRequest } from '@/lib/api';

interface PixKeyCardProps {
  initialData?: PixKeyResponse;
}

export function PixKeyCard({ initialData }: PixKeyCardProps) {
  const [data, setData] = useState<PixKeyResponse | null>(initialData || null);
  const [loading, setLoading] = useState(!initialData);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editValue, setEditValue] = useState('');
  const [editUsage, setEditUsage] = useState('donations,consulting,system_transactions');
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [copied, setCopied] = useState(false);

  const fetchData = async () => {
    try {
      setLoading(true);
      const result = await settingsApi.getPixKey();
      setData(result);
    } catch (err) {
      setMessage({ type: 'error', text: 'Erro ao carregar chave Pix' });
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async () => {
    if (!editValue.trim()) {
      setMessage({ type: 'error', text: 'Chave Pix não pode ser vazia' });
      return;
    }
    try {
      setSaving(true);
      const payload: PixKeyUpdateRequest = {
        pix_key: editValue.trim(),
        usage: editUsage.trim(),
      };
      const result = await settingsApi.updatePixKey(payload);
      setData(result);
      setEditing(false);
      setMessage({ type: 'success', text: 'Chave Pix atualizada (em memória até reinício)' });
    } catch (err) {
      setMessage({ type: 'error', text: 'Erro ao atualizar chave Pix' });
    } finally {
      setSaving(false);
    }
  };

  const handleCopy = async () => {
    if (!data) return;
    try {
      await navigator.clipboard.writeText(data.pix_key);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setMessage({ type: 'error', text: 'Erro ao copiar' });
    }
  };

  const maskKey = (key: string) => {
    if (key.length <= 8) return '•'.repeat(key.length);
    return key.slice(0, 4) + '•'.repeat(key.length - 8) + key.slice(-4);
  };

  if (loading) {
    return (
      <div className="bg-white rounded-lg border border-gray-200 p-6 animate-pulse">
        <div className="h-6 bg-gray-200 rounded w-1/4 mb-4"></div>
        <div className="h-10 bg-gray-200 rounded w-1/2"></div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="bg-white rounded-lg border border-gray-200 p-6">
        <button onClick={fetchData} className="text-blue-600 hover:underline">
          Carregar chave Pix
        </button>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-lg border border-gray-200 p-6">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
          <Lock className="w-5 h-5 text-gray-500" />
          Chave Pix Ativa
        </h2>
        <span className={`px-2 py-1 text-xs rounded-full ${
          data.source === 'runtime'
            ? 'bg-yellow-100 text-yellow-800'
            : 'bg-green-100 text-green-800'
        }`}>
          {data.source === 'runtime' ? 'Runtime (volátil)' : 'Variável de ambiente'}
        </span>
      </div>

      {data.warning && (
        <div className="mb-4 p-3 bg-yellow-50 border border-yellow-200 rounded-lg flex items-start gap-2">
          <AlertCircle className="w-5 h-5 text-yellow-600 mt-0.5 flex-shrink-0" />
          <p className="text-sm text-yellow-800">{data.warning}</p>
        </div>
      )}

      <div className="mb-4">
        <label className="block text-sm font-medium text-gray-700 mb-1">Chave Pix</label>
        <div className="flex items-center gap-2">
          <code className="flex-1 bg-gray-50 border border-gray-200 rounded-lg px-4 py-3 text-base font-mono text-gray-900">
            {editing ? editValue : data.pix_key}
          </code>
          {!editing && (
            <button
              onClick={handleCopy}
              className="p-2 bg-gray-100 hover:bg-gray-200 rounded-lg transition-colors"
              title="Copiar chave"
            >
              {copied ? <Check className="w-5 h-5 text-green-600" /> : <Copy className="w-5 h-5 text-gray-600" />}
            </button>
          )}
          {!editing && (
            <button
              onClick={() => { setEditValue(data.pix_key); setEditing(true); }}
              className="p-2 bg-gray-100 hover:bg-gray-200 rounded-lg transition-colors"
              title="Editar"
            >
              <Edit2 className="w-5 h-5 text-gray-600" />
            </button>
          )}
        </div>
      </div>

      {editing && (
        <div className="space-y-3 mb-4 p-4 bg-blue-50 border border-blue-200 rounded-lg">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Nova chave Pix</label>
            <input
              type="text"
              value={editValue}
              onChange={(e) => setEditValue(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              placeholder="b71c2638-131e-4e26-ba70-491bc2e92a73"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Uso (descrição)</label>
            <input
              type="text"
              value={editUsage}
              onChange={(e) => setEditUsage(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              placeholder="donations,consulting,system_transactions"
            />
          </div>
          <div className="flex gap-2">
            <button
              onClick={handleSave}
              disabled={saving}
              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              {saving ? 'Salvando...' : 'Salvar'}
            </button>
            <button
              onClick={() => setEditing(false)}
              className="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-colors"
            >
              Cancelar
            </button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-sm">
        <div className="bg-gray-50 rounded-lg p-3">
          <p className="text-gray-500">Uso</p>
          <p className="font-mono text-gray-900">{data.usage}</p>
        </div>
        <div className="bg-gray-50 rounded-lg p-3">
          <p className="text-gray-500">Atualizada em</p>
          <p className="font-mono text-gray-900">{data.updated_at ? new Date(data.updated_at).toLocaleString('pt-BR') : 'N/A (env)'}</p>
        </div>
        <div className="bg-gray-50 rounded-lg p-3">
          <p className="text-gray-500">Chave mascarada</p>
          <p className="font-mono text-gray-900">{maskKey(data.pix_key)}</p>
        </div>
      </div>

      {message && (
        <div className={`mt-4 p-3 rounded-lg flex items-center gap-2 ${
          message.type === 'success' ? 'bg-green-50 text-green-800 border border-green-200' : 'bg-red-50 text-red-800 border border-red-200'
        }`}>
          {message.type === 'success' ? <Check className="w-5 h-5" /> : <AlertCircle className="w-5 h-5" />}
          <span>{message.text}</span>
        </div>
      )}

      <div className="mt-4 p-3 bg-gray-50 rounded-lg">
        <p className="text-xs text-gray-600">
          <strong>Nota:</strong> Alterações aqui ficam apenas na memória do processo FastAPI até reinício.
          Para persistência definitiva, defina a variável de ambiente <code className="font-mono bg-gray-200 px-1 rounded">PIX_KEY</code> no <code className="font-mono bg-gray-200 px-1 rounded">docker-compose.yml</code> ou <code className="font-mono bg-gray-200 px-1 rounded">.env</code>.
        </p>
      </div>
    </div>
  );
}