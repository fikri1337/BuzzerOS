# BuzzerOS

Instagram automation dashboard — mass komentar, like, follow, account care, dan proxy setup.

## Quick start

```powershell
pip install -r requirements.txt
playwright install chromium
cd frontend && npm install && npm run build
python main.py
```

Dashboard: http://127.0.0.1:8000  
Password default: `empasguard2026` (ubah di `api/auth.py`)

## Struktur

```
sessions/     # Cookie JSON per akun (tidak di-commit)
proxies/      # Proxy per akun (tidak di-commit)
image-source/ # Gambar untuk account care
frontend/     # React dashboard
api/          # FastAPI backend
src/          # Bot Playwright
```

## Fitur

- Mass Komentar (paralel hingga 20 tab)
- Mass Like / Mass Follow
- Account Care (auto posting)
- Proxy Setup (free-proxy-list.net)
- System Monitor (CPU/RAM real-time)
- Job log dengan start/finish time
