# app.py — Streamlit Dashboard for Railway Encroachment Monitoring
import streamlit as st
import folium
from streamlit_folium import st_folium
import pandas as pd
import numpy as np
import json
from pathlib import Path
import time

from core.preprocessing import preprocess_epoch_pair
from core.detection import run_change_detection
from core.morphology import clean_detection_mask
from core.extraction import extract_detections, detections_to_geojson
from core.verification import verify_encroachments
from core.gis_utils import (
    load_corridor,
    create_buffer,
    get_buffer_bounds_wgs84
)


# ─────────────────────────────────────────────
# Page Config
# ─────────────────────────────────────────────
st.set_page_config(
    page_title="Railway Encroachment Monitor",
    page_icon="🛤️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ─────────────────────────────────────────────
# Custom CSS — Premium Dark Theme
# ─────────────────────────────────────────────
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');

    /* ── Global ── */
    .stApp {
        font-family: 'Inter', sans-serif;
    }

    /* ── Header ── */
    .hero-header {
        background: linear-gradient(135deg, #0f0c29 0%, #302b63 50%, #24243e 100%);
        border-radius: 16px;
        padding: 2rem 2.5rem;
        margin-bottom: 1.5rem;
        border: 1px solid rgba(255,255,255,0.08);
        box-shadow: 0 8px 32px rgba(0,0,0,0.3);
        position: relative;
        overflow: hidden;
    }
    .hero-header::before {
        content: '';
        position: absolute;
        top: -50%;
        right: -30%;
        width: 400px;
        height: 400px;
        background: radial-gradient(circle, rgba(99,102,241,0.15) 0%, transparent 70%);
        pointer-events: none;
    }
    .hero-header h1 {
        color: #fff;
        font-size: 2rem;
        font-weight: 800;
        letter-spacing: -0.5px;
        margin: 0;
        background: linear-gradient(90deg, #e0e7ff, #a5b4fc, #818cf8);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .hero-header p {
        color: rgba(255,255,255,0.6);
        font-size: 0.95rem;
        margin: 0.3rem 0 0;
        font-weight: 400;
    }

    /* ── Metric Cards ── */
    .metric-card {
        background: linear-gradient(135deg, #1e1b4b 0%, #312e81 100%);
        border-radius: 14px;
        padding: 1.4rem 1.6rem;
        border: 1px solid rgba(129,140,248,0.2);
        box-shadow: 0 4px 20px rgba(0,0,0,0.15);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
        position: relative;
        overflow: hidden;
    }
    .metric-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 30px rgba(99,102,241,0.2);
    }
    .metric-card::after {
        content: '';
        position: absolute;
        top: 0;
        right: 0;
        width: 80px;
        height: 80px;
        background: radial-gradient(circle, rgba(99,102,241,0.12) 0%, transparent 70%);
        pointer-events: none;
    }
    .metric-label {
        font-size: 0.75rem;
        font-weight: 600;
        color: rgba(165,180,252,0.8);
        text-transform: uppercase;
        letter-spacing: 1px;
        margin-bottom: 0.35rem;
    }
    .metric-value {
        font-size: 2rem;
        font-weight: 800;
        color: #e0e7ff;
        line-height: 1;
    }
    .metric-value.alert { color: #f87171; }
    .metric-value.success { color: #34d399; }
    .metric-value.info { color: #60a5fa; }
    .metric-value.warn { color: #fbbf24; }

    /* ── Section Headers ── */
    .section-header {
        display: flex;
        align-items: center;
        gap: 0.6rem;
        margin: 1.5rem 0 1rem;
        padding-bottom: 0.6rem;
        border-bottom: 2px solid rgba(99,102,241,0.2);
    }
    .section-header h2 {
        color: #c7d2fe;
        font-size: 1.25rem;
        font-weight: 700;
        margin: 0;
    }

    /* ── Alert Table ── */
    .alert-badge {
        display: inline-block;
        padding: 0.2rem 0.65rem;
        border-radius: 20px;
        font-size: 0.7rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    .badge-high { background: rgba(248,113,113,0.2); color: #f87171; border: 1px solid rgba(248,113,113,0.3); }
    .badge-medium { background: rgba(251,191,36,0.2); color: #fbbf24; border: 1px solid rgba(251,191,36,0.3); }
    .badge-low { background: rgba(156,163,175,0.2); color: #9ca3af; border: 1px solid rgba(156,163,175,0.3); }

    /* ── Status Pill ── */
    .status-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        background: rgba(52,211,153,0.15);
        color: #34d399;
        padding: 0.35rem 0.9rem;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 600;
        border: 1px solid rgba(52,211,153,0.25);
    }
    .status-pill.error {
        background: rgba(248,113,113,0.15);
        color: #f87171;
        border-color: rgba(248,113,113,0.25);
    }

    /* ── Pre-run Hero ── */
    .pre-run-container {
        text-align: center;
        padding: 3rem 2rem;
        background: linear-gradient(135deg, #1e1b4b 0%, #312e81 50%, #1e1b4b 100%);
        border-radius: 20px;
        border: 1px solid rgba(129,140,248,0.15);
        margin: 2rem auto;
        max-width: 700px;
    }
    .pre-run-container .emoji-large { font-size: 3.5rem; margin-bottom: 1rem; }
    .pre-run-container h2 {
        color: #e0e7ff;
        font-size: 1.5rem;
        font-weight: 700;
        margin: 0.5rem 0;
    }
    .pre-run-container p {
        color: rgba(199,210,254,0.7);
        font-size: 0.95rem;
        max-width: 500px;
        margin: 0.5rem auto 0;
        line-height: 1.6;
    }

    /* ── Sidebar Tweaks ── */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0f0c29 0%, #1e1b4b 100%);
    }
    section[data-testid="stSidebar"] .stMarkdown h1,
    section[data-testid="stSidebar"] .stMarkdown h2,
    section[data-testid="stSidebar"] .stMarkdown h3 {
        color: #c7d2fe;
    }

    /* ── Smooth animations ── */
    @keyframes fadeInUp {
        from { opacity: 0; transform: translateY(15px); }
        to { opacity: 1; transform: translateY(0); }
    }
    .animate-in {
        animation: fadeInUp 0.5s ease-out forwards;
    }

    /* ── Map Container ── */
    .map-container {
        border-radius: 14px;
        overflow: hidden;
        border: 1px solid rgba(99,102,241,0.2);
        box-shadow: 0 4px 20px rgba(0,0,0,0.2);
    }

    /* ── Footer ── */
    .footer {
        text-align: center;
        color: rgba(156,163,175,0.5);
        font-size: 0.75rem;
        padding: 2rem 0 1rem;
        border-top: 1px solid rgba(99,102,241,0.1);
        margin-top: 3rem;
    }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────
# Hero Header
# ─────────────────────────────────────────────
st.markdown("""
<div class="hero-header">
    <h1>🛤️ Railway Encroachment Monitor</h1>
    <p>AI-Powered Satellite Change Detection using Sentinel-2 NDBI Analysis</p>
</div>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────
# Sidebar — Controls
# ─────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ⚙️ Configuration")

    st.markdown("### 📍 Corridor")
    shapefile_path = st.text_input(
        "Railway shapefile path",
        value="data/shapefiles/railway.shp",
        help="Path to .shp file with railway/highway centerlines"
    )
    buffer_distance = st.slider(
        "Monitoring buffer (meters)",
        min_value=50,
        max_value=300,
        value=100,
        step=10,
        help="Width of the monitoring corridor around the track"
    )

    st.markdown("---")
    st.markdown("### 🛰️ Image Dates")
    t1_dir = st.text_input("Baseline image directory (T1)", value="data/t1")
    t2_dir = st.text_input("Monitoring image directory (T2)", value="data/t2")
    t2_date = st.date_input("Monitoring date (for records)", value=None)
    observation_date = str(t2_date) if t2_date else "2025-01-01"

    st.markdown("---")
    st.markdown("### 🎯 Detection Sensitivity")
    ndbi_threshold = st.slider(
        "NDBI change threshold",
        min_value=0.05,
        max_value=0.40,
        value=0.15,
        step=0.01,
        help="Lower = more detections (more noise). Higher = fewer, more certain detections."
    )
    min_area_pixels = st.slider(
        "Minimum detection size (pixels)",
        min_value=2,
        max_value=30,
        value=5,
        help="1 pixel = 100 m² at 10m resolution. Set 5 = ignore areas < 500 m²"
    )
    max_distance_m = st.slider(
        "Max distance from track to confirm (m)",
        min_value=50,
        max_value=300,
        value=150
    )

    st.markdown("---")
    run_btn = st.button("🚀 Run Detection", type="primary", use_container_width=True)

    st.markdown("---")
    st.markdown("""
    <div style="text-align:center; color: rgba(156,163,175,0.5); font-size: 0.7rem; padding-top: 1rem;">
        Sentinel-2 L2A  ·  10m Resolution<br/>
        NDBI Change Detection Pipeline
    </div>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# Session State
# ─────────────────────────────────────────────
if 'confirmed' not in st.session_state:
    st.session_state.confirmed = []
if 'rejected' not in st.session_state:
    st.session_state.rejected = []
if 'buffer_wgs84' not in st.session_state:
    st.session_state.buffer_wgs84 = None
if 'corridor_gdf' not in st.session_state:
    st.session_state.corridor_gdf = None
if 'ran_once' not in st.session_state:
    st.session_state.ran_once = False
if 'detection_result' not in st.session_state:
    st.session_state.detection_result = None


# ─────────────────────────────────────────────
# Detection Pipeline (runs on button click)
# ─────────────────────────────────────────────
if run_btn:
    with st.spinner("Running detection pipeline..."):

        progress = st.progress(0, text="Loading corridor geometry...")

        try:
            corridor_gdf = load_corridor(shapefile_path)
            buffer_utm, buffer_wgs84 = create_buffer(corridor_gdf, distance_m=buffer_distance)
            progress.progress(15, text="✓ Corridor loaded")

            ep1, ep2 = preprocess_epoch_pair(t1_dir, t2_dir)
            progress.progress(40, text="✓ Images preprocessed & aligned")

            detection_result = run_change_detection(
                ep1, ep2,
                ndbi_threshold=ndbi_threshold
            )
            progress.progress(60, text="✓ Change detection complete")

            clean_mask = clean_detection_mask(
                detection_result['binary_mask'],
                min_area_pixels=min_area_pixels
            )
            progress.progress(75, text="✓ Noise filtering complete")

            raw_detections = extract_detections(
                clean_mask,
                detection_result['transform'],
                corridor_gdf,
                observation_date=observation_date
            )
            progress.progress(88, text="✓ Components extracted")

            confirmed, rejected = verify_encroachments(
                raw_detections,
                buffer_utm,
                max_distance_m=max_distance_m
            )
            progress.progress(95, text="✓ Verification complete")

            # Save outputs
            Path("outputs").mkdir(exist_ok=True)
            if confirmed:
                detections_to_geojson(confirmed, "outputs/detections.geojson")

            st.session_state.confirmed = confirmed
            st.session_state.rejected = rejected
            st.session_state.buffer_wgs84 = buffer_wgs84
            st.session_state.corridor_gdf = corridor_gdf
            st.session_state.detection_result = detection_result
            st.session_state.ran_once = True

            progress.progress(100, text="✓ Pipeline complete")
            time.sleep(0.5)
            progress.empty()

            if confirmed:
                st.markdown(f"""
                <div class="status-pill" style="margin-bottom: 1rem;">
                    ● Detection complete — {len(confirmed)} encroachment(s) found
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown("""
                <div class="status-pill" style="margin-bottom: 1rem;">
                    ● Detection complete — No encroachments found in buffer
                </div>
                """, unsafe_allow_html=True)

        except FileNotFoundError as e:
            st.markdown(f"""
            <div class="status-pill error">
                ✕ File not found: {e}
            </div>
            """, unsafe_allow_html=True)
            st.stop()
        except Exception as e:
            st.markdown(f"""
            <div class="status-pill error">
                ✕ Pipeline error: {e}
            </div>
            """, unsafe_allow_html=True)
            raise


# ─────────────────────────────────────────────
# Dashboard Layout
# ─────────────────────────────────────────────
if st.session_state.ran_once:
    confirmed = st.session_state.confirmed
    rejected = st.session_state.rejected
    buffer_wgs84 = st.session_state.buffer_wgs84
    corridor_gdf = st.session_state.corridor_gdf

    # ── Metric Summary ──
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.markdown(f"""
        <div class="metric-card animate-in">
            <div class="metric-label">🚨 Encroachments</div>
            <div class="metric-value alert">{len(confirmed)}</div>
        </div>
        """, unsafe_allow_html=True)

    with col2:
        st.markdown(f"""
        <div class="metric-card animate-in" style="animation-delay: 0.1s;">
            <div class="metric-label">📍 Total Detections</div>
            <div class="metric-value info">{len(confirmed) + len(rejected)}</div>
        </div>
        """, unsafe_allow_html=True)

    with col3:
        avg_area = f"{np.mean([d['area_m2'] for d in confirmed]):.0f} m²" if confirmed else "—"
        st.markdown(f"""
        <div class="metric-card animate-in" style="animation-delay: 0.2s;">
            <div class="metric-label">📐 Avg Area</div>
            <div class="metric-value warn">{avg_area}</div>
        </div>
        """, unsafe_allow_html=True)

    with col4:
        closest = f"{min([d['distance_m'] for d in confirmed]):.0f} m" if confirmed else "—"
        st.markdown(f"""
        <div class="metric-card animate-in" style="animation-delay: 0.3s;">
            <div class="metric-label">📏 Closest to Track</div>
            <div class="metric-value success">{closest}</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<br/>", unsafe_allow_html=True)

    # ── Map + Table side by side ──
    map_col, table_col = st.columns([3, 2])

    # ── Folium Map ──
    with map_col:
        st.markdown("""
        <div class="section-header">
            <h2>🗺️ Satellite Corridor Map</h2>
        </div>
        """, unsafe_allow_html=True)

        bounds, center_lat, center_lon = get_buffer_bounds_wgs84(buffer_wgs84)

        m = folium.Map(
            location=[center_lat, center_lon],
            zoom_start=14,
            tiles="CartoDB dark_matter"
        )

        # Add satellite tile option
        folium.TileLayer(
            tiles='https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
            attr='Google Satellite',
            name='Satellite View'
        ).add_to(m)

        folium.TileLayer(
            tiles='CartoDB positron',
            name='Light Map'
        ).add_to(m)

        # Draw buffer zone (indigo/blue glow)
        buffer_json = json.loads(buffer_wgs84.to_json())
        folium.GeoJson(
            buffer_json,
            name="Monitoring Buffer",
            style_function=lambda x: {
                'fillColor': '#6366f1',
                'color': '#818cf8',
                'weight': 2,
                'fillOpacity': 0.10,
                'dashArray': '5, 8'
            },
            tooltip="Monitoring corridor buffer zone"
        ).add_to(m)

        # Draw confirmed encroachments (red)
        for det in confirmed:
            lat1, lon1 = det['bbox_latlon'][0]
            lat2, lon2 = det['bbox_latlon'][1]

            # Bounding box rectangle
            color = '#ef4444' if det['confidence'] == 'HIGH' else '#f59e0b' if det['confidence'] == 'MEDIUM' else '#6b7280'
            folium.Rectangle(
                bounds=[[lat1, lon1], [lat2, lon2]],
                color=color,
                weight=2,
                fill=True,
                fill_color=color,
                fill_opacity=0.25,
                tooltip=f"{det['id']} | {det['area_m2']:.0f} m² | {det['confidence']} confidence"
            ).add_to(m)

            # Centroid marker with pulsing effect
            folium.CircleMarker(
                location=[det['lat'], det['lon']],
                radius=7,
                color=color,
                fill=True,
                fill_color=color,
                fill_opacity=0.9,
                popup=folium.Popup(
                    f"""
                    <div style="font-family: 'Inter', sans-serif; min-width: 180px;">
                        <div style="font-weight: 700; font-size: 14px; color: #1e1b4b; margin-bottom: 6px;">
                            {det['id']}
                        </div>
                        <table style="font-size: 12px; color: #374151; width: 100%;">
                            <tr><td style="padding: 2px 0; color: #6b7280;">Latitude</td><td style="text-align: right;">{det['lat']}</td></tr>
                            <tr><td style="padding: 2px 0; color: #6b7280;">Longitude</td><td style="text-align: right;">{det['lon']}</td></tr>
                            <tr><td style="padding: 2px 0; color: #6b7280;">Area</td><td style="text-align: right; font-weight: 600;">{det['area_m2']:.0f} m²</td></tr>
                            <tr><td style="padding: 2px 0; color: #6b7280;">Distance</td><td style="text-align: right;">{det['distance_m']:.0f} m</td></tr>
                            <tr><td style="padding: 2px 0; color: #6b7280;">Confidence</td><td style="text-align: right; font-weight: 700; color: {'#ef4444' if det['confidence'] == 'HIGH' else '#f59e0b' if det['confidence'] == 'MEDIUM' else '#6b7280'};">{det['confidence']}</td></tr>
                            <tr><td style="padding: 2px 0; color: #6b7280;">Observed</td><td style="text-align: right;">{det['first_observed']}</td></tr>
                        </table>
                    </div>
                    """,
                    max_width=250
                )
            ).add_to(m)

        # Draw rejected (grey, dimmed)
        for det in rejected:
            folium.CircleMarker(
                location=[det['lat'], det['lon']],
                radius=4,
                color='#4b5563',
                fill=True,
                fill_color='#6b7280',
                fill_opacity=0.4,
                tooltip=f"Outside buffer: {det.get('rejection_reason', '')}"
            ).add_to(m)

        # Legend
        legend_html = """
        <div style="position: fixed; bottom: 30px; left: 30px; z-index: 1000;
                    background: rgba(15,12,41,0.92); padding: 14px 18px; border-radius: 10px;
                    border: 1px solid rgba(99,102,241,0.3); font-size: 12px;
                    font-family: 'Inter', sans-serif; color: #c7d2fe;
                    box-shadow: 0 4px 20px rgba(0,0,0,0.4); backdrop-filter: blur(10px);">
            <div style="font-weight: 700; margin-bottom: 8px; font-size: 13px; color: #e0e7ff;">Legend</div>
            <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px;">
                <span style="width: 14px; height: 14px; background: rgba(99,102,241,0.3); border: 1.5px dashed #818cf8; border-radius: 3px; display: inline-block;"></span>
                <span>Buffer Zone</span>
            </div>
            <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px;">
                <span style="width: 14px; height: 14px; background: #ef4444; border-radius: 50%; display: inline-block;"></span>
                <span>High Confidence</span>
            </div>
            <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px;">
                <span style="width: 14px; height: 14px; background: #f59e0b; border-radius: 50%; display: inline-block;"></span>
                <span>Medium Confidence</span>
            </div>
            <div style="display: flex; align-items: center; gap: 6px;">
                <span style="width: 14px; height: 14px; background: #6b7280; border-radius: 50%; display: inline-block;"></span>
                <span>Outside Buffer</span>
            </div>
        </div>
        """
        m.get_root().html.add_child(folium.Element(legend_html))

        folium.LayerControl().add_to(m)

        st.markdown('<div class="map-container">', unsafe_allow_html=True)
        st_folium(m, width=None, height=520, use_container_width=True)
        st.markdown('</div>', unsafe_allow_html=True)

    # ── Alert Table ──
    with table_col:
        st.markdown("""
        <div class="section-header">
            <h2>🚨 Encroachment Alerts</h2>
        </div>
        """, unsafe_allow_html=True)

        if confirmed:
            # Confidence distribution
            high_count = sum(1 for d in confirmed if d['confidence'] == 'HIGH')
            med_count = sum(1 for d in confirmed if d['confidence'] == 'MEDIUM')
            low_count = sum(1 for d in confirmed if d['confidence'] == 'LOW')

            st.markdown(f"""
            <div style="display: flex; gap: 0.6rem; margin-bottom: 1rem; flex-wrap: wrap;">
                <span class="alert-badge badge-high">🔴 {high_count} High</span>
                <span class="alert-badge badge-medium">🟡 {med_count} Medium</span>
                <span class="alert-badge badge-low">⚪ {low_count} Low</span>
            </div>
            """, unsafe_allow_html=True)

            df = pd.DataFrame([{
                'ID': d['id'],
                'Latitude': d['lat'],
                'Longitude': d['lon'],
                'Area (m²)': int(d['area_m2']),
                'Dist. (m)': int(d['distance_m']),
                'Confidence': d['confidence'],
                'Date': d['first_observed']
            } for d in confirmed])

            def style_confidence(val):
                if val == 'HIGH':
                    return 'background-color: rgba(248,113,113,0.15); color: #f87171; font-weight: bold'
                elif val == 'MEDIUM':
                    return 'background-color: rgba(251,191,36,0.15); color: #fbbf24'
                return 'background-color: rgba(156,163,175,0.1); color: #9ca3af'

            styled_df = df.style.map(style_confidence, subset=['Confidence'])
            st.dataframe(styled_df, use_container_width=True, hide_index=True, height=350)

            st.markdown("<br/>", unsafe_allow_html=True)

            # Export buttons
            exp_col1, exp_col2 = st.columns(2)
            with exp_col1:
                csv = df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="⬇️ Export CSV",
                    data=csv,
                    file_name="encroachment_alerts.csv",
                    mime="text/csv",
                    use_container_width=True
                )
            with exp_col2:
                if Path("outputs/detections.geojson").exists():
                    with open("outputs/detections.geojson", "rb") as f:
                        st.download_button(
                            label="⬇️ Export GeoJSON",
                            data=f,
                            file_name="encroachment_detections.geojson",
                            mime="application/json",
                            use_container_width=True
                        )
        else:
            st.markdown("""
            <div style="text-align: center; padding: 3rem 1rem; color: rgba(199,210,254,0.6);">
                <div style="font-size: 2.5rem; margin-bottom: 0.5rem;">✅</div>
                <p style="font-size: 0.95rem;">No confirmed encroachments<br/>in the monitoring buffer.</p>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("<br/>", unsafe_allow_html=True)

    # ── NDBI Diagnostic Panel ──
    with st.expander("🔬 Diagnostic — NDBI Change Analysis", expanded=False):
        diag_col1, diag_col2 = st.columns(2)

        with diag_col1:
            detection_result = st.session_state.detection_result
            if detection_result is not None:
                st.markdown("**NDBI Change Score Distribution**")
                raw_change = detection_result['raw_change']
                flat = raw_change[raw_change != 0].flatten()
                if len(flat) > 0:
                    hist_data = pd.DataFrame({'NDBI Change': np.random.choice(flat, min(5000, len(flat)), replace=False)})
                    st.bar_chart(hist_data, height=250)

        with diag_col2:
            st.markdown("**Detection Parameters Used**")
            st.markdown(f"""
            | Parameter | Value |
            |---|---|
            | NDBI Threshold | `{ndbi_threshold}` |
            | Min Area | `{min_area_pixels} px` ({min_area_pixels * 100} m²) |
            | Buffer Distance | `{buffer_distance} m` |
            | Max Distance | `{max_distance_m} m` |
            | Confirmed | `{len(confirmed)}` |
            | Rejected | `{len(rejected)}` |
            """)

    # ── Footer ──
    st.markdown("""
    <div class="footer">
        Railway Encroachment Monitor v1.0  ·  Sentinel-2 NDBI Change Detection  ·  Built for PoC Demo
    </div>
    """, unsafe_allow_html=True)

else:
    # ── Pre-run state — show instructions ──
    st.markdown("""
    <div class="pre-run-container animate-in">
        <div class="emoji-large">🛰️</div>
        <h2>Configure & Launch Detection</h2>
        <p>
            Set your corridor shapefile, Sentinel-2 image directories, and detection
            parameters in the sidebar — then click <strong>Run Detection</strong> to analyze.
        </p>
    </div>
    """, unsafe_allow_html=True)

    with st.expander("📋 Quick Start Guide", expanded=True):
        st.markdown("""
        **Before running:**
        1. Download Sentinel-2 bands (B04, B08, B11) for two dates → `data/t1/` and `data/t2/`
        2. Place your railway/highway shapefile → `data/shapefiles/railway.shp`
        3. Set dates and buffer distance in the sidebar
        4. Click **Run Detection**

        **What the system detects:**
        - Newly constructed structures within the monitoring corridor
        - Changes in built-up density (NDBI increase)
        - Minimum detectable area: ~500 m² (5 pixels at 10m resolution)

        **Data Sources:**
        - [Copernicus Open Access Hub](https://browser.dataspace.copernicus.eu/) — Free Sentinel-2 imagery
        - [USGS EarthExplorer](https://earthexplorer.usgs.gov/) — Alternative download
        - OpenStreetMap via `osmnx` — Railway/highway centerlines
        """)

    with st.expander("🏗️ Pipeline Architecture"):
        st.markdown("""
        ```
        Sentinel-2 T1 ──┐
                        ├── Align ── NDBI ── Δ Change ── Threshold ── Morphology ── Extract ── Verify ── Dashboard
        Sentinel-2 T2 ──┘                                                              │
                                                                                        ├── GeoJSON
        Railway .shp ── Buffer ─────────────────────────────────────────────────────────┘
        ```

        | Stage | Method | Purpose |
        |---|---|---|
        | Preprocessing | Bilinear reprojection | Align T1↔T2, upsample B11 20m→10m |
        | Index | NDBI = (SWIR-NIR)/(SWIR+NIR) | Isolate built-up surfaces |
        | Detection | ΔNDBI > threshold | Flag new construction |
        | Masking | NDVI > 0.4 excluded | Remove vegetation false positives |
        | Filtering | Morphological open/close | Remove salt noise, fill holes |
        | Extraction | Connected components | Geo-code each detection |
        | Verification | Spatial containment | Confirm within corridor buffer |
        """)

    # ── Footer ──
    st.markdown("""
    <div class="footer">
        Railway Encroachment Monitor v1.0  ·  Sentinel-2 NDBI Change Detection  ·  Built for PoC Demo
    </div>
    """, unsafe_allow_html=True)
