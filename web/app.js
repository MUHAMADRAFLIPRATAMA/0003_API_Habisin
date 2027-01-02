/* ==========================================================================
   Habisin Web — antarmuka web dengan fitur dan tampilan yang sama seperti
   aplikasi Android (Jetpack Compose). Memakai API yang sama persis.
   ========================================================================== */

const API = window.HABISIN_API || '/api';
const TOKEN_KEY = 'habisin_token';
const REFRESH_KEY = 'habisin_refresh';
const app = document.querySelector('#app');

// Batas unggah foto profil (disamakan dengan validasi server).
const FOTO_MAKS_MB = 2;
const FOTO_TIPE = ['image/jpeg', 'image/png', 'image/webp'];

// Batas unggah AI cek foto produk (disamakan dengan validasi server).
const CEK_FOTO_MAKS_MB = 10;
const CEK_FOTO_TIPE = ['image/jpeg', 'image/png'];

const state = {
  token: localStorage.getItem(TOKEN_KEY) || '',
  refresh: localStorage.getItem(REFRESH_KEY) || '',
  me: null,
  produk: [],
  q: '',
  jenis: 'semua',
  favorit: [],
  checkout: null,
  timer: null,
  poll: null,
  aiAnswer: '',
  aiChat: [],
  cekFoto: {
    jenis: 'buah',
    file: null,
    previewUrl: '',
    loading: false,
    hasil: null,
    error: '',
  },
};

/* ---------- util ---------- */

const rupiah = (nilai) => 'Rp' + Number(nilai || 0).toLocaleString('id-ID');

const angka = (nilai) => Number(nilai || 0).toLocaleString('id-ID');

