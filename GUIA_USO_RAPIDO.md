# 🚀 X Free Responder - Guia Rápido

**Responde intenções de compra no X usando SEU catálogo de 45 produtos afiliados (meli.la)**  
**Zero custo de API** - busca no X não necessária, postagem via OAuth 1.0a (grátis)

---

## 📦 O que você tem

| Item | Status |
|------|--------|
| Catálogo afiliado verificado | ✅ 45 produtos com links meli.la |
| Tracking ID | ✅ `SEU_TRACKING_ID` |
| Matt Tool / Word | ✅ `SEU_MATT_TOOL` / `SEU_MATT_WORD` |
| OAuth 1.0a (postagem) | ✅ Credenciais no `.env` |
| OAuth 2.0 (search) | ⚠️ Sem créditos (402) / Token expirado (401) |
| ML API (busca dinâmica) | ❌ Não configurado |

---

## 🛠️ Ferramentas criadas

### 1. `scripts/x_free_responder.py` - Principal
```bash
# Ver catálogo
python3 scripts/x_free_responder.py catalog

# Testar uma frase
python3 scripts/x_free_responder.py test "onde comprar tênis fila" --author usuario

# Responder tweet específico (gera link Web Intent)
python3 scripts/x_free_responder.py respond --tweet-id 1234567890 --author joao --text "onde comprar tênis fila"

# Modo interativo
python3 scripts/x_free_responder.py interactive
```

### 2. `scripts/batch_process_tweets.py` - Processamento em lote
```bash
# Processar arquivo JSON, salvar no banco, gerar CSV + intents
python3 scripts/batch_process_tweets.py sample_tweets.json --output intents.csv
```

---

## 📋 Fluxo de uso recomendado

### Opção A: Manual (1 tweet por vez)
```bash
# 1. Ver tweet no X com intenção de compra
# 2. Rodar:
python3 scripts/x_free_responder.py respond --tweet-id "1234567890" --author "usuario" --text "texto do tweet"

# 3. Clicar no link "Postar no X (1 clique)" que aparece
# 4. X abre com resposta pré-preenchida → Enter → Publicado!
```

### Opção B: Lote (arquivo JSON)
```bash
# 1. Criar tweets.json com estrutura:
# [{"id": "123", "author": "user", "text": "onde comprar X"}, ...]

# 2. Processar:
python3 scripts/batch_process_tweets.py tweets.json --output intents.csv

# 3. Abrir intents_intents.txt → copiar links → colar no navegador → Enter
```

---

## 🔗 Links gerados

Cada resposta gera:
- **Link afiliado meli.la** (catálogo) ou **busca comissionada ML** (fallback)
- **Tracking code** único (`ml_x_SEU_TRACKING_ID_XXXX`)
- **Web Intent URL** - abre X com resposta pronta (1 clique)

---

## ⚙️ Configuração OAuth 1.0a (para postagem automática)

No [X Developer Portal](https://developer.x.com/en/portal/dashboard):
1. Seu app → **Settings** → **User authentication settings**
2. **OAuth 1.0a** → **Read + Write + Direct Messages**
3. Save → Regenerate tokens se necessário

Depois a flag `--post` funcionará:
```bash
python3 scripts/x_free_responder.py respond --tweet-id 123 --author u --text "txt" --post
```

---

## 📊 Dashboard (FastAPI)

```bash
# Iniciar API (se não estiver rodando)
cd /home/alam/workspace_trafego_pago && python3 -m apps.api.main

# Ver estatísticas
curl http://localhost:8000/v1/dashboard/stats | jq .

# Ver feed recente
curl http://localhost:8000/v1/dashboard/feed?limit=10 | jq .
```

---

## 🎯 Catálogo - Principais produtos

| Produto | Link | Preço | Tracking |
|---------|------|-------|----------|
| Tênis Fila Academia | meli.la/1wQhKSq | R$ 99,87 | ml_x_SEU_TRACKING_ID_1wqhksq |
| Ventilador Ventisol 30cm | meli.la/2bxsVLR | R$ 99,90 | ml_x_SEU_TRACKING_ID_2bxsvlr |
| Cadeira Gamer Python | meli.la/16T2Hfr | R$ 471,90 | ml_x_SEU_TRACKING_ID_meli_prod_8 |
| Creatina Dark Lab 1kg | meli.la/2fEy1To | R$ 78,92 | ml_x_SEU_TRACKING_ID_2fey1to |
| Sandália Kimimo Infantil | meli.la/26turL3 | R$ 37,00 | ml_x_SEU_TRACKING_ID_meli_prod_9 |
| Cafeteira Italiana Carneiri | meli.la/2UC9TJ8 | R$ 52,99 | ml_x_SEU_TRACKING_ID_meli_prod_21 |
| Jogo Lençol 400 Fios Queen | meli.la/2ETAWW1 | R$ 31,89 | ml_x_SEU_TRACKING_ID_2etaww1 |
| Ar Cond Midea 9000 BTUs | meli.la/13cE4Wj | R$ 1.820 | ml_x_SEU_TRACKING_ID_meli_prod_25 |
| Varal Luzes Festão 30m | meli.la/1AdS5GH | R$ 169,15 | ml_x_SEU_TRACKING_ID_1ads5gh |
| (+ 35 mais...) | Ver `catalog` | | |

---

## 🐛 Problemas conhecidos

| Problema | Causa | Solução |
|----------|-------|---------|
| iPhone 15 → bike elétrica | FastAPI usa lógica antiga sem threshold | Use `x_free_responder.py` (threshold 20) |
| OAuth 2.0 401 | Token expirado/revogado | Use OAuth 1.0a ou Web Intent |
| X Search 402 | Free tier esgotado | Não use search - use catálogo local |
| APScheduler não roda | Não inicia no lifespan | Verificar `main.py` / logs |

---

## ✅ Próximos passos

1. **Habilitar OAuth 1.0a Write** no X Developer Portal
2. **Usar `batch_process_tweets.py`** para processar listas de tweets
3. **Monitorar dashboard** em `http://localhost:8000/v1/dashboard/stats`
4. **Adicionar mais produtos** em `data/mercadolivre/real_catalog.json`

---

## 📝 Exemplo prático

```bash
# Você vê no X: @joao "Alguém sabe onde comprar tênis fila barato?"

# Roda:
python3 scripts/x_free_responder.py respond \
  --tweet-id "18500000001" \
  --author "joao" \
  --text "Alguém sabe onde comprar tênis fila barato?"

# Saída:
# 💬 Resposta: Opa @joao! Dá uma olhada nessa opção de Tênis Fila... meli.la/1wQhKSq 🚀
# 🐦 Postar: https://x.com/intent/tweet?text=Opa%20%40joao...&tracking=SEU_TRACKING_ID

# Clica no link → X abre → Enter → PUBLICADO COM SEU LINK AFILIADO! 🎉
```