# -*- coding: utf-8 -*-
# utils.py — ฟังก์ชันกลางที่ใช้ร่วมกันทุกหน้า

import streamlit as st
import requests
from datetime import datetime, timezone, timedelta

# ─── Thailand timezone helper (UTC+7) ───────────────────────────────────
_TH_TZ = timezone(timedelta(hours=7))

def now_th() -> datetime:
    """คืนค่าเวลาปัจจุบันในโซนเวลาไทย (UTC+7) เป็น naive datetime"""
    return datetime.now(_TH_TZ).replace(tzinfo=None)

# ─────────────────────────────────────────
#  CONFIG — อ่านจาก st.secrets (Streamlit Cloud)
#  หรือ .streamlit/secrets.toml (local)
# ─────────────────────────────────────────
def _get_secret(section: str, key: str, fallback: str = "") -> str:
    """อ่าน secret แบบปลอดภัย — ถ้าไม่มีใช้ fallback"""
    try:
        return st.secrets[section][key]
    except Exception:
        return fallback

SUPABASE_URL = _get_secret("supabase", "url", "https://lfwdstvfqoziyewdfkdv.supabase.co")

# ใช้ service_role key (เก็บใน Streamlit Secrets เท่านั้น) — ฝั่ง server เรียกฐานข้อมูลได้แม้เปิด RLS
# ถ้ายังไม่ได้ตั้งค่า จะ fallback เป็น anon key (publishable key ไม่ใช่ความลับ —
# หลังปิดสิทธิ์ anon ด้วย RLS แล้ว key นี้จะอ่าน/เขียนข้อมูลไม่ได้)
_ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Imxmd2RzdHZmcW96aXlld2Rma2R2Iiwicm9sZSI6"
    "ImFub24iLCJpYXQiOjE3NzUxODIzNzMsImV4cCI6MjA5MDc1ODM3M30.BxVhK0oPD0YbDB7NjrGtnUzvIN94fcfh4fJPua2mc6E"
)
SUPABASE_KEY = (
    _get_secret("supabase", "service_key")
    or _get_secret("supabase", "anon_key")
    or _ANON_KEY
)
TABLE             = "pipe_repairs"
TECHNICIANS_TABLE = "technicians"

# Telegram — ต้องตั้งใน Streamlit Secrets เท่านั้น (ห้ามใส่ token ในโค้ด)
TELEGRAM_BOT_TOKEN = _get_secret("telegram", "bot_token")
TELEGRAM_CHAT_ID   = _get_secret("telegram", "chat_id", "-1003878541089")

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=representation",
}

_TIMEOUT = 15
_DB_DOWN_MSG = (
    "⚠️ เชื่อมต่อฐานข้อมูลไม่ได้ — ฐานข้อมูล Supabase อาจถูกพัก (pause) "
    "หรืออินเทอร์เน็ตขัดข้อง กรุณาลองใหม่อีกครั้ง หรือแจ้งผู้ดูแลระบบ"
)


def _db(method: str, path: str, **kw):
    """เรียก Supabase REST — คืน Response หรือ None ถ้าเชื่อมต่อไม่ได้ (แสดงข้อความแทน traceback)"""
    kw.setdefault("headers", HEADERS)
    kw.setdefault("timeout", _TIMEOUT)
    try:
        return requests.request(method, f"{SUPABASE_URL}/rest/v1/{path}", **kw)
    except requests.exceptions.RequestException:
        if not st.session_state.get("_db_down_shown"):
            st.session_state["_db_down_shown"] = True
            st.error(_DB_DOWN_MSG)
        return None


def _json(r):
    try:
        return r.json()
    except ValueError:
        return {"error": r.text}


# ─────────────────────────────────────────
#  SUPABASE HELPERS — pipe_repairs
# ─────────────────────────────────────────
def fetch_all(filters: dict = None, limit: int = 500):
    """ดึงข้อมูลทั้งหมดจาก Supabase"""
    params = f"?select=*&order=recorded_at.desc&limit={limit}"
    if filters:
        for k, v in filters.items():
            params += f"&{k}=eq.{v}"
    r = _db("GET", f"{TABLE}{params}")
    return r.json() if r is not None and r.ok else []


