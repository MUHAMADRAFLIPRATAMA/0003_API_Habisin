"""Tulis IP LAN komputer ini ke backend/hostnet/ip.txt.

Backend berjalan di dalam container Docker, sehingga tidak bisa melihat IP LAN
komputer. QR pembayaran harus berisi alamat yang bisa dibuka HP di Wi-Fi yang
sama, jadi IP-nya ditulis dari sisi host ke berkas yang di-mount ke container.

Jalankan setiap kali IP Wi-Fi komputer berubah:

    python update_host_ip.py

Backend membaca berkas ini pada setiap permintaan QR, jadi tidak perlu restart.
"""

import ipaddress
import re
import socket
import subprocess
import sys
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "hostnet" / "ip.txt"
OUTPUT_BASE = Path(__file__).resolve().parent / "hostnet" / "base.txt"


def default_route_ip() -> str | None:
    """IP antarmuka yang dipakai untuk keluar ke internet (biasanya Wi-Fi/LAN)."""
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        ip = probe.getsockname()[0]
        probe.close()
        alamat = ipaddress.ip_address(ip)
        if alamat.is_loopback or alamat.is_link_local or alamat.is_unspecified:
            return None
        return ip
    except (OSError, ValueError):
        return None


def candidates() -> list[str]:
    found: list[str] = []

    def tambah(ip: str) -> None:
        try:
            alamat = ipaddress.ip_address(ip)
        except ValueError:
            return
        if alamat.is_loopback or alamat.is_link_local or alamat.is_unspecified:
            return
        if ip not in found:
            found.append(ip)

    utama = default_route_ip()
    if utama:
        tambah(utama)

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            tambah(str(info[4][0]))
    except OSError:
        pass

    return found


def pilih(daftar: list[str]) -> str | None:
    # Alamat dengan rute default didahulukan karena itulah antarmuka Wi-Fi/LAN
    # yang dipakai HP; antarmuka virtual (WSL/Hyper-V/Tailscale) diabaikan.
    utama = default_route_ip()
    if utama and utama in daftar:
        return utama
    return daftar[0] if daftar else None


def tunnel_url() -> str | None:
    """URL publik tunnel Cloudflare yang sedang berjalan (bila ada)."""
    try:
        hasil = subprocess.run(
            ["docker", "logs", "habisin-tunnel"],
            capture_output=True,
            text=True,
            timeout=25,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    teks = (hasil.stdout or "") + (hasil.stderr or "")
    urls = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", teks)
    return urls[-1] if urls else None


def main() -> int:
    mode_tunnel = "--tunnel" in sys.argv[1:]
    if mode_tunnel:
        url = tunnel_url()
        if not url:
            print("Tunnel belum berjalan. Jalankan: docker compose up -d tunnel")
            return 1
        OUTPUT_BASE.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_BASE.write_text(url + "\n", encoding="utf-8")
        if OUTPUT.exists():
            OUTPUT.unlink()
        print(f"Base URL tunnel ditulis ke {OUTPUT_BASE}: {url}")
        print(f"QR pembayaran akan berisi: {url}/pesanan/bayar/<kode>")
        print("Pakai mode ini bila Wi-Fi memblokir akses antar-perangkat (Wi-Fi publik/kampus).")
        return 0

    daftar = candidates()
    ip = pilih(daftar)
    if not ip:
        print("Tidak menemukan alamat IPv4 non-loopback. Sambungkan Wi-Fi lalu coba lagi.")
        return 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(ip + "\n", encoding="utf-8")
    if OUTPUT_BASE.exists():
        OUTPUT_BASE.unlink()
    print(f"IP LAN ditulis ke {OUTPUT}: {ip}")
    print(f"QR pembayaran akan berisi: http://{ip}:8000/pesanan/bayar/<kode>")
    if len(daftar) > 1:
        print("Alamat lain yang terdeteksi (diabaikan): " + ", ".join(x for x in daftar if x != ip))
    print("Bila HP tetap tidak bisa membuka QR di Wi-Fi ini, jalankan: python update_host_ip.py --tunnel")
    return 0


if __name__ == "__main__":
    sys.exit(main())
