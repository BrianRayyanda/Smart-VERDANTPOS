# VerdantPOS — Smart Point of Sale & Inventory Forecasting

Aplikasi kasir berbasis web (Point of Sale) yang terintegrasi dengan sistem prediksi kebutuhan stok 7 hari ke depan menggunakan metode **Simple Moving Average** untuk mendukung operasional UMKM.

## Fitur Utama
- **Dashboard & Prediksi Stok (`/`):** 4 kartu KPI real-time, grafik omzet 7 hari (Chart.js), serta klasifikasi status persediaan (*Aman*, *Kritis*, *Habis*) dan saran *restock*.
- **Kasir Transaksi (`/kasir`):** Keranjang belanja dinamis, validasi batas stok, kalkulator kembalian otomatis, penerbitan faktur unik, dan pemotongan stok otomatis.
- **Kelola Data Produk (`/produk`):** Tambah produk dengan validasi kode SKU unik, *restock* cepat (`+ Isi`), dan hapus produk.

## Tech Stack
- **Backend:** Python 3.11+, Flask
- **Analitik:** Pandas (7-Day Simple Moving Average)
- **Database:** MySQL (Laragon)
- **Frontend:** HTML5, CSS3 Grid, Vanilla JavaScript, Chart.js

## Cara Menjalankan Proyek Secara Lokal
1. Nyalakan **MySQL** melalui aplikasi **Laragon** (*Start All*).
2. Buat database `db_smart_pos` dan impor file `db_smart_pos.sql`:
   ```cmd
   mysql -u root -e "CREATE DATABASE IF NOT EXISTS db_smart_pos;"
   mysql -u root db_smart_pos < db_smart_pos.sql