def insert_record(data: dict):
    """เพิ่มข้อมูลใหม่"""
    r = _db("POST", TABLE, json=data)
    if r is None:
        return False, {"error": _DB_DOWN_MSG}
    return r.ok, _json(r)


def update_record(record_id: int, data: dict):
    """อัปเดตข้อมูล"""
    r = _db("PATCH", f"{TABLE}?id=eq.{record_id}", json=data)
    if r is None:
        return False, {"error": _DB_DOWN_MSG}
    return r.ok, _json(r)


def delete_record(record_id: int):
    """ลบรายการงานซ่อม"""
    r = _db("DELETE", f"{TABLE}?id=eq.{record_id}")
    if r is None:
        return False, 0
    return r.ok, r.status_code


# ─────────────────────────────────────────
#  SUPABASE HELPERS — technicians
# ─────────────────────────────────────────
def fetch_technicians(active_only: bool = True):
    """ดึงรายชื่อพนักงาน/ช่าง"""
    params = "?select=*&order=name.asc"
    if active_only:
        params += "&active=eq.true"
    r = _db("GET", f"{TECHNICIANS_TABLE}{params}")
    return r.json() if r is not None and r.ok else []


def insert_technician(data: dict):
    """เพิ่มพนักงาน/ช่างใหม่"""
    r = _db("POST", TECHNICIANS_TABLE, json=data)
    if r is None:
        return False, {"error": _DB_DOWN_MSG}
    return r.ok, _json(r)


def update_technician(tech_id: int, data: dict):
    """อัปเดตข้อมูลพนักงาน"""
    r = _db("PATCH", f"{TECHNICIANS_TABLE}?id=eq.{tech_id}", json=data)
    if r is None:
        return False, {"error": _DB_DOWN_MSG}
    return r.ok, _json(r)


def get_technician_names(role_filter: str = None):
    """คืนรายชื่อพนักงานเป็น list สำหรับ selectbox"""
    techs = fetch_technicians(active_only=True)
    if role_filter:
        techs = [t for t in techs if t.get("role") == role_filter]
    names = [t["name"] for t in techs]
    return names if names else ["ไม่มีข้อมูล"]


# ─────────────────────────────────────────
#  CHANNELS
# ─────────────────────────────────────────
CHANNELS = [
    "Line",
    "Facebook",
    "Call Center 1162",
    "โทรศัพท์แจ้ง",
    "Walk-in (เข้ามาแจ้งเอง)",
]


# ─────────────────────────────────────────
#  TELEGRAM NOTIFY
# ─────────────────────────────────────────
def send_line_notify(message: str):
    """ส่งแจ้งเตือนผ่าน Telegram Bot"""
    token = _get_secret("telegram", "bot_token", TELEGRAM_BOT_TOKEN)
    chat_id = _get_secret("telegram", "chat_id", TELEGRAM_CHAT_ID)
    if not token or not chat_id:
        return False, "ยังไม่ได้ตั้งค่า Telegram"
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        r = requests.post(
            url,
            json={"chat_id": chat_id, "text": message},
            timeout=10,
        )
        return r.ok, r.text
    except Exception as e:
        return False, str(e)


