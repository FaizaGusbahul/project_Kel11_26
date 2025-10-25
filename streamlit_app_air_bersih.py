# streamlit_app_air_bersih.py
"""
Streamlit app untuk Dashboard Ketersediaan Sumber Air Minum
Revisi: **Tanpa pelatihan model**. Pengguna cukup memilih fitur (sumber air) yang ingin dianalisis.
Simpan sebagai app.py dan jalankan: streamlit run app.py
"""
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import matplotlib.pyplot as plt
import seaborn as sns
from io import BytesIO

st.set_page_config(layout="wide", page_title="Dashboard Ketersediaan Air Minum", page_icon="💧")

# -------------------------
# Helper functions
# -------------------------
@st.cache_data
def load_data(uploaded_file=None, example_path=None):
    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file)
    elif example_path is not None:
        df = pd.read_csv(example_path)
    else:
        return None
    df.columns = [c.strip() for c in df.columns]
    return df

@st.cache_data
def detect_cols(df):
    # detect ketersediaan_* and other candidate feature columns
    source_cols = [c for c in df.columns if c.lower().startswith("ketersediaan_air_minum_sumber")]
    # also allow user to pick any column that looks like a feature
    candidate_features = source_cols + [c for c in df.columns if c not in source_cols and ('sumber' in c.lower() or 'air' in c.lower())]
    loc_cols = {
        'prov': next((c for c in df.columns if 'provinsi' in c.lower() or 'nama_prov' in c.lower()), None),
        'kab': next((c for c in df.columns if 'kabupaten' in c.lower() or 'bps_nama_kabupaten' in c.lower()), None),
        'kec': next((c for c in df.columns if 'kecamatan' in c.lower() or 'bps_nama_kecamatan' in c.lower()), None),
        'desa': next((c for c in df.columns if 'desa' in c.lower() or 'kelurahan' in c.lower() or 'bps_nama_desa' in c.lower()), None),
        'tahun': next((c for c in df.columns if 'tahun' in c.lower()), None)
    }
    return source_cols, candidate_features, loc_cols

@st.cache_data
def normalize_values(df, cols):
    df = df.copy()
    for c in cols:
        # standardize typical variants
        df[c] = df[c].astype(str).str.strip().str.upper().replace({
            'TIDAK ADA': 'TIDAK ADA',
            'TIDAK': 'TIDAK ADA',
            'TIDAK_ADA': 'TIDAK ADA',
            'ADA': 'ADA'
        })
    return df


def filter_df(df, loc_cols, filters):
    df_f = df.copy()
    if filters.get('prov') and loc_cols['prov']:
        df_f = df_f[df_f[loc_cols['prov']].isin(filters['prov'])]
    if filters.get('kab') and loc_cols['kab']:
        df_f = df_f[df_f[loc_cols['kab']].isin(filters['kab'])]
    if filters.get('kec') and loc_cols['kec']:
        df_f = df_f[df_f[loc_cols['kec']].isin(filters['kec'])]
    if filters.get('tahun') and loc_cols['tahun']:
        df_f = df_f[df_f[loc_cols['tahun']].isin(filters['tahun'])]
    return df_f


def availability_summary(df, cols):
    rows = []
    for c in cols:
        vc = df[c].value_counts(dropna=False)
        ada = int(vc.get('ADA', 0))
        tidak = int(vc.get('TIDAK ADA', 0))
        unknown = int(vc.sum()) - ada - tidak
        total = ada + tidak + unknown
        rows.append({'feature': c, 'ADA': ada, 'TIDAK ADA': tidak, 'UNKNOWN': unknown, 'TOTAL': total})
    return pd.DataFrame(rows).sort_values('TOTAL', ascending=False)


def to_excel_bytes(df):
    output = BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='filtered')
        writer.save()
    return output.getvalue()


# -------------------------
# UI
# -------------------------
st.title("💧 Dashboard Ketersediaan Sumber Air Minum — Pilih Fitur & Lihat Daftar Daerah")
st.markdown("Aplikasi ini menampilkan chart dan **daftar daerah** sesuai fitur (sumber air) yang Anda pilih. Tidak ada proses pelatihan/model — hanya eksplorasi dan export hasil filter.")

