"""Cek bentuk CLOUDFLARE_TUNNEL_TOKEN di backend/.env tanpa menampilkan isinya.

Token tunnel Cloudflare yang benar berbentuk base64 dari JSON dan berisi
account tag + tunnel id + secret, panjangnya sekitar 150-250 karakter dan
biasanya dimulai dengan "eyJ". Token API (40-64 karakter, bukan base64 JSON)
tidak bisa dipakai untuk `cloudflared tunnel run`.

Jalankan: python cek_token_tunnel.py
"""

import base64
import json
import pathlib

ENV_PATH = pathlib.Path(__file__).with_name(".env")
KEY = "CLOUDFLARE_TUNNEL_TOKEN"


def baca_token() -> str:
    if not ENV_PATH.exists():
        return ""
    for baris in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if baris.strip().startswith(KEY + "="):
            return baris.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def main() -> None:
    token = baca_token()
    if not token:
        print(f"{KEY} belum ada di .env")
        return

    print(f"panjang token   : {len(token)}")
    print(f"mulai 'eyJ'     : {token.startswith('eyJ')}")

    isi = None
    try:
        pad = token + "=" * (-len(token) % 4)
        teks = base64.urlsafe_b64decode(pad).decode("utf-8", "ignore")
        if teks.lstrip().startswith("{"):
            isi = json.loads(teks)
    except Exception:
        isi = None

    if isi is None:
        print("bentuk          : BUKAN token tunnel (tidak bisa di-decode jadi JSON)")
        print("kesimpulan      : token salah. Ambil token dari Zero Trust > Networks >")
        print("                  Tunnels > tunnel Anda > Configure > install connector,")
        print("                  bagian setelah --token. Bentuknya panjang (~150+ karakter).")
        return

    print(f"keys JSON       : {sorted(isi.keys())}")
    if {"a", "t", "s"} <= set(isi.keys()):
        print("kesimpulan      : bentuk token benar, siap dipakai")
    else:
        print("kesimpulan      : JSON tidak berisi account tag / tunnel id / secret")
        print("                  kemungkinan bukan token tunnel Cloudflare")


if __name__ == "__main__":
    main()
