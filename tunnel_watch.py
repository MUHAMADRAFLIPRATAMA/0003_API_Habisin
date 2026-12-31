"""Jaga URL tunnel Cloudflare tetap benar.

Tunnel cepat Cloudflare (trycloudflare.com) mendapat URL baru setiap kali
container `habisin-tunnel` restart. Skrip ini memantau log container tersebut
dan menulis URL terbaru ke `hostnet/base.txt` yang dipakai backend untuk isi QR.

Jalankan sekali sebelum demo (biarkan terminal terbuka):

    python tunnel_watch.py

Hentikan dengan Ctrl+C.
"""

import re
import subprocess
import sys
import time
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "hostnet" / "base.txt"
CONTAINER = "habisin-tunnel"
INTERVAL = 10


def tunnel_url() -> str | None:
    try:
        hasil = subprocess.run(
            ["docker", "logs", CONTAINER],
            capture_output=True,
            text=True,
            timeout=25,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    teks = (hasil.stdout or "") + (hasil.stderr or "")
    urls = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", teks)
    return urls[-1] if urls else None


def simpan(url: str) -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(url + "\n", encoding="utf-8")


def main() -> int:
    terakhir = OUTPUT.read_text(encoding="utf-8").strip() if OUTPUT.exists() else ""
    print(f"Memantau URL tunnel setiap {INTERVAL} detik. URL saat ini: {terakhir or '(belum ada)'}")
    while True:
        url = tunnel_url()
        if url and url != terakhir:
            simpan(url)
            terakhir = url
            print(f"[{time.strftime('%H:%M:%S')}] URL tunnel diperbarui: {url}")
            print(f"           QR pembayaran sekarang berisi {url}/pesanan/bayar/<kode>")
        time.sleep(INTERVAL)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nPemantauan dihentikan.")