# Sidebar: upload + example
st.sidebar.header("Upload / Data")
uploaded = st.sidebar.file_uploader("Upload CSV", type=['csv'])
use_example = st.sidebar.checkbox("Gunakan contoh (path /content/drive/MyDrive/air_bersih_jabar.csv)", value=False)

example_path = "/content/drive/MyDrive/air_bersih_jabar.csv" if use_example else None

# Load
df = load_data(uploaded_file=uploaded, example_path=example_path)
if df is None:
    st.info('Silakan upload CSV atau aktifkan opsi "Gunakan contoh" di sidebar.')
    st.stop()

source_cols, candidate_features, loc_cols = detect_cols(df)
if not source_cols:
    st.warning("Tidak ditemukan kolom dengan prefix 'ketersediaan_air_minum_sumber_'. Namun Anda tetap bisa memilih fitur manual dari daftar kolom.")

# Sidebar: filters
st.sidebar.header("Filter Lokasi & Tahun")
prov_values = sorted(df[loc_cols['prov']].dropna().unique().tolist()) if loc_cols['prov'] else []
kab_values = sorted(df[loc_cols['kab']].dropna().unique().tolist()) if loc_cols['kab'] else []
kec_values = sorted(df[loc_cols['kec']].dropna().unique().tolist()) if loc_cols['kec'] else []
tahun_values = sorted(df[loc_cols['tahun']].dropna().unique().tolist()) if loc_cols['tahun'] else []

selected_prov = st.sidebar.multiselect("Pilih Provinsi", options=prov_values)
selected_kab = st.sidebar.multiselect("Pilih Kabupaten / Kota", options=kab_values)
selected_kec = st.sidebar.multiselect("Pilih Kecamatan", options=kec_values)
selected_tahun = st.sidebar.multiselect("Pilih Tahun", options=tahun_values)

st.sidebar.header("Pilih Fitur (kolom) untuk dianalisis")
all_cols = df.columns.tolist()
# default: show source_cols if exist, else first 5 columns
default_feats = source_cols[:3] if source_cols else all_cols[:5]
selected_features = st.sidebar.multiselect("Fitur (checkbox)", options=all_cols, default=default_feats)

show_raw = st.sidebar.checkbox("Tampilkan preview data mentah", value=False)

# Normalize chosen features if they look like ADA/TIDAK ADA
normalize_cols = [c for c in selected_features if c in df.columns and isinstance(df[c].dtype, object)]
df = normalize_values(df, normalize_cols)

# Apply filters
filters = {'prov': selected_prov, 'kab': selected_kab, 'kec': selected_kec, 'tahun': selected_tahun}
df_f = filter_df(df, loc_cols, filters)

# Summary
st.subheader("Ringkasan setelah filter")
col1, col2, col3 = st.columns(3)
col1.metric("Jumlah baris (filtered)", f"{len(df_f):,}")
col2.metric("Jumlah fitur terpilih", f"{len(selected_features)}")
col3.metric("Jumlah kecamatan unik", f"{df_f[loc_cols['kec']].nunique() if loc_cols['kec'] else 'N/A'}")

if len(selected_features) == 0:
    st.info("Pilih minimal satu fitur di sidebar agar visualisasi dan daftar daerah muncul.")
    st.stop()

# Availability summary for selected features
summary_df = availability_summary(df_f, selected_features)
st.markdown("### 📋 Ringkasan ADA / TIDAK ADA per fitur")
st.dataframe(summary_df.reset_index(drop=True))

# Charts: stacked bar per feature
st.markdown("### 📊 Perbandingan ADA vs TIDAK ADA (Stacked)")
if not summary_df.empty:
    melt = summary_df.melt(id_vars=['feature'], value_vars=['ADA', 'TIDAK ADA'], var_name='status', value_name='count')
    fig = px.bar(melt, x='feature', y='count', color='status', barmode='stack')
    fig.update_layout(xaxis_tickangle=-45, height=450)
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info('Tidak ada data untuk visualisasi setelah filter.')