const esc = (teks) => String(teks ?? '').replace(/[&<>"']/g, (huruf) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[huruf]));

const bersihkanTeksAi = (teks) => String(teks ?? '')
  .replace(/```[a-zA-Z0-9_-]*\n?/g, '')
  .replace(/`/g, '')
  .replace(/\*\*(.+?)\*\*/g, '$1')
  .replace(/__(.+?)__/g, '$1')
  .replace(/^\s*#{1,6}\s+/gm, '')
  .replace(/^\s*\*\s+/gm, '- ')
  .replace(/\*(?!\s)/g, '')
  .replace(/[ \t]{2,}/g, ' ')
  .replace(/\n{3,}/g, '\n\n')
  .trim();

const diskonPersen = (normal, diskon) => {
  const asli = Number(normal) || 0;
  const akhir = Number(diskon) || 0;
  if (!asli || akhir >= asli) return 0;
  return Math.round(((asli - akhir) / asli) * 100);
};

const bintang = (rating) => '★'.repeat(Math.max(0, Math.min(5, Number(rating) || 0))) +
  '☆'.repeat(Math.max(0, 5 - (Number(rating) || 0)));

const tanggalIndo = (teks) => {
  if (!teks) return '-';
  const d = new Date(String(teks).replace(' ', 'T'));
  if (Number.isNaN(d.getTime())) return String(teks);
  return d.toLocaleString('id-ID', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
};

const sisaDetik = (waktu) => {
  const akhir = new Date(String(waktu).replace(' ', 'T'));
  const beda = Math.floor((akhir.getTime() - Date.now()) / 1000);
  return Number.isFinite(beda) ? Math.max(0, beda) : 0;
};

function avatarProfil() {
  const me = state.me;
  if (me && me.foto_url) {
    return `<img src="${esc(API + me.foto_url)}" alt="Foto profil ${esc(me.nama)}" class="avatar-img">`;
  }
  return esc((me ? me.nama : 'H').charAt(0).toUpperCase());
}

const gambarProduk = (p) => {
  if (p && p.gambar_url) return `<img src="${esc(API + p.gambar_url)}" alt="${esc(p.nama || '')}" loading="lazy">`;
  return `<span class="fallback" aria-hidden="true">${esc((p && p.nama || 'H').charAt(0).toUpperCase())}</span>`;
};

let toastTimer = null;
function toast(pesan) {
  const kotak = document.querySelector('#toast');
  kotak.textContent = pesan;
  kotak.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => kotak.classList.remove('show'), 2600);
}

/* ---------- API ---------- */

async function api(path, opsi = {}) {
  const multipart = opsi.body instanceof FormData;
  const headers = { ...(opsi.body && !multipart ? { 'Content-Type': 'application/json' } : {}), ...(opsi.headers || {}) };
  if (state.token) headers.Authorization = 'Bearer ' + state.token;

  const respons = await fetch(API + path, { ...opsi, headers });
  const teks = await respons.text();
  let data = null;
  try { data = teks ? JSON.parse(teks) : null; } catch { data = teks; }

  if (!respons.ok) {
    if (respons.status === 401 && !path.startsWith('/auth/')) keluarSesi();
    const pesan = (data && (data.detail || data.message)) || 'Permintaan gagal (' + respons.status + ')';
    throw new Error(typeof pesan === 'string' ? pesan : 'Permintaan gagal');
  }
  return data;
}

function simpanSesi(token, refresh) {
  state.token = token || '';
  state.refresh = refresh || '';
  if (state.token) localStorage.setItem(TOKEN_KEY, state.token);
  else localStorage.removeItem(TOKEN_KEY);
  if (state.refresh) localStorage.setItem(REFRESH_KEY, state.refresh);
  else localStorage.removeItem(REFRESH_KEY);
}

function keluarSesi() {
  simpanSesi('', '');
  state.me = null;
  state.favorit = [];
}

/* ---------- kerangka halaman ---------- */

function tandaiNav(aktif) {
  document.querySelectorAll('[data-nav]').forEach((tautan) => {
    if (tautan.dataset.nav === aktif) tautan.setAttribute('aria-current', 'page');
    else tautan.removeAttribute('aria-current');
  });
}

function perbaruiSisi() {
  const nama = document.querySelector('#sideName');
  const peran = document.querySelector('#sideRole');
  const avatar = document.querySelector('#sideAvatar');
  if (!nama) return;

  if (state.me) {
    nama.textContent = state.me.nama;
    peran.textContent = state.me.peran === 'penjual' ? 'Akun penjual' : 'Akun pembeli';
    if (state.me.foto_url) {
      avatar.innerHTML = `<img src="${esc(API + state.me.foto_url)}" alt="Foto profil" class="avatar-img">`;
    } else {
      avatar.textContent = state.me.nama.charAt(0).toUpperCase();
    }
  } else {
    nama.textContent = 'Masuk';
    peran.textContent = 'Belum masuk';
    avatar.textContent = 'H';
  }
}

function topBar(judul, subjudul, aksi = '') {
  return `
    <header class="top-bar">
      <div class="top-bar-text">
        <h1>${esc(judul)}</h1>
        ${subjudul ? `<p>${esc(subjudul)}</p>` : ''}
      </div>
      ${aksi}
    </header>`;
}

function tombolKembali(tujuan = '#/beranda') {
  return `<a class="top-bar-action" href="${tujuan}" aria-label="Kembali">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>
  </a>`;
}

/* ---------- komponen produk ---------- */

function kartuProduk(p) {
  const diskon = diskonPersen(p.harga_normal, p.harga_diskon);
  const habis = Number(p.stok) <= 0;
  const favorit = state.favorit.some((f) => Number(f.product_id) === Number(p.id));

  return `
    <article class="product-card" data-produk="${p.id}">
      <div class="product-media">
        ${gambarProduk(p)}
        ${diskon ? `<span class="badge-discount">${diskon}%</span>` : ''}
        <button class="badge-save" type="button" data-action="favorit" data-id="${p.id}"
                aria-pressed="${favorit}" aria-label="Simpan ke favorit">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20s-7-4.4-7-9.3A3.7 3.7 0 0 1 12 8a3.7 3.7 0 0 1 7 2.7C19 15.6 12 20 12 20z"/></svg>
        </button>
      </div>
      <div class="product-body">
        <h3>${esc(p.nama)}</h3>
        <p class="product-seller">${esc(p.penjual_nama || 'Penjual Habisin')}</p>
        <div class="price-row">
          <span class="price-now">${rupiah(p.harga_diskon)}</span>
          ${diskon ? `<span class="price-old">${rupiah(p.harga_normal)}</span>` : ''}
        </div>
        <div class="price-row">
          <span class="pill ${habis ? 'out' : ''}">${habis ? 'Stok habis' : 'Sisa ' + p.stok}</span>
          <span class="pill plain">${esc(p.jenis_makanan || 'lainnya')}</span>
        </div>
        <button class="btn btn-primary btn-sm btn-block" type="button"
                data-action="keranjang" data-id="${p.id}" ${habis ? 'disabled' : ''}>
          ${habis ? 'Habis' : 'Tambah'}
        </button>
      </div>
    </article>`;
}

function kartuAi() {
  return `
    <section class="ai-card">
      <div class="ai-card-head">
        <h2>Habisin AI</h2>
        <span class="ai-badge">Asisten</span>
      </div>
      <p>Tanya rekomendasi makanan murah atau ide olahan dari bahan surplus.</p>
      <form class="ai-form" id="formAi">
        <input id="aiQuestion" placeholder="Contoh: makanan murah" aria-label="Pertanyaan untuk Habisin AI">
        <button type="submit">Tanya</button>
      </form>
      <p class="ai-answer ${state.aiAnswer ? '' : 'hidden'}" id="aiAnswer">${esc(state.aiAnswer)}</p>
    </section>`;
}

/* ---------- halaman: beranda ---------- */

async function halamanBeranda() {
  tandaiNav('beranda');
  const nama = state.me ? state.me.nama.split(' ')[0] : 'Kawan';

  app.innerHTML = `
    ${topBar('Halo, ' + nama, 'Selamatkan makanan hari ini', `
      <a class="top-bar-avatar" href="#/profil" aria-label="Buka profil">${avatarProfil()}</a>`)}

    <section class="page">
      <form class="search-field" id="formCari" role="search">
        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m16.5 16.5 4 4"/></svg>
        <input id="q" type="search" placeholder="Cari makanan" value="${esc(state.q)}" aria-label="Cari produk">
        <button type="submit">Cari</button>
      </form>

      <div class="chips" id="chips" role="group" aria-label="Filter jenis makanan"></div>

      <section class="ai-card cek-foto-card">
        <div class="ai-card-head">
          <h2>Cari & cek foto dengan AI</h2>
          <span class="ai-badge">AI</span>
        </div>
        <p>Unggah foto buah/sayur untuk cek tampilan kesegaran, foto makanan untuk cari produk serupa, atau cek perkiraan kalori &amp; nutrisi.</p>
        <div class="cek-foto-actions">
          <a class="btn btn-primary btn-sm" href="#/ai">Coba cek foto</a>
          ${state.me && state.me.peran === 'penjual' ? '<a class="btn btn-soft btn-sm" href="#/penjual">Dashboard penjual</a>' : ''}
        </div>
      </section>

      <div class="section-head">
        <h2>Produk tersedia</h2>
        <span id="jumlahProduk"></span>
      </div>

      <div id="list" class="grid">
        <div class="skeleton"></div><div class="skeleton"></div>
      </div>

      ${kartuAi()}

      <div class="section-head"><h2>Jelajahi</h2></div>
      <div class="menu-list">
        <a class="menu-item" href="#/toko">
          <span class="menu-icon"><svg viewBox="0 0 24 24"><path d="M4 9h16l-1 11H5L4 9z"/><path d="M9 9V6a3 3 0 0 1 6 0v3"/></svg></span>
          <span>Toko penjual</span><span class="chev">›</span>
        </a>
        <a class="menu-item" href="#/ai">
          <span class="menu-icon"><svg viewBox="0 0 24 24"><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/><circle cx="12" cy="12" r="4"/></svg></span>
          <span>Habisin AI</span><span class="chev">›</span>
        </a>
        <a class="menu-item" href="#/struk">
          <span class="menu-icon"><svg viewBox="0 0 24 24"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/></svg></span>
          <span>Struk tersimpan</span><span class="chev">›</span>
        </a>
      </div>
    </section>`;

  document.querySelector('#formCari').addEventListener('submit', (e) => {
    e.preventDefault();
    state.q = document.querySelector('#q').value.trim();
    muatProduk();
  });

  document.querySelector('#formAi').addEventListener('submit', (e) => {
    e.preventDefault();
    tanyaAiRingkas();
  });

  await muatProduk();
}

async function tanyaAiRingkas() {
  const input = document.querySelector('#aiQuestion');
  const kotak = document.querySelector('#aiAnswer');
  const pertanyaan = input.value.trim();
  if (!pertanyaan) return;

  kotak.classList.remove('hidden');
  kotak.textContent = 'Habisin AI sedang menyusun jawaban...';
  try {
    const data = await api('/ai/chat', { method: 'POST', body: JSON.stringify({ pesan: pertanyaan }) });
    state.aiAnswer = bersihkanTeksAi(data.jawaban || 'Belum ada jawaban.');
  } catch (galat) {
    state.aiAnswer = 'Habisin AI belum bisa dihubungi: ' + galat.message;
  }
  kotak.textContent = state.aiAnswer;
}

async function muatProduk() {
  const list = document.querySelector('#list');
  if (!list) return;

  try {
    const data = await api('/produk?q=' + encodeURIComponent(state.q));
    state.produk = Array.isArray(data) ? data : [];

    const jumlah = document.querySelector('#jumlahProduk');
    if (jumlah) jumlah.textContent = state.produk.length + ' produk';

    renderChips();

    const tampil = state.jenis === 'semua'
      ? state.produk
      : state.produk.filter((p) => (p.jenis_makanan || 'lainnya') === state.jenis);

    list.innerHTML = tampil.length
      ? tampil.map(kartuProduk).join('')
      : `<div class="empty" style="grid-column:1/-1"><strong>Belum ada produk</strong>${
          state.q ? 'Tidak ada hasil untuk "' + esc(state.q) + '".' : 'Penjual belum menambahkan produk hari ini.'
        }</div>`;
  } catch (galat) {
    list.innerHTML = '<div class="empty" style="grid-column:1/-1"><strong>Gagal memuat produk</strong>' + esc(galat.message) + '</div>';
  }
}

function renderChips() {
  const wadah = document.querySelector('#chips');
  if (!wadah) return;

  const jenis = ['semua', ...new Set(state.produk.map((p) => p.jenis_makanan || 'lainnya'))];
  if (!jenis.includes(state.jenis)) state.jenis = 'semua';

  const label = { semua: 'Semua', makanan: 'Makanan', minuman: 'Minuman', roti: 'Roti', lainnya: 'Lainnya' };
  wadah.innerHTML = jenis
    .map((j) => `<button class="chip" type="button" data-jenis="${esc(j)}" aria-pressed="${j === state.jenis}">${esc(label[j] || j)}</button>`)
    .join('');
}

/* ---------- halaman: detail produk ---------- */

async function halamanProduk(id) {
  tandaiNav('beranda');
  app.innerHTML = `${topBar('Detail produk', 'Informasi sebelum membeli', tombolKembali())}
    <section class="page"><div class="skeleton" style="height:220px"></div></section>`;

  try {
    const [p, ulasan] = await Promise.all([
      api('/produk/' + id),
      api('/ulasan?product_id=' + id).catch(() => []),
    ]);
    const diskon = diskonPersen(p.harga_normal, p.harga_diskon);
    const favorit = state.favorit.some((f) => Number(f.product_id) === Number(p.id));

    app.innerHTML = `
      ${topBar(p.nama, p.penjual_nama || 'Penjual Habisin', tombolKembali())}
      <section class="page">
        <div class="detail-grid">
          <div style="display:flex;flex-direction:column;gap:16px">
            <div class="card">
              <div class="hero-media">
                ${gambarProduk(p)}
                ${diskon ? `<span class="badge-discount">${diskon}%</span>` : ''}
              </div>
            </div>
            <div class="detail-block">
              <div class="section-head"><h2>Ulasan pembeli</h2><span>${ulasan.length} ulasan</span></div>
              ${ulasan.length ? ulasan.slice(0, 6).map((u) => `
                <div class="review">
                  <div class="review-head"><span class="stars">${bintang(u.rating)}</span><span class="muted">${u.rating}/5</span></div>
                  <p>${esc(u.komentar || 'Tanpa komentar.')}</p>
                </div>`).join('') : '<p class="muted">Belum ada ulasan untuk produk ini.</p>'}
            </div>
          </div>

          <div style="display:flex;flex-direction:column;gap:16px">
        <div class="detail-block">
          <div class="price-row">
            <span class="price-now" style="font-size:20px">${rupiah(p.harga_diskon)}</span>
            ${diskon ? `<span class="price-old">${rupiah(p.harga_normal)}</span>` : ''}
          </div>
          <div class="price-row">
            <span class="pill ${Number(p.stok) <= 0 ? 'out' : ''}">${Number(p.stok) <= 0 ? 'Stok habis' : 'Sisa ' + p.stok + ' porsi'}</span>
            <span class="pill plain">${esc(p.jenis_makanan || 'lainnya')}</span>
          </div>
          ${p.deskripsi ? `<p class="muted" style="font-size:12px;line-height:1.6">${esc(p.deskripsi)}</p>` : ''}
        </div>

        <div class="detail-block">
          <h2>Rincian</h2>
          <div class="spec-list">
            <div class="spec"><span>Batas konsumsi</span><strong>${esc(p.batas_konsumsi || 'Tidak ditentukan')}</strong></div>
            <div class="spec"><span>Cara penyimpanan</span><strong>${p.cara_penyimpanan === 'dingin' ? 'Suhu dingin' : 'Suhu ruang'}</strong></div>
            <div class="spec"><span>Penjual</span><strong>${esc(p.penjual_nama || 'Habisin')}</strong></div>
            <div class="spec"><span>Diambil</span><strong>Ambil sendiri di toko</strong></div>
          </div>
        </div>

        <div class="total-bar">
          <div class="total-row"><span>Total</span><strong>${rupiah(p.harga_diskon)}</strong></div>
          <div class="price-row" style="gap:8px">
            <button class="btn btn-primary" style="flex:1" type="button" data-action="keranjang" data-id="${p.id}" ${Number(p.stok) <= 0 ? 'disabled' : ''}>Tambah ke keranjang</button>
            <button class="btn btn-ghost" type="button" data-action="favorit" data-id="${p.id}" aria-pressed="${favorit}">
              ${favorit ? 'Tersimpan' : 'Favorit'}
            </button>
          </div>
        </div>
          </div>
        </div>
      </section>`;
  } catch (galat) {
    app.innerHTML = `${topBar('Detail produk', '', tombolKembali())}
      <section class="page"><div class="empty"><strong>Produk tidak ditemukan</strong>${esc(galat.message)}</div></section>`;
  }
}

/* ---------- halaman: keranjang ---------- */

async function halamanKeranjang() {
  tandaiNav('keranjang');
  if (!state.token) return halamanMasuk('Masuk dulu untuk membuka keranjang.');

  app.innerHTML = `${topBar('Keranjang', 'Periksa pesanan sebelum membayar')}
    <section class="page"><div id="isiKeranjang"><div class="skeleton" style="height:140px"></div></div></section>`;

  try {
    const item = await api('/keranjang');
    const wadah = document.querySelector('#isiKeranjang');

    if (!item.length) {
      wadah.innerHTML = `<div class="empty"><strong>Keranjang masih kosong</strong>Tambahkan makanan surplus dari beranda.</div>`;
      return;
    }

    const total = item.reduce((jumlah, i) => jumlah + Number(i.product.harga_diskon) * i.jumlah, 0);
    const totalItem = item.reduce((jumlah, i) => jumlah + i.jumlah, 0);

    wadah.innerHTML = `
      <div class="cart-grid">
      <div class="stack">
        ${item.map((i) => {
          const p = i.product;
          return `
            <div class="row-card">
              <div class="row-thumb">${gambarProduk(p)}</div>
              <div class="row-main">
                <h3>${esc(p.nama)}</h3>
                <p>${rupiah(p.harga_diskon)} / porsi · stok ${p.stok}</p>
              </div>
              <div class="row-side">
                <div class="stepper">
                  <button type="button" data-action="kurang" data-id="${i.id}" data-jumlah="${i.jumlah}" aria-label="Kurangi">&minus;</button>
                  <span>${i.jumlah}</span>
                  <button type="button" data-action="tambah" data-id="${i.id}" data-jumlah="${i.jumlah}" aria-label="Tambah">+</button>
                </div>
                <button class="btn btn-ghost btn-sm" type="button" data-action="hapus" data-id="${i.id}">Hapus</button>
              </div>
            </div>`;
        }).join('')}
      </div>

      <div class="cart-side">
        <div id="aiKeranjang"></div>
        <div class="total-bar">
          <div class="total-row"><span>${totalItem} porsi</span><strong>${rupiah(total)}</strong></div>
          <button class="btn btn-primary btn-block" type="button" data-action="checkout">Bayar dengan QR</button>
        </div>
      </div>
      </div>`;

    muatAiKeranjang();
  } catch (galat) {
    document.querySelector('#isiKeranjang').innerHTML =
      '<div class="empty"><strong>Gagal memuat keranjang</strong>' + esc(galat.message) + '</div>';
  }
}

async function muatAiKeranjang() {
  const wadah = document.querySelector('#aiKeranjang');
  if (!wadah) return;

  try {
    const data = await api('/ai/keranjang');
    const r = data.ringkasan || {};
    const mendesak = (r.segera_kedaluwarsa || []).map((i) => (typeof i === 'string' ? i : (i.nama || ''))).filter(Boolean);

    wadah.innerHTML = `
      <section class="ai-card">
        <div class="ai-card-head">
          <h2>Habisin AI mendeteksi keranjangmu</h2>
          <span class="ai-badge">${data.dari_gemini ? 'Gemini' : 'Lokal'}</span>
        </div>
        <div class="ai-metrics">
          <div class="ai-metric"><strong>${r.jumlah_item ?? 0}</strong><small>porsi</small></div>
          <div class="ai-metric"><strong>${rupiah(r.total ?? 0)}</strong><small>total</small></div>
          <div class="ai-metric"><strong>${rupiah(r.hemat ?? 0)}</strong><small>hemat</small></div>
        </div>
        ${mendesak.length ? `<p><strong style="color:var(--amber-ink)">Segera dihabiskan:</strong> ${mendesak.map((i) => esc(i.nama)).join(', ')}</p>` : ''}
        ${r.saran ? `<p>${esc(r.saran)}</p>` : ''}
        <form class="ai-form" id="formAiKeranjang">
          <input id="pertanyaanKeranjang" placeholder="Tanya soal isi keranjang" aria-label="Pertanyaan tentang keranjang">
          <button type="submit">Tanya AI</button>
        </form>
        <p class="ai-answer hidden" id="jawabanKeranjang"></p>
      </section>`;

    document.querySelector('#formAiKeranjang').addEventListener('submit', async (e) => {
      e.preventDefault();
      const input = document.querySelector('#pertanyaanKeranjang');
      const kotak = document.querySelector('#jawabanKeranjang');
      const pertanyaan = input.value.trim();
      if (!pertanyaan) return;

      kotak.classList.remove('hidden');
      kotak.textContent = 'Habisin AI sedang membaca keranjangmu...';
      try {
        const hasil = await api('/ai/tanya-keranjang', { method: 'POST', body: JSON.stringify({ pertanyaan }) });
        kotak.textContent = hasil.jawaban || 'Belum ada jawaban.';
      } catch (galat) {
        kotak.textContent = 'Gagal bertanya: ' + galat.message;
      }
    });
  } catch {
    wadah.innerHTML = '';
  }
}

/* ---------- pembayaran QR ---------- */

async function checkout() {
  try {
    const sesi = await api('/keranjang/checkout', { method: 'POST' });
    const qr = await api('/keranjang/checkout/' + sesi.session_id + '/qr');
    bukaQr(qr.gambar_qr, qr.url, qr.berlaku_sampai || sesi.berlaku_sampai, () => {
      api('/keranjang/checkout/' + sesi.session_id + '/status').then((s) => s.status === 'dibayar');
      return api('/keranjang/checkout/' + sesi.session_id + '/status');
    }, async () => {
      const segar = await api('/keranjang/checkout/' + sesi.session_id + '/refresh', { method: 'POST' });
      return segar;
    }, () => {
      toast('Pembayaran berhasil. Keranjang sudah dikosongkan.');
      halamanKeranjang();
    });
  } catch (galat) {
    toast(galat.message);
  }
}

async function bayarPesanan(orderId) {
  try {
    const qr = await api('/pesanan/' + orderId + '/qr');
    bukaQr(qr.gambar_qr, qr.url, qr.berlaku_sampai, null, null, () => {
      muatPesanan();
    }, 'Pindai QR untuk membayar pesanan ini.');
  } catch (galat) {
    toast(galat.message);
  }
}

function srcQr(gambar) {
  if (!gambar) return '';
  return String(gambar).startsWith('data:') ? gambar : 'data:image/png;base64,' + gambar;
}

function bukaQr(gambar, url, berlakuSampai, cekStatus, segarkan, selesai, hint) {
  const modal = document.querySelector('#qrModal');
  document.querySelector('#qrImage').src = srcQr(gambar);
  document.querySelector('#qrHint').textContent = url || hint || 'Pindai lewat kamera ponsel lain.';
  modal.hidden = false;

  state.checkout = { berlakuSampai, cekStatus, segarkan, selesai };
  mulaiHitungMundur();
  if (cekStatus) mulaiPolling();
}

function mulaiHitungMundur() {
  clearInterval(state.timer);
  const label = document.querySelector('#qrTimer');
  const segarkan = () => {
    if (!state.checkout) return;
    const sisa = sisaDetik(state.checkout.berlakuSampai);
    label.textContent = sisa > 0 ? 'Berlaku ' + sisa + ' detik lagi' : 'Kode kedaluwarsa, buat QR baru';
    if (sisa <= 0) clearInterval(state.timer);
  };
  segarkan();
  state.timer = setInterval(segarkan, 1000);
}

function mulaiPolling() {
  clearInterval(state.poll);
  state.poll = setInterval(async () => {
    try {
      const status = await state.checkout.cekStatus();
      if (status && status.status === 'dibayar') {
        const selesai = state.checkout.selesai;
        tutupQr();
        toast('Pembayaran berhasil.');
        if (selesai) selesai();
      }
    } catch { /* coba lagi */ }
  }, 3000);
}

function tutupQr() {
  clearInterval(state.timer);
  clearInterval(state.poll);
  state.timer = null;
  state.poll = null;
  state.checkout = null;
  document.querySelector('#qrModal').hidden = true;
}

async function segarkanQr() {
  if (!state.checkout || !state.checkout.segarkan) return;
  try {
    const qr = await state.checkout.segarkan();
    document.querySelector('#qrImage').src = srcQr(qr.gambar_qr);
    document.querySelector('#qrHint').textContent = qr.url || document.querySelector('#qrHint').textContent;
    state.checkout.berlakuSampai = qr.berlaku_sampai;
    mulaiHitungMundur();
  } catch (galat) {
    toast(galat.message);
  }
}

/* ---------- halaman: pesanan ---------- */

async function halamanPesanan() {
  tandaiNav('pesanan');
  if (!state.token) return halamanMasuk('Masuk dulu untuk melihat pesanan.');

  app.innerHTML = `${topBar('Pesanan', 'Status pembayaran dan pengambilan')}
    <section class="page">
      <div class="chips" id="filterPesanan">
        <button class="chip" type="button" data-status="" aria-pressed="true">Semua</button>
        <button class="chip" type="button" data-status="belum_dibayar" aria-pressed="false">Belum dibayar</button>
        <button class="chip" type="button" data-status="sudah_dibayar" aria-pressed="false">Sudah dibayar</button>
      </div>
      <div id="isiPesanan"><div class="skeleton" style="height:120px"></div></div>
    </section>`;

  await muatPesanan();
}

async function muatPesanan(status = '') {
  const wadah = document.querySelector('#isiPesanan');
  if (!wadah) return;

  try {
    const daftar = await api('/pesanan/saya' + (status ? '?status=' + encodeURIComponent(status) : ''));
    if (!daftar.length) {
      wadah.innerHTML = '<div class="empty"><strong>Belum ada pesanan</strong>Pesanan yang kamu buat akan tampil di sini.</div>';
      return;
    }

    wadah.innerHTML = '<div class="stack">' + daftar.map((o) => {
      const lunas = o.status_bayar === 'sudah_dibayar';
      const selesai = o.status === 'selesai';
      return `
        <div class="row-card" style="align-items:flex-start;flex-direction:column;gap:10px">
          <div style="display:flex;gap:12px;align-items:center;width:100%">
            <div class="row-main">
              <h3>${esc(o.product_nama || 'Produk #' + o.product_id)}</h3>
              <p>${o.jumlah} porsi · ${rupiah(o.total_harga)}</p>
              <p>${tanggalIndo(o.payment_expires_at || '')}</p>
            </div>
            <div class="row-side">
              <span class="pill ${lunas ? '' : 'warn'}">${lunas ? 'Sudah dibayar' : 'Belum dibayar'}</span>
              <span class="pill plain">${esc(o.status || '-')}</span>
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;width:100%">
            ${lunas ? '' : `<button class="btn btn-primary btn-sm" type="button" data-action="bayarPesanan" data-id="${o.id}">Bayar QR</button>`}
            ${lunas ? '' : `<button class="btn btn-ghost btn-sm" type="button" data-action="batalPesanan" data-id="${o.id}">Batalkan</button>`}
            <button class="btn btn-ghost btn-sm" type="button" data-action="simpanStruk" data-id="${o.id}">Simpan struk</button>
            ${selesai ? `<button class="btn btn-soft btn-sm" type="button" data-action="ulasPesanan" data-id="${o.id}">Beri ulasan</button>` : ''}
          </div>
        </div>`;
    }).join('') + '</div>';
  } catch (galat) {
    wadah.innerHTML = '<div class="empty"><strong>Gagal memuat pesanan</strong>' + esc(galat.message) + '</div>';
  }
}

/* ---------- halaman: struk ---------- */

async function halamanStruk() {
  tandaiNav('profil');
  if (!state.token) return halamanMasuk('Masuk dulu untuk membuka struk.');

  app.innerHTML = `${topBar('Struk tersimpan', 'Tersimpan di basis data', tombolKembali('#/profil'))}
    <section class="page"><div id="isiStruk"><div class="skeleton" style="height:120px"></div></div></section>`;

  try {
    const daftar = await api('/struk');
    const wadah = document.querySelector('#isiStruk');

    if (!daftar.length) {
      wadah.innerHTML = '<div class="empty"><strong>Belum ada struk</strong>Simpan struk dari halaman Pesanan.</div>';
      return;
    }

    wadah.innerHTML = '<div class="stack">' + daftar.map((s) => `
      <div class="row-card">
        <div class="row-main">
          <h3>${esc(s.nama_berkas)}</h3>
          <p>Pesanan #${s.order_id} · ${rupiah(s.total_harga)}</p>
          <p>${tanggalIndo(s.dibuat_pada)}</p>
        </div>
        <div class="row-side">
          <button class="btn btn-ghost btn-sm" type="button" data-action="lihatStruk" data-id="${s.id}">Lihat</button>
        </div>
      </div>`).join('') + '</div>';
  } catch (galat) {
    document.querySelector('#isiStruk').innerHTML =
      '<div class="empty"><strong>Gagal memuat struk</strong>' + esc(galat.message) + '</div>';
  }
}

async function lihatStruk(id) {
  try {
    const s = await api('/struk/' + id);
    bukaSheet(`
      <h2>${esc(s.nama_berkas)}</h2>
      <pre class="ai-answer" style="white-space:pre-wrap;font-family:inherit;margin:0">${esc(s.isi)}</pre>
      <div class="modal-actions"><button class="btn btn-primary" type="button" data-action="tutupSheet">Tutup</button></div>`);
  } catch (galat) {
    toast(galat.message);
  }
}

/* ---------- halaman: favorit ---------- */

async function halamanFavorit() {
  tandaiNav('favorit');
  if (!state.token) return halamanMasuk('Masuk dulu untuk membuka favorit.');

  app.innerHTML = `${topBar('Favorit', 'Produk yang ingin kamu pantau')}
    <section class="page"><div id="isiFavorit"><div class="skeleton" style="height:120px"></div></div></section>`;

  try {
    const daftar = await api('/favorit');
    state.favorit = daftar;
    const wadah = document.querySelector('#isiFavorit');

    if (!daftar.length) {
      wadah.innerHTML = '<div class="empty"><strong>Belum ada favorit</strong>Tekan ikon hati pada produk untuk menyimpannya.</div>';
      return;
    }

    wadah.innerHTML = '<div class="stack">' + daftar.map((f) => {
      const p = f.product || {};
      return `
        <div class="row-card">
          <div class="row-thumb">${gambarProduk(p)}</div>
          <div class="row-main">
            <h3>${esc(p.nama || 'Produk')}</h3>
            <p>${rupiah(p.harga_diskon)} ${f.catatan ? '· ' + esc(f.catatan) : ''}</p>
          </div>
          <div class="row-side">
            <button class="btn btn-ghost btn-sm" type="button" data-action="catatanFavorit" data-id="${f.id}" data-catatan="${esc(f.catatan || '')}">Catatan</button>
            <button class="btn btn-danger btn-sm" type="button" data-action="hapusFavorit" data-id="${f.id}">Hapus</button>
          </div>
        </div>`;
    }).join('') + '</div>';
  } catch (galat) {
    document.querySelector('#isiFavorit').innerHTML =
      '<div class="empty"><strong>Gagal memuat favorit</strong>' + esc(galat.message) + '</div>';
  }
}

/* ---------- halaman: ulasan saya ---------- */

async function halamanUlasan() {
  tandaiNav('profil');
  if (!state.token) return halamanMasuk('Masuk dulu untuk melihat ulasan.');

  app.innerHTML = `${topBar('Ulasan saya', 'Penilaian yang sudah kamu tulis', tombolKembali('#/profil'))}
    <section class="page"><div id="isiUlasan"><div class="skeleton" style="height:120px"></div></div></section>`;

  try {
    const daftar = await api('/ulasan/saya');
    const wadah = document.querySelector('#isiUlasan');

    if (!daftar.length) {
      wadah.innerHTML = '<div class="empty"><strong>Belum ada ulasan</strong>Ulasan bisa ditulis setelah pesanan selesai.</div>';
      return;
    }

    wadah.innerHTML = '<div class="stack">' + daftar.map((u) => `
      <div class="row-card">
        <div class="row-main">
          <h3><span class="stars">${bintang(u.rating)}</span></h3>
          <p>${esc(u.komentar || 'Tanpa komentar.')}</p>
        </div>
        <div class="row-side">
          <button class="btn btn-ghost btn-sm" type="button" data-action="ubahUlasan" data-id="${u.id}" data-rating="${u.rating}" data-komentar="${esc(u.komentar || '')}">Ubah</button>
          <button class="btn btn-danger btn-sm" type="button" data-action="hapusUlasan" data-id="${u.id}">Hapus</button>
        </div>
      </div>`).join('') + '</div>';
  } catch (galat) {
    document.querySelector('#isiUlasan').innerHTML =
      '<div class="empty"><strong>Gagal memuat ulasan</strong>' + esc(galat.message) + '</div>';
  }
}

/* ---------- halaman: toko ---------- */

async function halamanToko() {
  tandaiNav('beranda');
  app.innerHTML = `${topBar('Toko penjual', 'Semua penjual di Habisin', tombolKembali())}
    <section class="page"><div id="isiToko"><div class="skeleton" style="height:120px"></div></div></section>`;

  try {
    const daftar = await api('/toko');
    const wadah = document.querySelector('#isiToko');

    if (!daftar.length) {
      wadah.innerHTML = '<div class="empty"><strong>Belum ada penjual</strong></div>';
      return;
    }

    wadah.innerHTML = '<div class="stack">' + daftar.map((s) => `
      <a class="row-card" href="#/toko/${s.id}" style="color:inherit">
        <div class="row-thumb">${esc((s.nama || 'T').charAt(0).toUpperCase())}</div>
        <div class="row-main">
          <h3>${esc(s.nama)}</h3>
          <p>${(s.produk || []).length} produk tersedia</p>
        </div>
        <div class="row-side"><span class="chev" style="color:var(--faint)">›</span></div>
      </a>`).join('') + '</div>';
  } catch (galat) {
    document.querySelector('#isiToko').innerHTML =
      '<div class="empty"><strong>Gagal memuat toko</strong>' + esc(galat.message) + '</div>';
  }
}

async function halamanTokoDetail(id) {
  tandaiNav('beranda');
  app.innerHTML = `${topBar('Toko', '', tombolKembali('#/toko'))}
    <section class="page"><div id="isiTokoDetail"><div class="skeleton" style="height:120px"></div></div></section>`;

  try {
    const s = await api('/toko/' + id);
    const produk = s.produk || [];
    document.querySelector('#isiTokoDetail').innerHTML = `
      <div class="profile-card">
        <div class="profile-avatar">${esc((s.nama || 'T').charAt(0).toUpperCase())}</div>
        <div><h1>${esc(s.nama || 'Toko')}</h1><p>${produk.length} produk tersedia</p></div>
      </div>
      <div class="grid" style="margin-top:16px">
        ${produk.length ? produk.map(kartuProduk).join('') : '<div class="empty" style="grid-column:1/-1"><strong>Belum ada produk</strong></div>'}
      </div>`;
  } catch (galat) {
    document.querySelector('#isiTokoDetail').innerHTML =
      '<div class="empty"><strong>Gagal memuat toko</strong>' + esc(galat.message) + '</div>';
  }
}

/* ---------- halaman: Habisin AI ---------- */

async function halamanAi() {
  tandaiNav('beranda');

  app.innerHTML = `${topBar('Habisin AI', 'Asisten belanja & cek foto makanan', tombolKembali())}
    <section class="page">
      <div id="cekFotoPanel"></div>
      <div class="stack" id="chatAi">
        <div class="ai-answer">Halo! Kamu bisa unggah foto buah/makanan di atas untuk cari produk atau cek tampilan kesegarannya, atau tanya langsung di bawah.</div>
        ${state.aiChat.map((c) => `<div class="ai-answer" style="background:${c.peran === 'saya' ? 'var(--chat-user)' : 'var(--surface)'}">${esc(c.teks)}</div>`).join('')}
      </div>
      <form class="ai-form" id="formAiPenuh">
        <input id="aiPenuh" placeholder="Tulis pertanyaan" aria-label="Pertanyaan untuk Habisin AI">
        <button type="submit">Kirim</button>
      </form>
    </section>`;

  renderCekFotoPanel('pembeli');

  document.querySelector('#formAiPenuh').addEventListener('submit', async (e) => {
    e.preventDefault();
    const input = document.querySelector('#aiPenuh');
    const pertanyaan = input.value.trim();
    if (!pertanyaan) return;

    const chat = document.querySelector('#chatAi');
    chat.insertAdjacentHTML('beforeend', `<div class="ai-answer" style="background:var(--chat-user)">${esc(pertanyaan)}</div>`);
    const tunggu = document.createElement('div');
    tunggu.className = 'ai-answer';
    tunggu.textContent = 'Mengetik...';
    chat.appendChild(tunggu);
    input.value = '';

    try {
      const data = await api('/ai/chat', { method: 'POST', body: JSON.stringify({ pesan: pertanyaan }) });
      tunggu.textContent = bersihkanTeksAi(data.jawaban || 'Belum ada jawaban.');
      state.aiChat.push({ peran: 'saya', teks: pertanyaan }, { peran: 'ai', teks: tunggu.textContent });
    } catch (galat) {
      tunggu.textContent = 'Gagal menghubungi AI: ' + galat.message;
    }
    tunggu.scrollIntoView({ behavior: 'smooth', block: 'end' });
  });
}

/* ---------- halaman: penjual ---------- */

async function halamanPenjual() {
  tandaiNav('profil');
  if (!state.token) return halamanMasuk('Masuk sebagai penjual untuk membuka dashboard.');
  if (state.me && state.me.peran !== 'penjual') {
    app.innerHTML = `${topBar('Dashboard penjual', '', tombolKembali('#/profil'))}
      <section class="page"><div class="empty"><strong>Khusus akun penjual</strong>Masuk dengan akun penjual untuk mengelola produk.</div></section>`;
    return;
  }

  app.innerHTML = `${topBar('Dashboard penjual', 'Kelola produk dan pesanan', tombolKembali('#/profil'))}
    <section class="page">
      <div id="ringkasanPenjual"></div>
      <div id="cekFotoPanel"></div>
      <div class="section-head"><h2>Produk saya</h2><button class="btn btn-soft btn-sm" type="button" data-action="produkBaru">Tambah</button></div>
      <div id="produkPenjual"><div class="skeleton" style="height:120px"></div></div>
      <div class="section-head"><h2>Pesanan masuk</h2><button class="btn btn-ghost btn-sm" type="button" data-action="unduhCsv">Unduh CSV</button></div>
      <div id="pesananPenjual"><div class="skeleton" style="height:120px"></div></div>
    </section>`;

  muatRingkasanPenjual();
  renderCekFotoPanel('penjual');
  muatProdukPenjual();
  muatPesananPenjual();
}

function renderCekFotoPanel(mode = null) {
  const wadah = document.querySelector('#cekFotoPanel');
  if (!wadah) return;
  const activeMode = mode || (location.hash === '#/penjual' ? 'penjual' : 'pembeli');
  const isPenjualMode = activeMode === 'penjual';
  const cf = state.cekFoto;
  const namaFile = cf.file ? cf.file.name : 'Pilih foto JPG atau PNG';
  const infoFile = cf.file
    ? `${(cf.file.size / (1024 * 1024)).toFixed(2)} MB · siap diperiksa`
    : `Maksimal ${CEK_FOTO_MAKS_MB} MB`;

  let hasilHtml = '';
  if (cf.hasil) {
    const h = cf.hasil;
    const isKalori = h.jenis === 'kalori';
    const isMakanan = h.jenis === 'makanan' || h.jenis === 'makanan_indo';
    const pct = Math.max(0, Math.min(100, Number(h.keyakinan) || 0));
    const isBusuk = h.jenis === 'buah' && String(h.label || '').toLowerCase() === 'busuk';
    const kelas = isKalori ? 'ok' : (!h.yakin ? 'warn' : (isBusuk ? 'bad' : 'ok'));
    const komponen = Array.isArray(h.komponen) ? h.komponen : [];
    const pakaiKomponen = komponen.length && (!h.yakin || komponen.length >= 2);
    const labelTampil = pakaiKomponen ? komponen.join(', ') : h.label;
    const kataCari = pakaiKomponen ? komponen[0] : h.label;
    const judul = isKalori
      ? 'Perkiraan nutrisi (per 100g)'
      : (h.jenis === 'buah'
        ? (isBusuk ? 'Tampilan: kurang segar' : 'Tampilan: segar')
        : `Terdeteksi: ${labelTampil}`);
    const n = h.nutrisi;
    const nutrisiHtml = n ? `
      <div class="cek-foto-nutrisi">
        <div class="cek-foto-nutrisi-item"><strong>${Number(n.calories || 0).toLocaleString('id-ID')} kkal</strong><small>Kalori</small></div>
        <div class="cek-foto-nutrisi-item"><strong>${Number(n.protein || 0).toLocaleString('id-ID')} g</strong><small>Protein</small></div>
        <div class="cek-foto-nutrisi-item"><strong>${Number(n.fat || 0).toLocaleString('id-ID')} g</strong><small>Lemak</small></div>
        <div class="cek-foto-nutrisi-item"><strong>${Number(n.carbs || 0).toLocaleString('id-ID')} g</strong><small>Karbo</small></div>
      </div>` : '';
    const komponenHtml = komponen.length ? `
      <div class="cek-foto-komponen">
        <small>Isi piring terdeteksi</small>
        <div class="cek-foto-komponen-list">
          ${komponen.map((k) => `<span class="cek-foto-tag">${esc(k)}</span>`).join('')}
        </div>
      </div>` : '';
    const aksiUtama = isPenjualMode
      ? `<button class="btn btn-soft btn-sm" type="button" data-action="cekFotoPakai">Gunakan di form produk</button>`
      : `${isMakanan ? `<button class="btn btn-soft btn-sm" type="button" data-action="cekFotoCari">Cari "${esc(kataCari)}"</button>` : ''}
         <button class="btn btn-soft btn-sm" type="button" data-action="cekFotoTanya">Tanya tips AI</button>`;
    hasilHtml = `
      <div class="cek-foto-result ${kelas}">
        <div class="cek-foto-result-head">
          <strong>${esc(judul)}</strong>
        </div>
        ${komponenHtml}
        ${nutrisiHtml}
        <p>${esc(h.pesan || '')}</p>
        <div class="cek-foto-actions">
          ${aksiUtama}
          <button class="btn btn-ghost btn-sm" type="button" data-action="cekFotoReset">Foto ulang</button>
        </div>
      </div>`;
  }

  const judulPanel = isPenjualMode ? 'Cek foto produk' : 'Cari & cek foto makanan';
  const deskripsiPanel = isPenjualMode
    ? 'Pilih jenis foto untuk melihat saran kondisi buah/sayur atau tebakan jenis makanan sekaligus perkiraan kalori. Hasil hanya saran; kategori tetap bisa diubah manual.'
    : 'Unggah foto buah/sayur untuk cek tampilan kesegaran, atau foto makanan untuk cari produk serupa sekaligus perkiraan kalori & nutrisi per 100g.';

  wadah.innerHTML = `
    <section class="ai-card cek-foto-card">
      <div class="ai-card-head">
        <h2>${judulPanel}</h2>
        <span class="ai-badge">AI</span>
      </div>
      <p>${deskripsiPanel}</p>
      <div class="cek-foto-jenis" role="group" aria-label="Pilih jenis foto">
        <button class="chip" type="button" data-action="cekFotoJenis" data-cek-jenis="buah" aria-pressed="${cf.jenis === 'buah'}">Buah / Sayur</button>
        <button class="chip" type="button" data-action="cekFotoJenis" data-cek-jenis="makanan" aria-pressed="${cf.jenis === 'makanan'}">Makanan &amp; Kalori</button>
      </div>
      <label class="cek-foto-picker" for="inputCekFoto">
        <span class="cek-foto-preview">
          ${cf.previewUrl ? `<img src="${esc(cf.previewUrl)}" alt="Pratinjau foto">` : 'Foto'}
        </span>
        <span class="cek-foto-meta">
          <strong>${esc(namaFile)}</strong>
          <small>${esc(infoFile)}</small>
        </span>
        <span class="btn btn-ghost btn-sm">Pilih</span>
      </label>
      <input id="inputCekFoto" type="file" accept="image/jpeg,image/png" hidden>
      ${cf.error ? `<p class="form-error">${esc(cf.error)}</p>` : ''}
      <div class="cek-foto-actions">
        <button class="btn btn-primary btn-sm" type="button" data-action="cekFotoKirim" ${(!cf.file || cf.loading) ? 'disabled' : ''}>
          ${cf.loading ? 'Memeriksa...' : 'Cek foto'}
        </button>
      </div>
      ${hasilHtml}
      <p class="cek-foto-disclaimer" role="note">
        <strong>Disclaimer:</strong> Hasil deteksi makanan, tampilan kesegaran buah/sayur, serta estimasi kalori &amp; nutrisi hanya perkiraan visual berbasis AI dan bisa keliru. Hasil ini bukan jaminan keamanan konsumsi maupun pengganti pemeriksaan fisik (bau, tekstur, rasa, batas konsumsi) atau saran ahli gizi/kesehatan.
      </p>
    </section>`;
}

function pilihFileCekFoto(file) {
  const cf = state.cekFoto;
  if (cf.previewUrl) {
    URL.revokeObjectURL(cf.previewUrl);
    cf.previewUrl = '';
  }
  cf.hasil = null;
  cf.error = '';

  if (!file) {
    cf.file = null;
    renderCekFotoPanel();
    return;
  }
  if (!CEK_FOTO_TIPE.includes(file.type)) {
    cf.file = null;
    cf.error = 'Format foto harus JPG atau PNG.';
    renderCekFotoPanel();
    return;
  }
  if (file.size > CEK_FOTO_MAKS_MB * 1024 * 1024) {
    cf.file = null;
    cf.error = `Ukuran foto maksimal ${CEK_FOTO_MAKS_MB} MB.`;
    renderCekFotoPanel();
    return;
  }
  cf.file = file;
  cf.previewUrl = URL.createObjectURL(file);
  renderCekFotoPanel();
}

async function kirimCekFoto() {
  const cf = state.cekFoto;
  if (!cf.file || cf.loading) return;
  cf.loading = true;
  cf.error = '';
  cf.hasil = null;
  renderCekFotoPanel();

  const body = new FormData();
  body.append('jenis', cf.jenis);
  body.append('foto', cf.file);

  try {
    cf.hasil = await api('/ai/cek-foto', { method: 'POST', body });
  } catch (galat) {
    cf.error = galat.message || 'Gagal memeriksa foto.';
  } finally {
    cf.loading = false;
    renderCekFotoPanel();
  }
}

async function muatRingkasanPenjual() {
  const wadah = document.querySelector('#ringkasanPenjual');
  if (!wadah) return;
  try {
    const r = await api('/ai/ringkasan-penjualan');
    wadah.innerHTML = `
      <section class="ai-card">
        <div class="ai-card-head"><h2>Ringkasan penjualan</h2><span class="ai-badge">AI</span></div>
        <div class="ai-metrics">
          <div class="ai-metric"><strong>${r.jumlah_pesanan ?? 0}</strong><small>pesanan</small></div>
          <div class="ai-metric"><strong>${rupiah(r.pendapatan ?? 0)}</strong><small>pendapatan</small></div>
          <div class="ai-metric"><strong>${r.jumlah_porsi ?? 0}</strong><small>porsi</small></div>
        </div>
        ${r.ringkasan ? `<p>${esc(r.ringkasan)}</p>` : ''}
      </section>`;
  } catch {
    wadah.innerHTML = '';
  }
}

async function muatProdukPenjual() {
  const wadah = document.querySelector('#produkPenjual');
  if (!wadah) return;
  try {
    const daftar = await api('/produk/penjual');
    wadah.innerHTML = daftar.length ? '<div class="stack">' + daftar.map((p) => `
      <div class="row-card">
        <div class="row-thumb">${gambarProduk(p)}</div>
        <div class="row-main">
          <h3>${esc(p.nama)}</h3>
          <p>${rupiah(p.harga_diskon)} · stok ${p.stok}</p>
        </div>
        <div class="row-side">
          <button class="btn btn-ghost btn-sm" type="button" data-action="produkUbah" data-id="${p.id}">Ubah</button>
          <button class="btn btn-danger btn-sm" type="button" data-action="produkHapus" data-id="${p.id}">Hapus</button>
        </div>
      </div>`).join('') + '</div>'
      : '<div class="empty"><strong>Belum ada produk</strong>Tekan Tambah untuk menjual makanan surplus.</div>';
  } catch (galat) {
    wadah.innerHTML = '<div class="empty"><strong>Gagal memuat produk</strong>' + esc(galat.message) + '</div>';
  }
}

async function muatPesananPenjual() {
  const wadah = document.querySelector('#pesananPenjual');
  if (!wadah) return;
  try {
    const daftar = await api('/pesanan/semua');
    wadah.innerHTML = daftar.length ? '<div class="stack">' + daftar.slice(0, 10).map((o) => `
      <div class="row-card">
        <div class="row-main">
          <h3>${esc(o.product_nama || 'Produk #' + o.product_id)}</h3>
          <p>${o.jumlah} porsi · ${rupiah(o.total_harga)}</p>
        </div>
        <div class="row-side">
          <span class="pill ${o.status_bayar === 'sudah_dibayar' ? '' : 'warn'}">${o.status_bayar === 'sudah_dibayar' ? 'Dibayar' : 'Belum'}</span>
          <select class="pill" data-action="ubahStatus" data-id="${o.id}" aria-label="Ubah status pesanan">
            ${['menunggu', 'diproses', 'siap_diambil', 'selesai', 'dibatalkan'].map((s) =>
              `<option value="${s}" ${o.status === s ? 'selected' : ''}>${s.replace('_', ' ')}</option>`).join('')}
          </select>
        </div>
      </div>`).join('') + '</div>'
      : '<div class="empty"><strong>Belum ada pesanan masuk</strong></div>';
  } catch (galat) {
    wadah.innerHTML = '<div class="empty"><strong>Gagal memuat pesanan</strong>' + esc(galat.message) + '</div>';
  }
}

function formProduk(p = null) {
  return `
    <h2>${p && p.id ? 'Ubah produk' : 'Produk baru'}</h2>
    <form id="formProduk" style="display:flex;flex-direction:column;gap:12px">
      <label class="field"><span>Nama</span><input name="nama" required value="${esc(p ? p.nama : '')}"></label>
      <label class="field"><span>Deskripsi</span><textarea name="deskripsi">${esc(p ? p.deskripsi || '' : '')}</textarea></label>
      <label class="field"><span>Harga normal</span><input name="harga_normal" type="number" min="1" required value="${p ? p.harga_normal : ''}"></label>
      <label class="field"><span>Harga diskon</span><input name="harga_diskon" type="number" min="1" required value="${p ? p.harga_diskon : ''}"></label>
      <label class="field"><span>Stok</span><input name="stok" type="number" min="0" required value="${p ? p.stok : ''}"></label>
      <label class="field"><span>Jenis</span>
        <select name="jenis_makanan">
          ${['makanan', 'minuman', 'roti', 'lainnya'].map((j) => `<option value="${j}" ${p && p.jenis_makanan === j ? 'selected' : ''}>${j}</option>`).join('')}
        </select>
      </label>
      <label class="field"><span>Penyimpanan</span>
        <select name="cara_penyimpanan">
          <option value="suhu_ruang" ${p && p.cara_penyimpanan === 'suhu_ruang' ? 'selected' : ''}>Suhu ruang</option>
          <option value="dingin" ${p && p.cara_penyimpanan === 'dingin' ? 'selected' : ''}>Dingin</option>
        </select>
      </label>
      <label class="field"><span>Batas konsumsi</span><input name="batas_konsumsi" placeholder="2026-12-01 20:00" value="${esc(p ? p.batas_konsumsi || '' : '')}"></label>
      <p class="form-error" id="galatProduk"></p>
      <div class="modal-actions">
        <button class="btn btn-ghost" type="button" data-action="tutupSheet">Batal</button>
        <button class="btn btn-primary" type="submit">Simpan</button>
      </div>
    </form>`;
}

function bukaSheet(html) {
  const sheet = document.querySelector('#sheet');
  document.querySelector('#sheetBody').innerHTML = html;
  sheet.hidden = false;
}

function tutupSheet() {
  document.querySelector('#sheet').hidden = true;
}

async function simpanProduk(id, form) {
  const data = new FormData(form);
  const body = {
    nama: String(data.get('nama') || '').trim(),
    deskripsi: String(data.get('deskripsi') || '').trim(),
    harga_normal: Number(data.get('harga_normal')),
    harga_diskon: Number(data.get('harga_diskon')),
    stok: Number(data.get('stok')),
    jenis_makanan: data.get('jenis_makanan'),
    cara_penyimpanan: data.get('cara_penyimpanan'),
    batas_konsumsi: String(data.get('batas_konsumsi') || '').trim() || null,
  };

  try {
    if (id) await api('/produk/' + id, { method: 'PUT', body: JSON.stringify(body) });
    else await api('/produk', { method: 'POST', body: JSON.stringify(body) });
    tutupSheet();
    toast(id ? 'Produk diperbarui' : 'Produk ditambahkan');
    muatProdukPenjual();
  } catch (galat) {
    document.querySelector('#galatProduk').textContent = galat.message;
  }
}

/* ---------- halaman: profil ---------- */

async function halamanProfil() {
  tandaiNav('profil');
  if (!state.token) return halamanMasuk('Masuk untuk membuka profil.');

  app.innerHTML = `${topBar('Profil', 'Akun dan pengaturan')}
    <section class="page"><div id="isiProfil"><div class="skeleton" style="height:140px"></div></div></section>`;

  try {
    state.me = await api('/auth/me');
    perbaruiSisi();
    gambarProfil();
  } catch (galat) {
    document.querySelector('#isiProfil').innerHTML =
      '<div class="empty"><strong>Gagal memuat profil</strong>' + esc(galat.message) + '</div>';
  }
}

function gambarProfil() {
  const wadah = document.querySelector('#isiProfil');
  if (!wadah || !state.me) return;

  const penjual = state.me.peran === 'penjual';
  wadah.innerHTML = `
    <div class="profile-card">
      <div class="profile-avatar">${avatarProfil()}</div>
      <div style="flex:1;min-width:0">
        <h1>${esc(state.me.nama)}</h1>
        <p>${esc(state.me.email)}</p>
        <span class="pill ${penjual ? 'info' : ''}" style="margin-top:6px">${penjual ? 'Penjual' : 'Pembeli'}</span>
      </div>
      <button class="btn btn-ghost btn-sm" type="button" data-action="ubahProfil">Ubah</button>
    </div>

    <div class="detail-block" style="margin-top:16px">
      <div class="section-head"><h2>Foto profil</h2><span>Disimpan di server</span></div>
      <p class="muted">Berkas disimpan pada penyimpanan lokal server dan dibaca kembali lewat URL media.</p>
      <div class="price-row" style="gap:8px">
        <button class="btn btn-primary btn-sm" type="button" data-action="gantiFoto">Pilih foto</button>
        ${state.me.foto_url ? '<button class="btn btn-danger btn-sm" type="button" data-action="hapusFoto">Hapus foto</button>' : ''}
      </div>
      <input type="file" id="inputFoto" accept="${FOTO_TIPE.join(',')}" hidden>
    </div>

    <div class="menu-list" style="margin-top:16px">
      ${penjual ? `<button class="menu-item" type="button" data-action="kePenjual">
        <span class="menu-icon"><svg viewBox="0 0 24 24"><path d="M4 9h16l-1 11H5L4 9z"/><path d="M9 9V6a3 3 0 0 1 6 0v3"/></svg></span>
        <span>Dashboard penjual</span><span class="chev">›</span>
      </button>` : `<a class="menu-item" href="#/favorit">
        <span class="menu-icon"><svg viewBox="0 0 24 24"><path d="M12 20s-7-4.4-7-9.3A3.7 3.7 0 0 1 12 8a3.7 3.7 0 0 1 7 2.7C19 15.6 12 20 12 20z"/></svg></span>
        <span>Favorit saya</span><span class="chev">›</span>
      </a>`}
      <a class="menu-item" href="#/pesanan">
        <span class="menu-icon"><svg viewBox="0 0 24 24"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/></svg></span>
        <span>Pesanan saya</span><span class="chev">›</span>
      </a>
      <a class="menu-item" href="#/struk">
        <span class="menu-icon"><svg viewBox="0 0 24 24"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 16h6"/></svg></span>
        <span>Struk tersimpan</span><span class="chev">›</span>
      </a>
      <a class="menu-item" href="#/ulasan">
        <span class="menu-icon"><svg viewBox="0 0 24 24"><path d="M12 4l2.4 5 5.6.8-4 3.9 1 5.5-5-2.7-5 2.7 1-5.5-4-3.9 5.6-.8z"/></svg></span>
        <span>Ulasan saya</span><span class="chev">›</span>
      </a>
      <a class="menu-item" href="#/ai">
        <span class="menu-icon"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/></svg></span>
        <span>Habisin AI</span><span class="chev">›</span>
      </a>
    </div>

    <div style="margin-top:16px">
      <button class="btn btn-danger btn-block" type="button" data-action="keluar">Keluar dari akun</button>
    </div>`;
}

function formProfil() {
  return `
    <h2>Ubah profil</h2>
    <form id="formProfil" style="display:flex;flex-direction:column;gap:12px">
      <label class="field"><span>Nama</span><input name="nama" required minlength="2" value="${esc(state.me.nama)}"></label>
      <label class="field"><span>Email</span><input name="email" type="email" required value="${esc(state.me.email)}"></label>
      <label class="field"><span>Password lama</span><input name="password_lama" type="password" autocomplete="current-password" placeholder="Wajib bila ganti password"></label>
      <label class="field"><span>Password baru</span><input name="password_baru" type="password" minlength="8" autocomplete="new-password" placeholder="Kosongkan bila tidak diubah"></label>
      <p class="form-error" id="galatProfil"></p>
      <div class="modal-actions">
        <button class="btn btn-ghost" type="button" data-action="tutupSheet">Batal</button>
        <button class="btn btn-primary" type="submit">Simpan</button>
      </div>
    </form>`;
}

async function unggahFoto(berkas) {
  if (!berkas) return;
  if (!FOTO_TIPE.includes(berkas.type)) {
    toast('Format foto harus JPG, PNG, atau WEBP');
    return;
  }
  if (berkas.size > FOTO_MAKS_MB * 1024 * 1024) {
    toast('Ukuran foto maksimal ' + FOTO_MAKS_MB + ' MB');
    return;
  }

  const data = new FormData();
  data.append('file', berkas);

  try {
    state.me = await api('/auth/me/foto', { method: 'POST', body: data });
    toast('Foto profil diperbarui');
    perbaruiSisi();
    gambarProfil();
  } catch (galat) {
    toast(galat.message);
  }
}

async function hapusFoto() {
  try {
    state.me = await api('/auth/me/foto', { method: 'DELETE' });
    toast('Foto profil dihapus');
    perbaruiSisi();
    gambarProfil();
  } catch (galat) {
    toast(galat.message);
  }
}

/* ---------- halaman: masuk / daftar ---------- */

function halamanMasuk(pesan) {
  tandaiNav('profil');
  app.innerHTML = `
    <section class="page">
      <div class="auth-card">
        <h1>Masuk ke Habisin</h1>
        <p>${esc(pesan || 'Gunakan akun pembeli untuk memesan makanan surplus.')}</p>
        <form id="formMasuk">
          <label class="field"><span>Email</span><input name="email" type="email" required autocomplete="email" placeholder="nama@email.com"></label>
          <label class="field"><span>Password</span><input name="password" type="password" required minlength="8" autocomplete="current-password" placeholder="Minimal 8 karakter"></label>
          <p class="form-error" id="galatMasuk"></p>
          <button class="btn btn-primary btn-block" type="submit">Masuk</button>
        </form>
        <p class="auth-switch">Belum punya akun? <a href="#/daftar">Daftar</a></p>
      </div>
    </section>`;

  document.querySelector('#formMasuk').addEventListener('submit', async (e) => {
    e.preventDefault();
    const data = new FormData(e.target);
    const galat = document.querySelector('#galatMasuk');
    galat.textContent = '';
    try {
      const hasil = await api('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email: data.get('email'), password: data.get('password') }),
      });
      simpanSesi(hasil.access_token, hasil.refresh_token);
      state.me = await api('/auth/me');
      await muatFavoritSenyap();
      toast('Selamat datang, ' + state.me.nama.split(' ')[0]);
      location.hash = '#/beranda';
    } catch (x) {
      galat.textContent = x.message;
    }
  });
}

function halamanDaftar() {
  tandaiNav('profil');
  app.innerHTML = `
    <section class="page">
      <div class="auth-card">
        <h1>Buat akun Habisin</h1>
        <p>Daftar sebagai pembeli untuk memesan, atau penjual untuk menjual makanan surplus.</p>
        <form id="formDaftar">
          <label class="field"><span>Nama</span><input name="nama" required placeholder="Nama lengkap"></label>
          <label class="field"><span>Email</span><input name="email" type="email" required placeholder="nama@email.com"></label>
          <label class="field"><span>Password</span><input name="password" type="password" required minlength="8" placeholder="Minimal 8 karakter"></label>
          <label class="field"><span>Daftar sebagai</span>
            <select name="peran"><option value="pembeli">Pembeli</option><option value="penjual">Penjual</option></select>
          </label>
          <p class="form-error" id="galatDaftar"></p>
          <button class="btn btn-primary btn-block" type="submit">Daftar</button>
        </form>
        <p class="auth-switch">Sudah punya akun? <a href="#/masuk">Masuk</a></p>
      </div>
    </section>`;

  document.querySelector('#formDaftar').addEventListener('submit', async (e) => {
    e.preventDefault();
    const data = new FormData(e.target);
    const galat = document.querySelector('#galatDaftar');
    galat.textContent = '';
    try {
      await api('/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          nama: data.get('nama'),
          email: data.get('email'),
          password: data.get('password'),
          peran: data.get('peran'),
        }),
      });
      toast('Akun dibuat. Silakan masuk.');
      location.hash = '#/masuk';
    } catch (x) {
      galat.textContent = x.message;
    }
  });
}

