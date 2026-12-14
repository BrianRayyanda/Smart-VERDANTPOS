from flask import Flask, render_template, request, redirect, url_for, flash
import mysql.connector
import pandas as pd
from datetime import datetime, timedelta
import math
import json

app = Flask(__name__)
app.secret_key = "kunci_rahasia_smart_pos_mi"

# Konfigurasi koneksi ke MySQL bawaan Laragon
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",  # Kosongkan jika menggunakan pengaturan bawaan Laragon
        database="db_smart_pos"
    )

# Filter format Rupiah agar tampilan angka rapi (contoh: Rp 18.000)
@app.template_filter("rupiah")
def format_rupiah(value):
    return f"Rp {int(value):,}".replace(",", ".")

# ==========================================
# 1. HALAMAN DASHBOARD & PREDIKSI STOK
# ==========================================
@app.route("/")
def dashboard():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Ambil semua data produk
    cursor.execute("SELECT * FROM produk ORDER BY id_produk ASC")
    produk_list = cursor.fetchall()

    # Ambil data penjualan 7 hari terakhir untuk analisis Pandas
    tujuh_hari_lalu = (datetime.now() - timedelta(days=6)).strftime("%Y-%m-%d")
    cursor.execute("""
        SELECT t.tanggal, dt.id_produk, dt.jumlah, dt.subtotal
        FROM detail_transaksi dt
        JOIN transaksi t ON dt.id_transaksi = t.id_transaksi
        WHERE t.tanggal >= %s
    """, (tujuh_hari_lalu,))
    riwayat = cursor.fetchall()

    # Hitung ringkasan KPI
    cursor.execute("SELECT COALESCE(SUM(total_harga), 0) AS total FROM transaksi WHERE tanggal >= %s", (tujuh_hari_lalu,))
    pendapatan_7_hari = cursor.fetchone()["total"]

    cursor.execute("SELECT COUNT(*) AS jml FROM transaksi WHERE tanggal >= %s", (tujuh_hari_lalu,))
    total_transaksi = cursor.fetchone()["jml"]

    # Olah data menggunakan Pandas untuk Grafik Omzet Harian (7 Hari Terakhir)
    daftar_tanggal = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    label_grafik = [(datetime.now() - timedelta(days=i)).strftime("%d %b") for i in range(6, -1, -1)]
    
    if riwayat:
        df = pd.DataFrame(riwayat)
        df["tanggal_str"] = pd.to_datetime(df["tanggal"]).dt.strftime("%Y-%m-%d")
        omzet_harian = df.groupby("tanggal_str")["subtotal"].sum().to_dict()
        terjual_per_produk = df.groupby("id_produk")["jumlah"].sum().to_dict()
    else:
        omzet_harian = {}
        terjual_per_produk = {}

    data_grafik = [int(omzet_harian.get(tgl, 0)) for tgl in daftar_tanggal]

    # Logika Prediksi Kebutuhan Stok 7 Hari ke Depan (Moving Average)
    hasil_prediksi = []
    jumlah_kritis = 0

    for p in produk_list:
        total_terjual = int(terjual_per_produk.get(p["id_produk"], 0))
        rata_harian = round(total_terjual / 7, 1)
        prediksi_7_hari = math.ceil(rata_harian * 7)
        
        if rata_harian > 0:
            estimasi_habis = int(p["stok"] // rata_harian)
        else:
            estimasi_habis = 999  # Belum ada penjualan dalam 7 hari terakhir

        # Tentukan status stok berdasarkan perbandingan stok saat ini & prediksi
        if p["stok"] == 0:
            status = "Habis"
            rekomendasi = f"Segera beli minimal {max(prediksi_7_hari, 10)} unit"
            jumlah_kritis += 1
        elif estimasi_habis <= 3 or p["stok"] < prediksi_7_hari:
            status = "Kritis"
            saran_beli = max(prediksi_7_hari - p["stok"] + 5, 5)
            rekomendasi = f"Restock +{saran_beli} unit segera"
            jumlah_kritis += 1
        else:
            status = "Aman"
            rekomendasi = "Stok mencukupi 7 hari ke depan"

        hasil_prediksi.append({
            "kode_barang": p["kode_barang"],
            "nama_barang": p["nama_barang"],
            "stok": p["stok"],
            "rata_harian": rata_harian,
            "prediksi_7_hari": prediksi_7_hari,
            "estimasi_habis": "Habis" if p["stok"] == 0 else (f"{estimasi_habis} hari" if estimasi_habis < 999 else "Stabil"),
            "status": status,
            "rekomendasi": rekomendasi
        })

    cursor.close()
    conn.close()

    return render_template(
        "dashboard.html",
        active_page="dashboard",
        pendapatan_7_hari=pendapatan_7_hari,
        total_transaksi=total_transaksi,
        total_produk=len(produk_list),
        jumlah_kritis=jumlah_kritis,
        hasil_prediksi=hasil_prediksi,
        label_grafik=json.dumps(label_grafik),
        data_grafik=json.dumps(data_grafik)
    )

# ==========================================
# 2. HALAMAN KASIR (POINT OF SALE)
# ==========================================
@app.route("/kasir", methods=["GET", "POST"])
def kasir():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":
        keranjang_json = request.form.get("keranjang_data", "[]")
        keranjang = json.loads(keranjang_json)

        if not keranjang:
            flash("Keranjang masih kosong. Pilih minimal satu produk.", "warning")
            return redirect(url_for("kasir"))

        total_harga = sum(item["harga"] * item["qty"] for item in keranjang)
        no_faktur = f"INV-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        tanggal_hari_ini = datetime.now().strftime("%Y-%m-%d")

        # Simpan ke tabel transaksi
        cursor.execute(
            "INSERT INTO transaksi (no_faktur, tanggal, total_harga) VALUES (%s, %s, %s)",
            (no_faktur, tanggal_hari_ini, total_harga)
        )
        id_transaksi_baru = cursor.lastrowid

        # Simpan rincian & potong stok produk otomatis
        for item in keranjang:
            subtotal = item["harga"] * item["qty"]
            cursor.execute(
                "INSERT INTO detail_transaksi (id_transaksi, id_produk, jumlah, subtotal) VALUES (%s, %s, %s, %s)",
                (id_transaksi_baru, item["id_produk"], item["qty"], subtotal)
            )
            cursor.execute(
                "UPDATE produk SET stok = stok - %s WHERE id_produk = %s",
                (item["qty"], item["id_produk"])
            )

        conn.commit()
        cursor.close()
        conn.close()
        flash(f"Transaksi {no_faktur} berhasil disimpan! Stok otomatis diperbarui.", "success")
        return redirect(url_for("kasir"))

    cursor.execute("SELECT * FROM produk ORDER BY nama_barang ASC")
    produk_list = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("kasir.html", active_page="kasir", produk_list=produk_list)

# ==========================================
# 3. HALAMAN KELOLA PRODUK & STOK
# ==========================================
@app.route("/produk")
def produk():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM produk ORDER BY id_produk ASC")
    produk_list = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("produk.html", active_page="produk", produk_list=produk_list)

@app.route("/produk/tambah", methods=["POST"])
def tambah_produk():
    kode = request.form["kode_barang"].strip().upper()
    nama = request.form["nama_barang"].strip()
    kategori = request.form["kategori"].strip()
    harga = int(request.form["harga"])
    stok = int(request.form["stok"])

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO produk (kode_barang, nama_barang, kategori, harga, stok) VALUES (%s, %s, %s, %s, %s)",
            (kode, nama, kategori, harga, stok)
        )
        conn.commit()
        flash(f"Produk '{nama}' berhasil ditambahkan.", "success")
    except mysql.connector.Error:
        flash(f"Gagal: Kode barang '{kode}' sudah terdaftar.", "warning")
    finally:
        cursor.close()
        conn.close()
    return redirect(url_for("produk"))

@app.route("/produk/restock/<int:id_produk>", methods=["POST"])
def restock_produk(id_produk):
    tambah_stok = int(request.form["tambah_stok"])
    if tambah_stok > 0:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE produk SET stok = stok + %s WHERE id_produk = %s", (tambah_stok, id_produk))
        conn.commit()
        cursor.close()
        conn.close()
        flash(f"Berhasil menambahkan +{tambah_stok} stok barang.", "success")
    return redirect(url_for("produk"))

@app.route("/produk/hapus/<int:id_produk>", methods=["POST"])
def hapus_produk(id_produk):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM produk WHERE id_produk = %s", (id_produk,))
    conn.commit()
    cursor.close()
    conn.close()
    flash("Produk berhasil dihapus.", "success")
    return redirect(url_for("produk"))

if __name__ == "__main__":
    app.run(debug=True, port=5000)