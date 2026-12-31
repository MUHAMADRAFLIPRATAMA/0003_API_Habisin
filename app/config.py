import ipaddress
import os
import socket
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()


def _float_env(name: str, default: float) -> float:
    """Baca env float dengan aman; nilai tidak valid jatuh ke default."""
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return float(default)
    try:
        return float(raw)
    except ValueError:
        return float(default)


def _int_env(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return int(default)
    try:
        return int(raw)
    except ValueError:
        return int(default)
DATABASE_URL = os.getenv("DATABASE_URL")
JWT_SECRET = os.getenv("JWT_SECRET") #wajib ada, error bila kosong
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required")
if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET is required")
ACCESS_TOKEN_MINUTES = _int_env("ACCESS_TOKEN_MINUTES", 15) #access token berlaku 15 menit, default bila env tidak ada
REFRESH_TOKEN_DAYS = _int_env("REFRESH_TOKEN_DAYS", 7) #refresh token berlaku 7 hari, default bila env tidak ada
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
N8N_RAG_URL = os.getenv("N8N_RAG_URL", "").strip()
N8N_RAG_TIMEOUT_SECONDS = _float_env("N8N_RAG_TIMEOUT_SECONDS", 20)
LOCAL_PAYMENT_BASE_URL = os.getenv("LOCAL_PAYMENT_BASE_URL", "").strip().rstrip("/") or None
# Alamat publik untuk isi QR (mis. domain tunnel Cloudflare seperti
# https://api.habisin.my.id). Dibaca dari environment, bukan ditulis di kode.
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/") or None
PAYMENT_QR_TTL_SECONDS = _int_env("PAYMENT_QR_TTL_SECONDS", 60)
API_PORT = _int_env("API_PORT", 8000)


_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "0.0.0.0", "::1"}
# Rentang jaringan internal Docker. Alamat di sini tidak pernah bisa dibuka HP.
_DOCKER_NETWORK = ipaddress.ip_network("172.16.0.0/12")
HOST_IP_FILE = os.getenv("HOST_IP_FILE", "/app/hostnet/ip.txt")
HOST_BASE_FILE = os.getenv("HOST_BASE_FILE", "/app/hostnet/base.txt")


def local_ipv4_addresses() -> set[str]:
    """Semua alamat IPv4 milik mesin ini (tanpa loopback)."""
    addresses: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addresses.add(str(info[4][0]))
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        addresses.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return {ip for ip in addresses if not ip.startswith("127.")}


def lan_ip() -> str:
    """IP LAN yang dipakai agar bisa dijangkau perangkat lain (HP pemindai QR)."""
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        ip = probe.getsockname()[0]
        probe.close()
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    candidates = sorted(local_ipv4_addresses())
    for ip in candidates:
        if ip.startswith(("192.168.", "10.", "172.")):
            return ip
    return candidates[0] if candidates else "127.0.0.1"


def _host_is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _in_container() -> bool:
    return os.path.exists("/.dockerenv")


def _unreachable_from_phone(host: str) -> bool:
    """True bila alamat tidak mungkin dibuka perangkat lain (HP pemindai QR)."""
    if not host or host in _LOOPBACK_HOSTS:
        return True
    if not _host_is_ip(host):
        return False
    address = ipaddress.ip_address(host)
    return address.is_loopback or address.is_unspecified or address.is_link_local or address in _DOCKER_NETWORK


def host_ip_from_file() -> str | None:
    """IP LAN host yang ditulis skrip di sisi host (auto-diperbarui saat IP berubah)."""
    try:
        with open(HOST_IP_FILE, encoding="utf-8") as berkas:
            for line in berkas:
                value = line.strip()
                if value and not value.startswith("#") and _host_is_ip(value):
                    return value
    except OSError:
        return None
    return None


def host_base_from_file() -> str | None:
    """Base URL lengkap dari sisi host (mis. URL tunnel Cloudflare)."""
    try:
        with open(HOST_BASE_FILE, encoding="utf-8") as berkas:
            for line in berkas:
                value = line.strip().rstrip("/")
                if value and not value.startswith("#") and value.startswith(("http://", "https://")):
                    host = urlparse(value).hostname or ""
                    if not _unreachable_from_phone(host):
                        return value
    except OSError:
        return None
    return None


def payment_base_url(request=None) -> str:
    """Base URL yang ditulis ke dalam QR pembayaran.

    QR dipindai perangkat lain (HP), jadi alamat loopback maupun IP internal
    Docker tidak boleh dipakai. Urutan prioritas:
    1. env PUBLIC_BASE_URL (domain publik, mis. https://api.habisin.my.id),
    2. env HOST_LAN_IP (IP LAN eksplisit),
    3. berkas hostnet/base.txt atau hostnet/ip.txt yang ditulis skrip host,
    4. env LOCAL_PAYMENT_BASE_URL bila alamatnya bisa dijangkau HP,
    5. host dari permintaan HTTP bila bukan loopback,
    6. deteksi IP LAN otomatis (akurat saat backend tidak berjalan di container).
    """
    port = API_PORT
    if request is not None:
        try:
            port = request.url.port or port
        except Exception:  # pragma: no cover - request.url selalu tersedia
            pass

    # Domain publik dari environment selalu dipakai lebih dulu. Alamat di dalam
    # QR harus bisa dibuka perangkat lain, jadi loopback/link-local ditolak.
    if PUBLIC_BASE_URL:
        host_publik = urlparse(PUBLIC_BASE_URL).hostname or ""
        if not _unreachable_from_phone(host_publik):
            return PUBLIC_BASE_URL

    explicit = (os.getenv("HOST_LAN_IP") or "").strip()
    if explicit and not _unreachable_from_phone(explicit):
        return f"http://{explicit}:{port}"

    base_from_file = host_base_from_file()
    if base_from_file:
        return base_from_file

    file_ip = host_ip_from_file()
    if file_ip and not _unreachable_from_phone(file_ip):
        return f"http://{file_ip}:{port}"

    if LOCAL_PAYMENT_BASE_URL:
        parsed = urlparse(LOCAL_PAYMENT_BASE_URL)
        host = parsed.hostname or ""
        if not _unreachable_from_phone(host):
            # Di luar container, IP pada env bisa sudah bukan milik mesin ini
            # (DHCP berubah). Di dalam container alamat host memang bukan milik
            # container, jadi env tetap dipakai apa adanya.
            if _in_container() or not _host_is_ip(host) or host in local_ipv4_addresses():
                return LOCAL_PAYMENT_BASE_URL
            return f"{parsed.scheme or 'http'}://{lan_ip()}:{parsed.port or port}"

    if request is not None:
        host = request.url.hostname or ""
        if not _unreachable_from_phone(host):
            return f"{request.url.scheme}://{request.url.netloc}"

    detected = lan_ip()
    if not _unreachable_from_phone(detected):
        return f"http://{detected}:{port}"
    return f"http://127.0.0.1:{port}"