/* ---------- aksi ---------- */

async function muatFavoritSenyap() {
  if (!state.token) return;
  try { state.favorit = await api('/favorit'); } catch { state.favorit = []; }
}

async function tambahKeranjang(id) {
  if (!state.token) return halamanMasuk('Masuk dulu untuk menambahkan ke keranjang.');
  try {
    await api('/keranjang', { method: 'POST', body: JSON.stringify({ product_id: Number(id), jumlah: 1 }) });
    toast('Ditambahkan ke keranjang');
  } catch (galat) {
    toast(galat.message);
  }
}

async function ubahJumlah(itemId, jumlah) {
  if (jumlah < 1) return hapusItem(itemId);
  try {
    await api('/keranjang/' + itemId, { method: 'PUT', body: JSON.stringify({ jumlah }) });
    halamanKeranjang();
  } catch (galat) {
    toast(galat.message);
  }
}

async function hapusItem(itemId) {
  try {
    await api('/keranjang/' + itemId, { method: 'DELETE' });
    toast('Item dihapus');
    halamanKeranjang();
  } catch (galat) {
    toast(galat.message);
  }
}

async function toggleFavorit(productId) {
  if (!state.token) return halamanMasuk('Masuk dulu untuk menyimpan favorit.');
  const ada = state.favorit.find((f) => Number(f.product_id) === Number(productId));
  try {
    if (ada) {
      await api('/favorit/' + ada.id, { method: 'DELETE' });
      toast('Dihapus dari favorit');
    } else {
      await api('/favorit/' + productId, { method: 'POST', body: JSON.stringify({ catatan: '' }) });
      toast('Disimpan ke favorit');
    }
    await muatFavoritSenyap();
    const hash = location.hash;
    if (hash.startsWith('#/produk/')) halamanProduk(hash.split('/')[2]);
    else if (hash === '#/favorit') halamanFavorit();
    else muatProduk();
  } catch (galat) {
    toast(galat.message);
  }
}