# ─────────────────────────────────────────
#  MOBILE STYLE
# ─────────────────────────────────────────
def apply_mobile_style():
    import streamlit.components.v1 as components

    # ── CSS: Thai font + Material Symbols fix + กปภ. Blue Theme ──
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200');
        @import url('https://fonts.googleapis.com/css2?family=Sarabun:wght@400;600;700;900&display=swap');

        /* ── ฟอนต์ไทย ── */
        html, body, * {
            font-family: 'Sarabun', 'Leelawadee UI', 'Leelawadee', 'Tahoma',
                         'Noto Sans Thai', sans-serif !important;
        }

        /* ── Material Symbols ── */
        [data-testid="stIconMaterial"],
        .material-symbols-rounded,
        span[class*="material"] {
            font-family: 'Material Symbols Rounded' !important;
            font-variation-settings: 'FILL' 0, 'wght' 400, 'GRAD' 0, 'opsz' 24 !important;
            font-style: normal !important; font-weight: normal !important;
            line-height: 1 !important; letter-spacing: normal !important;
            text-transform: none !important; white-space: nowrap !important;
            display: inline-block !important;
        }

        /* ════════════════════════════════
           🔵 กปภ. BLUE THEME
        ════════════════════════════════ */

        /* พื้นหลัง — ฟ้าอ่อน ทึบ 100% */
        html, body { background-color: #EBF5FB !important; }
        .stApp,
        [data-testid="stAppViewContainer"],
        [data-testid="stAppViewBlockContainer"],
        [data-testid="stMain"],
        [data-testid="stMainBlockContainer"] {
            background-color: #EBF5FB !important;
        }

        /* ═══ SIDEBAR — navy gradient ═══ */
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0D3B6E 0%, #1565C0 100%) !important;
            min-width: 0 !important;
        }
        section[data-testid="stSidebar"] * { color: #FFFFFF !important; }
        section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {
            border-radius: 10px !important;
            margin: 3px 10px !important;
            padding: 0.6rem 0.9rem !important;
            color: rgba(255,255,255,0.90) !important;
            transition: background 0.2s;
            font-size: 1.05rem !important;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {
            background: rgba(255,255,255,0.18) !important;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] {
            background: rgba(255,255,255,0.28) !important;
            font-weight: 700 !important;
            border-left: 3px solid #90CAF9 !important;
        }
        [data-testid="collapsedControl"] {
            background: #0D3B6E !important;
            color: white !important;
        }

        /* ═══ MAIN CONTENT — mobile-first ═══ */
        .block-container {
            padding: 0.8rem 0.75rem 3rem !important;
            max-width: 500px;
            margin: auto;
        }

        /* ═══ CARDS / EXPANDERS ═══ */
        [data-testid="stExpander"] {
            background: #FFFFFF !important;
            border: 1.5px solid #BBDEFB !important;
            border-radius: 16px !important;
            box-shadow: 0 3px 12px rgba(0,102,204,0.09) !important;
            margin-bottom: 0.6rem !important;
        }
        [data-testid="stExpander"] summary {
            border-radius: 16px !important;
            padding: 0.7rem 1rem !important;
            font-size: 1.05rem !important;
        }
        [data-testid="stExpander"] summary:hover {
            background: #E3F2FD !important;
        }

        /* ═══ METRIC CONTAINERS ═══ */
        [data-testid="metric-container"] {
            background: #FFFFFF;
            border-radius: 14px;
            padding: 14px;
            border: 1.5px solid #BBDEFB;
            box-shadow: 0 3px 10px rgba(0,102,204,0.08);
        }

        /* ═══ BUTTONS — touch-friendly ═══ */
        .stButton > button {
            background: linear-gradient(135deg, #0066CC 0%, #1565C0 100%) !important;
            color: white !important;
            border: none !important;
            border-radius: 14px !important;
            padding: 0.75rem 1rem !important;
            font-size: 1.05rem !important;
            font-weight: 700 !important;
            min-height: 52px !important;
            width: 100%;
            box-shadow: 0 3px 10px rgba(0,102,204,0.28) !important;
            transition: all 0.2s ease !important;
            letter-spacing: 0.02em !important;
        }
        .stButton > button:hover {
            background: linear-gradient(135deg, #004FA3 0%, #0D47A1 100%) !important;
            box-shadow: 0 5px 16px rgba(0,102,204,0.40) !important;
            transform: translateY(-2px) !important;
        }
        .stButton > button:active { transform: translateY(0) !important; }

        /* ═══ INPUT / SELECT — larger touch targets ═══ */
        .stSelectbox, .stTextInput, .stTextArea { font-size: 1.05rem; }
        .stTextInput input, .stTextArea textarea {
            border: 1.5px solid #BBDEFB !important;
            border-radius: 12px !important;
            background: #FFFFFF !important;
            padding: 0.6rem 0.75rem !important;
            font-size: 1.05rem !important;
            min-height: 46px !important;
        }
        .stTextInput input:focus, .stTextArea textarea:focus {
            border-color: #0066CC !important;
            box-shadow: 0 0 0 3px rgba(0,102,204,0.15) !important;
        }
        label[data-testid="stWidgetLabel"] p {
            font-size: 0.95rem !important;
            font-weight: 600 !important;
            color: #0D3B6E !important;
        }

        /* ═══ RADIO / CHECKBOX ═══ */
        [data-testid="stRadio"] label,
        [data-testid="stCheckbox"] label {
            font-size: 1rem !important;
            padding: 0.3rem 0 !important;
        }

        /* ═══ TABS ═══ */
        [data-testid="stTabs"] [role="tablist"] {
            background: #D6EAF8;
            border-radius: 14px;
            padding: 4px; gap: 4px;
        }
        [data-testid="stTabs"] [role="tab"] {
            border-radius: 10px !important;
            font-weight: 600 !important;
            color: #0D3B6E !important;
            padding: 0.5rem 0.75rem !important;
            transition: all 0.2s !important;
        }
        [data-testid="stTabs"] [role="tab"][aria-selected="true"] {
            background: #FFFFFF !important;
            color: #0D3B6E !important;
            box-shadow: 0 2px 8px rgba(0,102,204,0.15) !important;
        }

        /* ═══ DIVIDER ═══ */
        hr { border-color: #BBDEFB !important; margin: 0.8rem 0 !important; }

        /* ═══ TYPOGRAPHY ═══ */
        h1 { font-size: 1.5rem !important; color: #0D3B6E !important; font-weight: 900 !important; }
        h2 { font-size: 1.25rem !important; color: #1565C0 !important; font-weight: 700 !important; }
        h3 { color: #1565C0 !important; font-weight: 700 !important; }
        p, li { font-size: 1rem !important; line-height: 1.6 !important; }

        /* ═══ ALERTS ═══ */
        [data-testid="stAlert"] {
            border-radius: 14px !important;
            border: none !important;
            font-size: 1rem !important;
        }

        /* ═══ DATAFRAME ═══ */
        [data-testid="stDataFrame"] {
            border-radius: 12px !important;
            overflow: hidden !important;
        }

        /* ═══ CAPTION ═══ */
        .stCaption, [data-testid="stCaptionContainer"] p {
            font-size: 0.85rem !important;
            color: #1565C0 !important;
        }

        /* ═══ SCROLLBAR ═══ */
        ::-webkit-scrollbar { width: 4px; }
        ::-webkit-scrollbar-thumb { background: #90CAF9; border-radius: 4px; }

        /* ═══ iOS safe area ═══ */
        @supports (padding-bottom: env(safe-area-inset-bottom)) {
            .block-container {
                padding-bottom: calc(3rem + env(safe-area-inset-bottom)) !important;
            }
        }
    </style>
    """, unsafe_allow_html=True)

    components.html("""
    <script>
    (function() {
        var MAP = {
            'keyboard_arrow_right': '▶',
            'keyboard_arrow_down':  '▼',
            'keyboard_arrow_up':    '▲',
            'keyboard_arrow_left':  '◀',
            'expand_more':          '▼',
            'expand_less':          '▲',
            'chevron_right':        '›',
            'chevron_left':         '‹',
            'arrow_forward_ios':    '›',
            'arrow_back_ios':       '‹',
            'search':               '🔍',
            'close':                '✕',
            'check':                '✓',
            'refresh':              '↺',
            'download':             '⬇',
            'upload':               '⬆',
            'edit':                 '✏',
            'delete':               '🗑',
            'add':                  '+',
            'remove':               '−',
            'info':                 'ℹ',
            'warning':              '⚠',
            'error':                '✗',
        };
        function isBroken(el) { return el.scrollWidth > 30; }
        function fix() {
            try {
                var icons = window.parent.document.querySelectorAll('[data-testid="stIconMaterial"]');
                icons.forEach(function(el) {
                    var txt = el.textContent.trim();
                    if (MAP[txt] && isBroken(el)) {
                        el.textContent = MAP[txt];
                        el.style.fontFamily = 'sans-serif';
                        el.style.fontSize   = '14px';
                        el.style.lineHeight = '1';
                    }
                });
            } catch(e) {}
        }
        fix();
        try {
            new MutationObserver(fix).observe(
                window.parent.document.body,
                { childList: true, subtree: true }
            );
        } catch(e) {}
    })();
    </script>
    """, height=0)
