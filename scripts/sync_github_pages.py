#!/usr/bin/env python3
"""
Gera a página pública do catálogo de afiliados ML (index.html),
Termos de Serviço, Política de Privacidade e Callback HTTPS do TikTok,
e faz push automático para o repositório GitHub Pages (asizaguirre/achoulevou-legal).
"""

import base64
import html
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "api"))

from social_publisher import load_full_catalog  # noqa: E402


def render_catalog_html(products: list) -> str:
    cards = []
    for p in products:
        title = html.escape(p.get("title", "Oferta Mercado Livre"))
        url = html.escape(p.get("url", "#"))
        img = html.escape(p.get("image_url") or "")
        price = p.get("price")
        price_str = f"R$ {price}" if price and not str(price).startswith("R$") else (str(price) if price else "Ver preço no ML")
        img_tag = f'<img src="{img}" alt="{title}" loading="lazy" class="w-full h-48 object-contain bg-white rounded-lg p-2">' if img else ""
        cards.append(
            f"""<article class="bg-white rounded-xl shadow-sm border border-slate-200 p-4 flex flex-col justify-between">
  <div>
    {img_tag}
    <h2 class="text-sm font-semibold text-slate-800 mt-3 line-clamp-3">{title}</h2>
  </div>
  <div class="mt-4">
    <p class="text-lg font-bold text-emerald-600">{html.escape(price_str)}</p>
    <a href="{url}" target="_blank" rel="noopener noreferrer"
       class="mt-2 block text-center bg-amber-400 hover:bg-amber-500 text-slate-900 font-semibold py-2 px-3 rounded-lg text-sm">
       Ver Oferta no Mercado Livre
    </a>
  </div>
</article>"""
        )

    now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Achou Levou Ofertas — Catálogo Afiliado Mercado Livre</title>
  <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-50 text-slate-900 min-h-screen flex flex-col">
  <header class="bg-slate-900 text-white py-6 px-4">
    <div class="max-w-6xl mx-auto flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold">Achou Levou Ofertas</h1>
        <p class="text-sm text-slate-300">Curadoria automática de ofertas verificadas no Mercado Livre ({len(products)} produtos)</p>
      </div>
      <div class="text-xs text-slate-300 flex gap-4">
        <a href="termos-de-servico.html" class="underline hover:text-white">Termos de Serviço</a>
        <a href="politica-de-privacidade.html" class="underline hover:text-white">Política de Privacidade</a>
      </div>
    </div>
  </header>
  <main class="max-w-6xl mx-auto px-4 py-8 flex-1 w-full">
    <p class="text-xs text-slate-500 mb-4">Atualizado em: {now_str} | Afiliado oficial: <code>ala_izaguirre</code></p>
    <div class="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-5">
      {"".join(cards)}
    </div>
  </main>
  <footer class="bg-slate-100 border-t border-slate-200 py-4 px-4 text-center text-xs text-slate-500">
    Achou Levou Ofertas &bull; <a href="termos-de-servico.html" class="underline">Termos de Serviço</a> &bull;
    <a href="politica-de-privacidade.html" class="underline">Política de Privacidade</a>
  </footer>
</body>
</html>"""


TIKTOK_CALLBACK_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="utf-8"><title>TikTok Auth Callback - Achou Levou</title></head>
<body style="font-family:system-ui,sans-serif;max-width:600px;margin:40px auto;padding:20px">
  <h2>Autorização TikTok recebida</h2>
  <p id="status">Redirecionando para o servidor local...</p>
  <pre id="code-box" style="background:#f1f5f9;padding:12px;border-radius:8px;overflow:auto"></pre>
  <script>
    const params = new URLSearchParams(window.location.search);
    const code = params.get('code');
    document.getElementById('code-box').textContent = window.location.search || 'Sem parâmetros';
    if (code) {
      window.location.href = 'http://localhost:8000/v1/social/tiktok/callback' + window.location.search;
    } else {
      document.getElementById('status').textContent = 'Copie os parâmetros abaixo se necessário:';
    }
  </script>
</body>
</html>"""


def push_to_github_api(files: dict) -> dict:
    import urllib.request

    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        res = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
        token = res.stdout.strip()
    if not token:
        return {"success": False, "error": "GITHUB_TOKEN não encontrado"}

    repo = "asizaguirre/achoulevou-legal"
    results = {}
    for filename, content in files.items():
        api_url = f"https://api.github.com/repos/{repo}/contents/{filename}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "achoulevou-sync",
        }
        sha = None
        try:
            req = urllib.request.Request(api_url, headers=headers)
            with urllib.request.urlopen(req, timeout=10) as r:
                sha = json.loads(r.read().decode()).get("sha")
        except Exception:
            pass

        payload = {
            "message": f"Update {filename} ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
            "branch": "main",
        }
        if sha:
            payload["sha"] = sha

        req = urllib.request.Request(
            api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"},
            method="PUT",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            resp = json.loads(r.read().decode())
            results[filename] = resp.get("commit", {}).get("sha", "ok")

    return {"success": True, "repo": repo, "url": f"https://asizaguirre.github.io/achoulevou-legal/", "files": results}


if __name__ == "__main__":
    catalog = load_full_catalog()
    out = push_to_github_api({
        "index.html": render_catalog_html(catalog),
        "tiktok-callback.html": TIKTOK_CALLBACK_HTML,
    })
    print(json.dumps(out, indent=2, ensure_ascii=False))