async function batalPesanan(id) {
  try {
    await api('/pesanan/' + id + '/batal', { method: 'POST' });
    toast('Pesanan dibatalkan');
    muatPesanan();
  } catch (galat) {
    toast(galat.message);
  }
}

async function simpanStruk(orderId) {
  try {
    const s = await api('/struk', { method: 'POST', body: JSON.stringify({ order_id: Number(orderId) }) });
    toast('Struk disimpan di basis data');
    const blob = new Blob([s.isi || ''], { type: 'text/plain;charset=utf-8' });
    const tautan = document.createElement('a');
    tautan.href = URL.createObjectURL(blob);
    tautan.download = s.nama_berkas || ('struk-' + orderId + '.txt');
    tautan.click();
    URL.revokeObjectURL(tautan.href);
  } catch (galat) {
    toast(galat.message);
  }
}

function ulasPesanan(orderId) {
  bukaSheet(`
    <h2>Beri ulasan</h2>
    <form id="formUlasan" style="display:flex;flex-direction:column;gap:12px">
      <label class="field"><span>Rating</span>
        <select name="rating">${[5, 4, 3, 2, 1].map((r) => `<option value="${r}">${bintang(r)} (${r})</option>`).join('')}</select>
      </label>
      <label class="field"><span>Komentar</span><textarea name="komentar" placeholder="Bagaimana rasa dan pelayanannya?"></textarea></label>
      <p class="form-error" id="galatUlasan"></p>
      <div class="modal-actions">
        <button class="btn btn-ghost" type="button" data-action="tutupSheet">Batal</button>
        <button class="btn btn-primary" type="submit">Kirim</button>
      </div>
    </form>`);

  document.querySelector('#formUlasan').addEventListener('submit', async (e) => {
    e.preventDefault();
    const data = new FormData(e.target);
    try {
      await api('/ulasan/' + orderId, {
        method: 'POST',
        body: JSON.stringify({ rating: Number(data.get('rating')), komentar: String(data.get('komentar') || '') }),
      });
      tutupSheet();
      toast('Ulasan terkirim');
    } catch (galat) {
      document.querySelector('#galatUlasan').textContent = galat.message;
    }
  });
}

