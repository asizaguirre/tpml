#!/usr/bin/env python3
"""
Gera a página pública do catálogo de afiliados ML (index.html),
Termos de Serviço, Política de Privacidade e Callback HTTPS do TikTok,
e faz push automático para o repositório GitHub Pages (asizaguirre/achoulevou-legal).
"""

import base64
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "api"))

from social_publisher import load_full_catalog  # noqa: E402
from public_catalog import render_catalog_html  # noqa: E402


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
