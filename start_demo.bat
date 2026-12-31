@echo off
REM Jalankan seluruh backend Habisin + QR pembayaran lewat tunnel Cloudflare.
REM Biarkan jendela ini terbuka selama demo: skrip memantau URL tunnel agar
REM QR pembayaran selalu berisi alamat yang aktif.

cd /d "%~dp0"

echo [1/4] Menyalakan container Docker...
docker compose up -d

echo [2/4] Menunggu API siap...
timeout /t 10 /nobreak >nul

echo [3/4] Menyiapkan data demo...
docker compose exec -T api python -m app.seed_demo

echo [4/4] Menulis URL tunnel...
python update_host_ip.py --tunnel

echo.
echo ============================================================
echo  Base URL QR pembayaran:
type hostnet\base.txt
echo ============================================================
echo.
echo Memantau URL tunnel. Tekan Ctrl+C untuk berhenti.
python tunnel_watch.py