async function unduhCsv() {
  try {
    const respons = await fetch(API + '/pesanan/export.csv', {
      headers: state.token ? { Authorization: 'Bearer ' + state.token } : {},
    });
    if (!respons.ok) throw new Error('Gagal mengunduh laporan');
    const blob = await respons.blob();
    const tautan = document.createElement('a');
    tautan.href = URL.createObjectURL(blob);
    tautan.download = 'pesanan.csv';
    tautan.click();
    URL.revokeObjectURL(tautan.href);
  } catch (galat) {
    toast(galat.message);
  }
}

/* ---------- router ---------- */

const rute = {
  '#/beranda': halamanBeranda,
  '#/keranjang': halamanKeranjang,
  '#/pesanan': halamanPesanan,
  '#/favorit': halamanFavorit,
  '#/struk': halamanStruk,
  '#/ulasan': halamanUlasan,
  '#/toko': halamanToko,
  '#/ai': halamanAi,
  '#/penjual': halamanPenjual,
  '#/profil': halamanProfil,
  '#/masuk': () => halamanMasuk(),
  '#/daftar': halamanDaftar,
};

async function gambar() {
  const hash = location.hash || '#/beranda';
  perbaruiSisi();
  window.scrollTo({ top: 0 });

  const produkCocok = hash.match(/^#\/produk\/(\d+)$/);
  const tokoCocok = hash.match(/^#\/toko\/(\d+)$/);

  if (produkCocok) return halamanProduk(produkCocok[1]);
  if (tokoCocok) return halamanTokoDetail(tokoCocok[1]);

  const halaman = rute[hash] || halamanBeranda;
  await halaman();
}

document.addEventListener('click', (e) => {
  const chip = e.target.closest('[data-jenis]');
  if (chip) {
    state.jenis = chip.dataset.jenis;
    renderChips();
    muatProduk();
    return;
  }

  const kartu = e.target.closest('[data-produk]');
  if (kartu && !e.target.closest('button')) {
    location.hash = '#/produk/' + kartu.dataset.produk;
    return;
  }

  const filter = e.target.closest('[data-status]');
  if (filter && filter.classList.contains('chip')) {
    document.querySelectorAll('#filterPesanan .chip').forEach((c) => c.setAttribute('aria-pressed', 'false'));
    filter.setAttribute('aria-pressed', 'true');
    muatPesanan(filter.dataset.status);
    return;
  }

  const tombol = e.target.closest('[data-action]');
  if (!tombol) return;

  const { action, id, jumlah, catatan, rating, komentar } = tombol.dataset;

  if (action === 'keranjang') tambahKeranjang(id);
  if (action === 'favorit') toggleFavorit(id);
  if (action === 'hapus') hapusItem(id);
  if (action === 'tambah') ubahJumlah(id, Number(jumlah) + 1);
  if (action === 'kurang') ubahJumlah(id, Number(jumlah) - 1);
  if (action === 'checkout') checkout();
  if (action === 'bayarPesanan') bayarPesanan(id);
  if (action === 'batalPesanan') batalPesanan(id);
  if (action === 'simpanStruk') simpanStruk(id);
  if (action === 'ulasPesanan') ulasPesanan(id);
  if (action === 'lihatStruk') lihatStruk(id);
  if (action === 'tutupSheet') tutupSheet();
  if (action === 'unduhCsv') unduhCsv();
  if (action === 'kePenjual') location.hash = '#/penjual';

  if (action === 'gantiFoto') {
    const input = document.querySelector('#inputFoto');
    if (input) input.click();
  }

  if (action === 'hapusFoto') hapusFoto();

  if (action === 'ubahProfil') {
    bukaSheet(formProfil());
    document.querySelector('#formProfil').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const isi = new FormData(ev.target);
      const galat = document.querySelector('#galatProfil');
      galat.textContent = '';

      const body = {
        nama: String(isi.get('nama') || '').trim(),
        email: String(isi.get('email') || '').trim(),
        password_lama: String(isi.get('password_lama') || '') || null,
        password_baru: String(isi.get('password_baru') || '') || null,
      };

      try {
        state.me = await api('/auth/me', { method: 'PUT', body: JSON.stringify(body) });
        tutupSheet();
        toast('Profil diperbarui');
        perbaruiSisi();
        gambarProfil();
      } catch (g) {
        galat.textContent = g.message;
      }
    });
  }

  if (action === 'hapusFavorit') {
    api('/favorit/' + id, { method: 'DELETE' })
      .then(() => { toast('Favorit dihapus'); halamanFavorit(); })
      .catch((g) => toast(g.message));
  }

  if (action === 'catatanFavorit') {
    bukaSheet(`
      <h2>Catatan favorit</h2>
      <form id="formCatatan" style="display:flex;flex-direction:column;gap:12px">
        <label class="field"><span>Catatan pribadi</span><input name="catatan" value="${esc(catatan || '')}" placeholder="Contoh: enak untuk sarapan"></label>
        <div class="modal-actions">
          <button class="btn btn-ghost" type="button" data-action="tutupSheet">Batal</button>
          <button class="btn btn-primary" type="submit">Simpan</button>
        </div>
      </form>`);
    document.querySelector('#formCatatan').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const isi = new FormData(ev.target);
      try {
        await api('/favorit/' + id, { method: 'PUT', body: JSON.stringify({ catatan: String(isi.get('catatan') || '') }) });
        tutupSheet();
        toast('Catatan disimpan');
        halamanFavorit();
      } catch (g) {
        toast(g.message);
      }
    });
  }

  if (action === 'hapusUlasan') {
    api('/ulasan/' + id, { method: 'DELETE' })
      .then(() => { toast('Ulasan dihapus'); halamanUlasan(); })
      .catch((g) => toast(g.message));
  }

  if (action === 'ubahUlasan') {
    bukaSheet(`
      <h2>Ubah ulasan</h2>
      <form id="formUbahUlasan" style="display:flex;flex-direction:column;gap:12px">
        <label class="field"><span>Rating</span>
          <select name="rating">${[5, 4, 3, 2, 1].map((r) => `<option value="${r}" ${Number(rating) === r ? 'selected' : ''}>${bintang(r)} (${r})</option>`).join('')}</select>
        </label>
        <label class="field"><span>Komentar</span><textarea name="komentar">${esc(komentar || '')}</textarea></label>
        <div class="modal-actions">
          <button class="btn btn-ghost" type="button" data-action="tutupSheet">Batal</button>
          <button class="btn btn-primary" type="submit">Simpan</button>
        </div>
      </form>`);
    document.querySelector('#formUbahUlasan').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const isi = new FormData(ev.target);
      try {
        await api('/ulasan/' + id, {
          method: 'PUT',
          body: JSON.stringify({ rating: Number(isi.get('rating')), komentar: String(isi.get('komentar') || '') }),
        });
        tutupSheet();
        toast('Ulasan diperbarui');
        halamanUlasan();
      } catch (g) {
        toast(g.message);
      }
    });
  }

  if (action === 'cekFotoJenis') {
    const jenisBaru = tombol.dataset.cekJenis;
    if (jenisBaru === 'buah' || jenisBaru === 'makanan' || jenisBaru === 'makanan_indo' || jenisBaru === 'kalori') {
      state.cekFoto.jenis = jenisBaru;
      state.cekFoto.hasil = null;
      state.cekFoto.error = '';
      renderCekFotoPanel();
    }
  }

  if (action === 'cekFotoKirim') {
    kirimCekFoto();
  }

  if (action === 'cekFotoReset') {
    pilihFileCekFoto(null);
    const input = document.querySelector('#inputCekFoto');
    if (input) input.value = '';
  }

  if (action === 'cekFotoCari') {
    const h = state.cekFoto.hasil;
    const komponen = (h && Array.isArray(h.komponen)) ? h.komponen : [];
    const pakaiKomponen = komponen.length && (!h.yakin || komponen.length >= 2);
    const kata = pakaiKomponen ? komponen[0] : (h && h.label);
    if (kata) {
      state.q = kata;
      state.jenis = 'semua';
      location.hash = '#/beranda';
    }
  }

  if (action === 'cekFotoTanya') {
    const h = state.cekFoto.hasil;
    const input = document.querySelector('#aiPenuh');
    const form = document.querySelector('#formAiPenuh');
    if (h && input && form) {
      if (h.nutrisi && (h.jenis === 'makanan' || h.jenis === 'makanan_indo')) {
        const infoIsi = Array.isArray(h.komponen) && h.komponen.length
          ? ` (isi terlihat: ${h.komponen.join(', ')})`
          : '';
        input.value = `Untuk ${h.label}${infoIsi} dengan perkiraan sekitar ${h.nutrisi.calories} kkal per 100g (protein ${h.nutrisi.protein}g, lemak ${h.nutrisi.fat}g, karbohidrat ${h.nutrisi.carbs}g), apa tips menyimpan, memeriksa tampilan, dan porsi seimbangnya?`;
      } else if (h.jenis === 'kalori' && h.nutrisi) {
        input.value = `Dengan perkiraan sekitar ${h.nutrisi.calories} kkal per 100g (protein ${h.nutrisi.protein}g, lemak ${h.nutrisi.fat}g, karbohidrat ${h.nutrisi.carbs}g), apa saran porsi atau pelengkap makanan yang seimbang?`;
      } else {
        input.value = h.jenis === 'buah'
          ? `Ciri-ciri fisik apa yang perlu saya periksa pada buah/sayur yang terlihat ${h.label === 'busuk' ? 'kurang segar' : 'segar'} sebelum dibeli atau dimakan?`
          : `Tips menyimpan dan memeriksa tampilan ${h.label} sebelum dikonsumsi?`;
      }
      form.requestSubmit();
    }
  }

  if (action === 'cekFotoPakai') {
    const h = state.cekFoto.hasil;
    const preset = h && (h.jenis === 'makanan' || h.jenis === 'makanan_indo')
      ? { nama: h.yakin ? h.label : '', deskripsi: '', harga_normal: '', harga_diskon: '', stok: '', jenis_makanan: 'makanan', cara_penyimpanan: 'suhu_ruang', batas_konsumsi: '' }
      : { nama: '', deskripsi: '', harga_normal: '', harga_diskon: '', stok: '', jenis_makanan: 'lainnya', cara_penyimpanan: 'suhu_ruang', batas_konsumsi: '' };
    bukaSheet(formProduk(preset));
    document.querySelector('#formProduk').addEventListener('submit', (ev) => {
      ev.preventDefault();
      simpanProduk(null, ev.target);
    });
  }

  if (action === 'produkBaru') {
    bukaSheet(formProduk());
    document.querySelector('#formProduk').addEventListener('submit', (ev) => {
      ev.preventDefault();
      simpanProduk(null, ev.target);
    });
  }

  if (action === 'produkUbah') {
    api('/produk/' + id).then((p) => {
      bukaSheet(formProduk(p));
      document.querySelector('#formProduk').addEventListener('submit', (ev) => {
        ev.preventDefault();
        simpanProduk(id, ev.target);
      });
    }).catch((g) => toast(g.message));
  }

  if (action === 'produkHapus') {
    api('/produk/' + id, { method: 'DELETE' })
      .then(() => { toast('Produk dihapus'); muatProdukPenjual(); })
      .catch((g) => toast(g.message));
  }

  if (action === 'keluar') {
    keluarSesi();
    toast('Kamu sudah keluar');
    location.hash = '#/beranda';
  }
});

document.addEventListener('change', (e) => {
  if (e.target.id === 'inputFoto') {
    unggahFoto(e.target.files && e.target.files[0]);
    return;
  }

  if (e.target.id === 'inputCekFoto') {
    pilihFileCekFoto(e.target.files && e.target.files[0]);
    return;
  }

  const pilih = e.target.closest('select[data-action="ubahStatus"]');
  if (!pilih) return;
  api('/pesanan/' + pilih.dataset.id + '/status?status=' + encodeURIComponent(pilih.value), { method: 'PATCH' })
    .then(() => toast('Status diperbarui'))
    .catch((g) => toast(g.message));
});

document.querySelector('#qrClose').addEventListener('click', tutupQr);
document.querySelector('#qrRefresh').addEventListener('click', segarkanQr);
document.querySelector('#sheet').addEventListener('click', (e) => {
  if (e.target.id === 'sheet') tutupSheet();
});

window.addEventListener('hashchange', gambar);

(async function mulai() {
  if (state.token) {
    try {
      state.me = await api('/auth/me');
      await muatFavoritSenyap();
    } catch {
      keluarSesi();
    }
  }
  gambar();
})();