# For each selected feature: show top areas that HAVE (ADA) and that DON'T HAVE (TIDAK ADA)
st.markdown('### 🔎 Daftar Daerah per Fitur (ADA / TIDAK ADA)')
for feat in selected_features:
    st.markdown(f"#### {feat}")
    if feat not in df_f.columns:
        st.write("Kolom tidak ditemukan di dataset filtered.")
        continue
    vc = df_f[feat].value_counts(dropna=False)
    st.write(vc)

    ada_df = df_f[df_f[feat] == 'ADA']
    tidak_df = df_f[df_f[feat] == 'TIDAK ADA']

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**ADA** — Jumlah: {len(ada_df):,}")
        if len(ada_df) > 0:
            show_cols = [col for col in [loc_cols['prov'], loc_cols['kab'], loc_cols['kec'], loc_cols['desa']] if col]
            st.dataframe(ada_df[show_cols].drop_duplicates().reset_index(drop=True).head(500))
            if loc_cols['kec']:
                top_kec_ada = ada_df.groupby(loc_cols['kec']).size().sort_values(ascending=False).reset_index(name='count')
                st.markdown('**Top Kecamatan (ADA)**')
                st.dataframe(top_kec_ada.head(20))
    with c2:
        st.markdown(f"**TIDAK ADA** — Jumlah: {len(tidak_df):,}")
        if len(tidak_df) > 0:
            show_cols = [col for col in [loc_cols['prov'], loc_cols['kab'], loc_cols['kec'], loc_cols['desa']] if col]
            st.dataframe(tidak_df[show_cols].drop_duplicates().reset_index(drop=True).head(500))
            if loc_cols['kec']:
                top_kec_tidak = tidak_df.groupby(loc_cols['kec']).size().sort_values(ascending=False).reset_index(name='count')
                st.markdown('**Top Kecamatan (TIDAK ADA)**')
                st.dataframe(top_kec_tidak.head(20))

# Pivot view: proporsi ADA per kecamatan for selected features
if len(selected_features) > 1 and loc_cols['kec']:
    st.markdown('### 🔢 Pivot: Proporsi ADA per Kecamatan (fitur terpilih)')
    pivot_rows = []
    for kec, g in df_f.groupby(loc_cols['kec']):
        row = {'kecamatan': kec}
        total = len(g)
        for s in selected_features:
            row[s] = (g[s] == 'ADA').sum() / total if total > 0 else np.nan
        pivot_rows.append(row)
    pivot_df = pd.DataFrame(pivot_rows).set_index('kecamatan').fillna(0)
    st.dataframe(pivot_df.style.format({c: '{:.2f}' for c in pivot_df.columns}))

    # Heatmap (optional)
    try:
        plt.figure(figsize=(10, max(4, min(20, pivot_df.shape[0] * 0.25))))
        sns.heatmap(pivot_df, annot=True, fmt='.2f', cmap='YlGnBu')
        plt.title('Proporsi ADA per Kecamatan (0-1)')
        st.pyplot(plt.gcf())
        plt.clf()
    except Exception:
        st.info('Gagal membuat heatmap — data mungkin terlalu besar.')

# Download hasil filter
st.markdown('### Export hasil filter')
if len(df_f) > 0:
    st.download_button('Download .csv', data=df_f.to_csv(index=False).encode('utf-8'), file_name='filtered_air_bersih.csv', mime='text/csv')
    st.download_button('Download .xlsx', data=to_excel_bytes(df_f), file_name='filtered_air_bersih.xlsx', mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
else:
    st.info('Tidak ada data untuk di-download (hasil filter kosong).')

# Show raw
if show_raw:
    st.markdown('### Data Mentah (preview)')
    st.dataframe(df.head(200))

st.caption('Versi: chart & list tanpa pelatihan model. Jika ingin fitur tambahan seperti ranking prioritas daerah berdasarkan banyaknya TIDAK ADA, beri tahu saya.')
