# Tráfego Pago + Orgânico

Plataforma local de automação e acompanhamento de campanhas, ofertas de afiliados e distribuição de conteúdo. O repositório inclui uma API FastAPI, dashboard de agentes, interface Next.js, workers, workflows n8n e monitoramento opcional.

## Requisitos

- Docker Engine com Docker Compose v2
- Python 3.11+ para executar scripts e testes fora dos containers
- Node.js conforme a versão suportada pelo `apps/web/package.json` para desenvolver a interface

## Configuração local

```bash
cp .env.example .env
```

Preencha os segredos e senhas fortes no `.env` antes de iniciar. Nunca versione `.env`, tokens, arquivos de configuração local ou dados de clientes. Configure as credenciais externas apenas nos provedores necessários. O arquivo `data/mercadolivre/affiliate_config.json` é estado local e não é fornecido no repositório.

Para publicar o catálogo de afiliados, configure `GITHUB_TOKEN` no ambiente da API com permissão de escrita de conteúdo no repositório `asizaguirre/achoulevou-legal`. A página pública é atualizada automaticamente quando ofertas são criadas, atualizadas ou desativadas pela API, e quando links são importados no catálogo. Alterações em lote são agrupadas antes da publicação. O token deve permanecer somente no `.env`/ambiente de execução e nunca ser versionado.

## Recomendações automáticas no Bluesky

O ciclo agendado procura intenções de compra em português, valida a correspondência com produtos ativos do catálogo do Mercado Livre e publica até duas respostas por ciclo, incluindo o link afiliado e sua identificação. Recomendações anteriores em `pending` também entram na fila; uma falha de publicação permanece pendente para nova tentativa. São necessárias as credenciais `BSKY_HANDLE` e `BSKY_APP_PASSWORD` e um catálogo de produtos verificados. Após iniciar/reiniciar a API com essa configuração, a fila é processada nas execuções agendadas; chamadas manuais de automação continuam sem publicar a fila por padrão.

## Iniciar

```bash
./scripts/start_system.sh start
```

Para iniciar ou abrir somente o dashboard de agentes:

```bash
./scripts/start_system.sh dashboard
```

URLs locais principais:

| Serviço | Endereço |
| --- | --- |
| Dashboard de agentes | http://localhost:8000/dashboard-agents |
| API e OpenAPI | http://localhost:8000/docs |
| Grafana | http://localhost:3000 |
| n8n | http://localhost:5678 |
| Prometheus | http://localhost:9090 |

As senhas dos serviços são definidas no `.env`; não use credenciais de demonstração em ambientes expostos à rede. O stack é destinado a desenvolvimento local e requer revisão de implantação antes de qualquer publicação externa.

## Desenvolvimento e testes

API e scripts Python usam os manifests em `apps/api/requirements.txt`, `scripts/requirements.txt` e nos diretórios de cada componente. A interface web usa `apps/web/package.json`.

```bash
bash -n scripts/start_system.sh
python -m pytest tests
```

Os testes de integração podem depender de Docker, banco de dados, serviços externos e credenciais configuradas. A publicação em redes sociais deve ser validada manualmente; não configure automações de postagem sem revisar autorização, consentimento e regras da plataforma.

## Segurança e credenciais

- Gere valores exclusivos para `POSTGRES_PASSWORD`, `N8N_PASSWORD`, `FASTAPI_API_KEY` e `GRAFANA_PASSWORD`.
- Não exponha portas, métricas ou interfaces administrativas diretamente à internet sem autenticação e controles de rede adequados.
- OAuth deve usar redirect URI registrado e credenciais mantidas fora do código. Tokens persistidos localmente devem permanecer fora do Git e ter permissões de arquivo restritas.
- Se uma credencial tiver sido incluída em arquivo compartilhado, revogue-a e emita outra no provedor correspondente.
