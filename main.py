
import os
import re
import json
import time
import html
import base64
import random
import smtplib
import requests
import subprocess
import traceback
import urllib.parse
from datetime import datetime
from typing import Dict, Any, Optional, List
from email.message import EmailMessage
from fastapi import FastAPI, Request, BackgroundTasks, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse
import imageio_ffmpeg
import speech_recognition as sr

app = FastAPI(title="Yemot Sales IVR System - Supabase Full Voice")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===================================================================
# 1. הגדרה לפתיחה/סגירה של שלוחות תפריט ראשי (True = פתוח, False = סגור)
OPEN_BRANCHES = {
    "1": True,   # שלוחה 1: הודעות
    "2": True,   # שלוחה 2: הזמנות
    "3": True,   # שלוחה 3: אזור אישי
    "4": True,   # שלוחה 4: רישום לצינתוקים כללי
    "5": True    # שלוחה 5: השארת הודעה לגבאי
}

# רשימת מספרי טלפון שמורשים להיכנס למערכת גם כשהשלוחה סגורה (VIP)
ALLOWED_PHONES_WHEN_CLOSED = [
    "0533160009",
    "0527123207"
]

# 2. הגדרות שמע (True = השמעת הקלטות מערכת מתיקיית 'הודעות מערכת')
USE_AUDIO_FILES = False
AUDIO_FOLDER = "הודעות מערכת"

# 3. השמעת כל הקטגוריות (אם קטגוריה ריקה – משמיע 096 שאין מוצרים)
HIDE_EMPTY_CATEGORIES = False
# ===================================================================

# הגדרות ימות המשיח ו-Supabase
YEMOT_TOKEN = os.environ.get("YEMOT_TOKEN", "093136538:112131")
OTP_YEMOT_TOKEN = os.environ.get("OTP_YEMOT_TOKEN", YEMOT_TOKEN)
OTP_CALLER_ID = os.environ.get("OTP_CALLER_ID", "")

SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://aijsmemxlnbnqjsbszby.supabase.co").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

# הגדרות מייל לשליחת הודעה לגבאי
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASS = os.environ.get("SMTP_PASS", "")
GABAI_EMAIL = os.environ.get("GABAI_EMAIL", "")

# הגדרות סליקת אשראי (נדרים פלוס, תשלום 1 בלבד)
CREDIT_CARD_PROVIDER = "nedarim_plus"
CREDIT_CARD_REGISTER_NO = "4001388"
CREDIT_CARD_MAX_PAYMENTS = "1"
CREDIT_CARD_CURRENCY = os.environ.get("CREDIT_CARD_CURRENCY", "1")  # 1 = שקל

PENDING_FILE = "/tmp/pending_tzintuk_returns.json"
SAVED_CARTS_FILE = "/tmp/saved_carts.json"

CACHE = {
    "users": {},
    "website_profiles_by_phone": {},
    "community_codes": {},
    "discounts": {},
    "categories": [],
    "products": [],
    "transactions": [],
    "cities": [],
    "station_fee": 12.0,
    "active_sale": None,
    "active_sale_id": None,
    "last_loaded": 0.0,
    "is_loading": False
}

SESSIONS: Dict[str, Dict[str, Any]] = {}
SAVED_CARTS: Dict[str, Dict[str, Any]] = {}
OTP_PENDING: Dict[str, str] = {}
PENDING_TZINTUK: Dict[str, Dict[str, Any]] = {}

STEP_PARAM_MAP = {
    "ENTRY_ABANDONED_CART_CHOICE": ["entry_cart_choice", "ApiRealAnswer"],
    "WELCOME": ["welcome_choice", "ApiRealAnswer"],
    "LOGIN_PHONE": ["login_phone", "ApiRealAnswer"],
    "LOGIN_PASS": ["login_pass", "ApiRealAnswer"],
    "LOGIN_WRONG_PASS": ["wrong_pass_choice", "ApiRealAnswer"],
    "FORGOT_OTP_INPUT": ["forgot_otp_input", "ApiRealAnswer"],
    "FORGOT_NEW_PASS": ["forgot_new_pass", "ApiRealAnswer"],
    "REG_PHONE": ["reg_phone", "ApiRealAnswer"],
    "REG_NAME": ["reg_name", "my_rec", "ApiRealAnswer"],
    "REG_NAME_CONFIRM": ["reg_name_confirm_choice", "ApiRealAnswer"],
    "REG_CITY": ["reg_city", "ApiRealAnswer"],
    "REG_ADDRESS": ["reg_address", "my_rec", "ApiRealAnswer"],
    "REG_ADDRESS_CONFIRM": ["reg_address_confirm_choice", "ApiRealAnswer"],
    "REG_COMMUNITY_CHOICE": ["reg_community_choice", "ApiRealAnswer"],
    "REG_COMMUNITY_CODE": ["reg_community_code", "ApiRealAnswer"],
    "REG_RETURN_FROM_TZINTUK": [],
    "REG_PASSWORD": ["reg_password", "ApiRealAnswer"],
    "REG_END_MENU": ["reg_end_choice", "ApiRealAnswer"],
    "RESTORE_CART_CHOICE": ["restore_cart_choice", "ApiRealAnswer"],
    "MAIN_MENU": ["cat_choice", "ApiRealAnswer"],
    "SKU_INPUT": ["sku_input", "ApiRealAnswer"],
    "PRODUCT_LIST_MENU": ["prod_list_choice", "ApiRealAnswer"],
    "PRODUCT_LOOP": ["product_choice", "ApiRealAnswer"],
    "ATTR_INPUT": ["attr_input", "ApiRealAnswer"],
    "QTY_INPUT": ["qty_input", "ApiRealAnswer"],
    "AFTER_ADD_MENU": ["after_add_choice", "ApiRealAnswer"],
    "CONFIRM_CHECKOUT_FEE": ["checkout_confirm_choice", "ApiRealAnswer"],
    "PERSONAL_AREA_MENU": ["personal_choice", "ApiRealAnswer"],
    "UPD_NAME_MENU": ["upd_name_choice", "ApiRealAnswer"],
    "UPD_NAME_REC": ["upd_name_rec", "my_rec", "ApiRealAnswer"],
    "UPD_NAME_CONFIRM": ["upd_name_confirm", "ApiRealAnswer"],
    "UPD_CITY_MENU": ["upd_city_choice", "ApiRealAnswer"],
    "UPD_CITY_SELECT": ["upd_city_select", "ApiRealAnswer"],
    "UPD_ADDR_MENU": ["upd_addr_choice", "ApiRealAnswer"],
    "UPD_ADDR_REC": ["upd_addr_rec", "my_rec", "ApiRealAnswer"],
    "UPD_ADDR_CONFIRM": ["upd_addr_confirm", "ApiRealAnswer"],
    "UPD_PHONE_MENU": ["upd_phone_choice", "ApiRealAnswer"],
    "UPD_PHONE_INPUT": ["upd_phone_input", "ApiRealAnswer"],
    "UPD_COMMUNITY_MENU": ["upd_comm_choice", "ApiRealAnswer"],
    "UPD_COMMUNITY_INPUT": ["upd_comm_input", "ApiRealAnswer"],
    "UPD_PASS_MENU": ["upd_pass_choice", "ApiRealAnswer"],
    "UPD_PASS_INPUT": ["upd_pass_input", "ApiRealAnswer"],
    "UPD_TZINTUK_MENU": ["upd_tzintuk_choice", "ApiRealAnswer"],
    "UPD_RETURN_FROM_TZINTUK": [],
    "TX_HISTORY_ITEM": ["tx_item_choice", "ApiRealAnswer"],
    "GABAI_AUTH_PHONE": ["gabai_auth_phone", "ApiRealAnswer"],
    "GABAI_TZINTUK_PROMPT": ["gabai_tzintuk_choice", "ApiRealAnswer"],
    "GABAI_RETURN_FROM_TZINTUK": [],
    "GABAI_RECORD_MSG": ["gabai_msg", "my_rec", "ApiRealAnswer"]
}

# -------------------------------------------------------------------
# 0. חיבור ישיר ל-Supabase REST API
# -------------------------------------------------------------------
def sb_headers(extra: Optional[dict] = None) -> dict:
    h = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json"
    }
    if extra:
        h.update(extra)
    return h

def sb_get(table: str, params: Optional[dict] = None) -> List[dict]:
    if not SUPABASE_URL or not SUPABASE_KEY:
        return []
    try:
        q = {"select": "*", "limit": "5000"}
        if params:
            q.update(params)
        res = requests.get(f"{SUPABASE_URL}/rest/v1/{table}", headers=sb_headers(), params=q, timeout=8)
        if res.status_code >= 400:
            return []
        data = res.json()
        return data if isinstance(data, list) else []
    except Exception as e:
        print(f"[Supabase GET:{table} EXC] {e}", flush=True)
        return []

def sb_insert(table: str, payload: Any, upsert: bool = False, on_conflict: str = "") -> Optional[Any]:
    if not SUPABASE_URL or not SUPABASE_KEY:
        return None
    try:
        prefer = "resolution=merge-duplicates,return=representation" if upsert else "return=representation"
        params = {"on_conflict": on_conflict} if (upsert and on_conflict) else None
        res = requests.post(
            f"{SUPABASE_URL}/rest/v1/{table}",
            headers=sb_headers({"Prefer": prefer}),
            params=params,
            json=payload,
            timeout=8
        )
        if res.status_code >= 400:
            return None
        return res.json() if res.text else []
    except Exception as e:
        print(f"[Supabase INSERT:{table} EXC] {e}", flush=True)
        return None

def sb_patch(table: str, filters: dict, payload: dict) -> Optional[Any]:
    if not SUPABASE_URL or not SUPABASE_KEY:
        return None
    try:
        res = requests.patch(
            f"{SUPABASE_URL}/rest/v1/{table}",
            headers=sb_headers({"Prefer": "return=representation"}),
            params=filters,
            json=payload,
            timeout=8
        )
        if res.status_code >= 400:
            return None
        return res.json() if res.text else []
    except Exception as e:
        print(f"[Supabase PATCH:{table} EXC] {e}", flush=True)
        return None

def sb_delete(table: str, filters: dict):
    if not SUPABASE_URL or not SUPABASE_KEY:
        return
    try:
        requests.delete(f"{SUPABASE_URL}/rest/v1/{table}", headers=sb_headers(), params=filters, timeout=8)
    except Exception as e:
        print(f"[Supabase DELETE:{table} EXC] {e}", flush=True)

# -------------------------------------------------------------------
# לוגר מרוכז + ניהול סלי קניות וצינתוקים
# -------------------------------------------------------------------
def log_step(call_id: str, phone: str, step: str, user_input: str, action: str):
    ts = datetime.now().strftime("%H:%M:%S")
    cid = str(call_id)[-6:] if call_id else "------"
    inp = user_input if user_input != "" else "[ריק]"
    print(f"[{ts}] [שיחה:{cid} | טל:{phone}] שלב={step} | קלט={inp} -> {action}", flush=True)

def get_public_base_url(request: Request) -> str:
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
    if host and "localhost" not in host and "127.0.0.1" not in host:
        proto = "https"
    if host:
        return f"{proto}://{host}"
    return str(request.base_url).rstrip("/")

def _load_json_file(path: str) -> dict:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def _save_json_file(path: str, data: dict):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass

def save_abandoned_cart(user_id: str, phone: str, cart: list, user: Optional[dict]):
    if not cart:
        return
    record = {
        "cart": list(cart),
        "user_id": str(user_id or ""),
        "phone": str(phone or ""),
        "user": user,
        "updated_at": datetime.now().timestamp()
    }
    disk = _load_json_file(SAVED_CARTS_FILE)
    db_rows = []
    keys_to_save = set()
    if user_id:
        keys_to_save.add(f"uid:{normalize_phone(user_id) or user_id}")
    if phone:
        keys_to_save.add(f"ph:{normalize_phone(phone) or phone}")
    user_phone = get_user_phone(user) if user else ""
    if user_phone:
        keys_to_save.add(f"ph:{normalize_phone(user_phone) or user_phone}")

    for k in keys_to_save:
        SAVED_CARTS[k] = record
        disk[k] = record
        db_rows.append({
            "cart_key": k,
            "user_id": str(user_id or ""),
            "phone": str(phone or ""),
            "cart": list(cart),
            "updated_at": datetime.utcnow().isoformat()
        })
    _save_json_file(SAVED_CARTS_FILE, disk)
    if db_rows:
        sb_insert("ivr_abandoned_carts", db_rows, upsert=True, on_conflict="cart_key")

def get_abandoned_cart(user_id: str = "", phone: str = "") -> Optional[dict]:
    keys = []
    if user_id:
        keys.append(f"uid:{normalize_phone(user_id) or user_id}")
    if phone:
        keys.append(f"ph:{normalize_phone(phone) or phone}")
    keys = list(dict.fromkeys(keys))

    for k in keys:
        rec = SAVED_CARTS.get(k)
        if rec and rec.get("cart"):
            return rec

    disk = _load_json_file(SAVED_CARTS_FILE)
    for k in keys:
        rec = disk.get(k)
        if rec and rec.get("cart"):
            SAVED_CARTS[k] = rec
            return rec

    if keys:
        rows = sb_get("ivr_abandoned_carts", {"cart_key": f"in.({','.join(keys)})"})
        for r in rows:
            if r.get("cart"):
                uid = r.get("user_id", "")
                ph = r.get("phone", "")
                matched_user = find_any_user_by_phone(ph or uid)
                rec = {
                    "cart": r["cart"],
                    "user_id": uid,
                    "phone": ph,
                    "user": matched_user,
                    "updated_at": datetime.now().timestamp()
                }
                SAVED_CARTS[r["cart_key"]] = rec
                return rec
    return None

def delete_abandoned_cart(user_id: str = "", phone: str = ""):
    disk = _load_json_file(SAVED_CARTS_FILE)
    keys_to_remove = set()
    if user_id:
        keys_to_remove.add(f"uid:{normalize_phone(user_id) or user_id}")
    if phone:
        keys_to_remove.add(f"ph:{normalize_phone(phone) or phone}")

    for store in (SAVED_CARTS, disk):
        for k in list(keys_to_remove):
            rec = store.get(k)
            if rec:
                if rec.get("user_id"):
                    keys_to_remove.add(f"uid:{normalize_phone(rec['user_id']) or rec['user_id']}")
                if rec.get("phone"):
                    keys_to_remove.add(f"ph:{normalize_phone(rec['phone']) or rec['phone']}")

    for k in keys_to_remove:
        SAVED_CARTS.pop(k, None)
        disk.pop(k, None)
    _save_json_file(SAVED_CARTS_FILE, disk)
    if keys_to_remove:
        sb_delete("ivr_abandoned_carts", {"cart_key": f"in.({','.join(keys_to_remove)})"})

def save_pending_tzintuk(call_id: str, phone: str, return_type: str, session: dict):
    record = {
        "return_type": return_type,
        "reg_data": dict(session.get("reg_data", {})),
        "reg_return_to": session.get("reg_return_to", "MAIN_MENU"),
        "user": session.get("user"),
        "timestamp": datetime.now().timestamp()
    }
    disk = _load_json_file(PENDING_FILE)
    if call_id:
        PENDING_TZINTUK[f"cid:{call_id}"] = record
        disk[f"cid:{call_id}"] = record
    if phone:
        PENDING_TZINTUK[f"ph:{phone}"] = record
        disk[f"ph:{phone}"] = record
    _save_json_file(PENDING_FILE, disk)

def pop_pending_tzintuk(call_id: str, phone: str) -> Optional[dict]:
    now = datetime.now().timestamp()
    keys = []
    if call_id:
        keys.append(f"cid:{call_id}")
    if phone:
        keys.append(f"ph:{phone}")

    found = None
    for k in keys:
        if k in PENDING_TZINTUK:
            found = PENDING_TZINTUK.pop(k, None)
            break

    disk = _load_json_file(PENDING_FILE)
    if not found:
        for k in keys:
            if k in disk:
                found = disk.get(k)
                break

    for k in keys:
        PENDING_TZINTUK.pop(k, None)
        disk.pop(k, None)
    _save_json_file(PENDING_FILE, disk)

    if found and (now - found.get("timestamp", 0)) <= 600:
        return found
    return None

# -------------------------------------------------------------------
# 1. שמע, תמלול ופילטרים
# -------------------------------------------------------------------
def convert_audio_to_pcm_wav(input_path: str, output_path: str) -> bool:
    try:
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        audio_filters = "highpass=f=200,lowpass=f=3400,afftdn,dynaudnorm"
        cmd = [
            ffmpeg_exe, "-y",
            "-i", input_path,
            "-af", audio_filters,
            "-ar", "16000",
            "-ac", "1",
            "-f", "wav",
            output_path
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return True
    except Exception as e:
        print(f"[FFmpeg ERROR]: {e}", flush=True)
        return False

def download_audio_bytes_from_yemot(my_rec_path: str, token: str = None) -> Optional[bytes]:
    if not my_rec_path or not isinstance(my_rec_path, str):
        return None

    active_token = (token or YEMOT_TOKEN or "").strip()
    raw_path = str(my_rec_path).strip()
    clean_path = raw_path.replace("Digits-", "").replace("val_name-", "").strip()
    if clean_path.startswith("ivr2:"):
        clean_path = clean_path[5:]
    clean_path = "/" + clean_path.lstrip('/')

    possible_paths = [f"ivr2:{clean_path}", f"ivr2:{raw_path}", clean_path, clean_path.lstrip('/')]
    for try_path in list(dict.fromkeys(possible_paths)):
        encoded_path = urllib.parse.quote(try_path, safe=':/')
        audio_url = f"https://www.call2all.co.il/ym/api/DownloadFile?token={active_token}&path={encoded_path}"
        try:
            r = requests.get(audio_url, timeout=12)
            if r.status_code == 200 and len(r.content) >= 100 and not r.content.startswith(b'<') and not r.content.startswith(b'{'):
                return r.content
        except Exception:
            pass
    return None

def transcribe_audio_file_from_yemot(my_rec_path: str, token: str = None) -> str:
    audio_bytes = download_audio_bytes_from_yemot(my_rec_path, token)
    if not audio_bytes:
        return ""

    temp_audio = f"downloaded_{os.getpid()}.file"
    converted_wav = f"converted_{os.getpid()}.wav"
    try:
        with open(temp_audio, "wb") as f:
            f.write(audio_bytes)
        target_wav = converted_wav if convert_audio_to_pcm_wav(temp_audio, converted_wav) else temp_audio
        recognizer = sr.Recognizer()
        with sr.AudioFile(target_wav) as source:
            audio_data = recognizer.record(source)
            try:
                text = recognizer.recognize_google(audio_data, language='he-IL')
                return text.strip() if text else ""
            except Exception:
                return ""
    except Exception:
        return ""
    finally:
        for p in (temp_audio, converted_wav):
            if os.path.exists(p):
                try: os.remove(p)
                except: pass

# -------------------------------------------------------------------
# 2. עזר, ניקוי, אימות קהילה, מאפיינים וטעינה מ-Supabase
# -------------------------------------------------------------------
def clean_input(val: str) -> str:
    if not val:
        return ""
    val = str(val).strip()
    val = val.replace("#", "")
    if val.startswith("Digits-"):
        val = val.replace("Digits-", "")
    return val.strip()

def clean_tts(text: str) -> str:
    if not text:
        return ""
    text = str(text)
    for ch in [".", "-", "="]:
        text = text.replace(ch, " ")
    text = text.replace('"', "").replace("'", "")
    return text.strip()

def format_price(val) -> str:
    try:
        num = float(str(val or "0").replace("₪", "").strip() or "0")
        return str(int(num)) if num.is_integer() else f"{num:.2f}"
    except Exception:
        return clean_tts(str(val))

def normalize_code(val: Any) -> str:
    s = str(val or "").strip()
    if s.endswith(".0"):
        s = s[:-2]
    return "".join(ch for ch in s if ch.isdigit())

def normalize_phone(val: Any) -> str:
    digits = normalize_code(val)
    if digits.startswith("972") and len(digits) >= 11:
        digits = "0" + digits[3:]
    return digits

def parse_product_attributes(raw_opts: Any) -> List[dict]:
    if not raw_opts:
        return []
    attributes = []
    if isinstance(raw_opts, list):
        for item in raw_opts:
            if isinstance(item, dict):
                attr_name = str(item.get("name") or item.get("label") or item.get("title") or "סוג").strip()
                vals = item.get("values") or item.get("choices") or item.get("options") or []
                options = [str(v).strip() for v in vals if str(v).strip()]
            elif isinstance(item, list):
                options = [str(v).strip() for v in item if str(v).strip()]
                attr_name = "מידה" if options and all(o.replace(".", "", 1).isdigit() for o in options) else "סוג"
            elif isinstance(item, str) and item.strip():
                attributes.extend(parse_product_attributes(item))
                continue
            else:
                continue

            if not options:
                continue
            is_numeric = all(opt.isdigit() for opt in options)
            attributes.append({
                "name": attr_name,
                "is_numeric": is_numeric,
                "options": options,
                "min_len": min(len(opt) for opt in options) if is_numeric else 1,
                "max_len": max(len(opt) for opt in options) if is_numeric else 1
            })
        return attributes

    if isinstance(raw_opts, str):
        raw_parts = [p.strip() for p in raw_opts.replace(";", "|").split("|") if p.strip()]
        for part in raw_parts:
            if ":" in part:
                attr_name, options_str = part.split(":", 1)
                attr_name, options_str = attr_name.strip(), options_str.strip()
            else:
                options_str = part.strip()
                attr_name = "מידה" if any(ch.isdigit() for ch in options_str) else "סוג"

            options = []
            if "-" in options_str and "," not in options_str:
                sub = options_str.split("-")
                if len(sub) == 2 and sub[0].strip().isdigit() and sub[1].strip().isdigit():
                    start, end = int(sub[0].strip()), int(sub[1].strip())
                    if start <= end and (end - start) <= 60:
                        options = [str(n) for n in range(start, end + 1)]
            if not options:
                options = [opt.strip() for opt in options_str.split(",") if opt.strip()]
            if not options:
                continue
            is_numeric = all(opt.isdigit() for opt in options)
            attributes.append({
                "name": attr_name,
                "is_numeric": is_numeric,
                "options": options,
                "min_len": min(len(opt) for opt in options) if is_numeric else 1,
                "max_len": max(len(opt) for opt in options) if is_numeric else 1
            })
    return attributes

def get_user_phone(user: dict) -> str:
    return str((user or {}).get("phone") or "").strip()

def get_user_id(user: dict) -> str:
    return get_user_phone(user)

def get_user_name(user: dict) -> str:
    return str((user or {}).get("first_name") or "").strip()

def get_user_city(user: dict) -> str:
    return str((user or {}).get("city") or "").strip()

def get_user_address(user: dict) -> str:
    return str((user or {}).get("address") or "").strip()

def get_user_community(user: dict) -> str:
    return normalize_code((user or {}).get("community_code") or "")

def get_user_password(user: dict) -> str:
    return str((user or {}).get("ivr_password") or "").strip()

def is_user_personal_tzintuk(user: dict) -> bool:
    return bool((user or {}).get("personal_tzintuk") is True)

def find_community_record(code: str) -> Optional[dict]:
    clean_c = normalize_code(code)
    if not clean_c or clean_c in ["0", "000000"]:
        return None
    for raw_c, info in CACHE.get("community_codes", {}).items():
        norm_c = normalize_code(raw_c)
        if norm_c and (norm_c == clean_c or norm_c.zfill(6) == clean_c.zfill(6) or norm_c.lstrip("0") == clean_c.lstrip("0")):
            return info
    return None

def validate_community_code(code: str) -> tuple[bool, str]:
    clean_c = normalize_code(code)
    if not clean_c or clean_c in ["0", "000000"]:
        return False, "קוד ריק"
    if not CACHE.get("community_codes"):
        return False, "לא נטענו קודי קהילה מהמסד"

    info = find_community_record(clean_c)
    if not info:
        return False, "הקוד אינו מוגדר בטבלת קודי קהילה"

    label = info.get("name") or info.get("note") or f"קהילה {clean_c}"
    return True, label

def has_community_discount(user: Optional[dict]) -> bool:
    if not user:
        return False

    u_code = normalize_code(get_user_community(user))
    if u_code and u_code not in ["0", "000000"]:
        valid, _ = validate_community_code(u_code)
        if valid:
            return True

    prof_id = str(user.get("profile_id") or "").strip()
    if prof_id and CACHE.get("community_codes"):
        for raw_c, info in CACHE["community_codes"].items():
            if prof_id in [str(info.get("claimed_by") or ""), str(info.get("issued_by") or "")]:
                user["community_code"] = raw_c
                return True
    return False

def get_product_price_for_user(product: dict, user: Optional[dict]) -> str:
    regular_price = format_price(product.get("price") or "0")
    comm_price = str(product.get("community_price") or "").strip()
    if comm_price.endswith(".0"):
        comm_price = comm_price[:-2]

    user_has_discount = has_community_discount(user)
    selected_price = regular_price

    if user_has_discount:
        u_code = normalize_code(get_user_community(user))
        sku_str = str(product.get("sku") or "").strip()
        sku_int = int(sku_str) if sku_str.isdigit() else sku_str

        discs = CACHE.get("discounts", {})
        candidates = [
            (u_code, sku_str),
            (u_code.lstrip("0"), sku_str),
            (u_code, str(sku_int)),
            (u_code.lstrip("0"), str(sku_int))
        ]
        special = None
        for cand in candidates:
            if cand in discs:
                special = discs[cand]
                break

        if special is not None and float(special) > 0:
            selected_price = format_price(special)
        elif comm_price:
            try:
                if float(comm_price) > 0:
                    selected_price = format_price(comm_price)
            except ValueError:
                pass

    return selected_price

def get_station_fee() -> float:
    return float(CACHE.get("station_fee") or 12.0)

def sync_user_in_cache(user_obj: dict):
    norm_p = normalize_phone(get_user_phone(user_obj))
    if norm_p:
        CACHE["users"][norm_p] = user_obj

def _build_website_user_obj(web_prof: dict, ivr_u: Optional[dict] = None) -> dict:
    full_name = f"{web_prof.get('first_name') or ''} {web_prof.get('last_name') or ''}".strip()
    return {
        "source": "website",
        "profile_id": web_prof.get("id"),
        "phone": normalize_phone(web_prof.get("phone") or (ivr_u or {}).get("phone") or ""),
        "first_name": full_name or (ivr_u or {}).get("first_name") or "",
        "city": str(web_prof.get("city") or (ivr_u or {}).get("city") or "").strip(),
        "address": str(web_prof.get("address") or (ivr_u or {}).get("address") or "").strip(),
        "community_code": normalize_code(web_prof.get("community_code") or (ivr_u or {}).get("community_code") or ""),
        "ivr_password": str((ivr_u or {}).get("ivr_password") or "").strip(),
        "personal_tzintuk": bool((ivr_u or {}).get("personal_tzintuk") is True),
        "is_active": True
    }

def find_any_user_by_phone(phone_val: str) -> Optional[dict]:
    norm_p = normalize_phone(phone_val)
    if not norm_p:
        return None
    ivr_u = CACHE.get("users", {}).get(norm_p)
    web_prof = CACHE.get("website_profiles_by_phone", {}).get(norm_p)
    if web_prof:
        return _build_website_user_obj(web_prof, ivr_u)
    return ivr_u

def _live_fetch_website_profile(norm_p: str) -> Optional[dict]:
    if not norm_p:
        return None
    cached = CACHE.get("website_profiles_by_phone", {}).get(norm_p)
    if cached:
        return cached
    rows = sb_get("profiles", {"or": f"(phone.ilike.*{norm_p[-9:]}*,phone2.ilike.*{norm_p[-9:]}*)", "limit": "10"})
    for p in rows:
        if p.get("blocked") is True:
            continue
        if normalize_phone(p.get("phone")) == norm_p or normalize_phone(p.get("phone2")) == norm_p:
            CACHE["website_profiles_by_phone"][norm_p] = p
            return p
    return None

def _live_fetch_ivr_user(norm_p: str) -> Optional[dict]:
    if not norm_p:
        return None
    cached = CACHE.get("users", {}).get(norm_p)
    if cached:
        return cached
    rows = sb_get("ivr_users", {"phone": f"eq.{norm_p}", "is_active": "eq.true", "limit": "1"})
    if rows:
        u = rows[0]
        u["source"] = "ivr"
        CACHE["users"][norm_p] = u
        return u
    return None

def resolve_caller_session(session: dict, phone: str):
    """
    בדיקה מידית מהירה:
    1. רשום באתר -> כניסה מיידית בתור מחובר.
    2. רשום בטלפון -> יבקש סיסמה בלבד (011).
    3. לא רשום כלל -> רישום מיד על המספר המחייג.
    """
    if session.get("user") and session.get("orders_authenticated"):
        return

    norm_p = normalize_phone(phone)
    if not norm_p or len(norm_p) < 9:
        session["account_type"] = "none"
        return

    web_prof = _live_fetch_website_profile(norm_p)
    ivr_u = _live_fetch_ivr_user(norm_p)

    if web_prof:
        session["user"] = _build_website_user_obj(web_prof, ivr_u)
        session["orders_authenticated"] = True
        session["is_website_user"] = True
        session["account_type"] = "website"
        session["pending_login_user"] = None
        log_step(session.get("call_id", ""), phone, "AUTO_LOGIN", norm_p, f"מזוהה מאתר ({session['user']['first_name']}) -> נכנס אוטומטית")
        return

    if ivr_u:
        session["pending_login_user"] = ivr_u
        session["account_type"] = "ivr"
        return

    session["account_type"] = "none"

def load_data_from_db():
    if not SUPABASE_URL or not SUPABASE_KEY:
        return
    if CACHE.get("is_loading"):
        return
    CACHE["is_loading"] = True
    try:
        # בדיקת דמי ניהול מ-price_list
        try:
            p_rows = sb_get("price_list", {"limit": "50"})
            fee_val = None
            for pr in p_rows:
                p_name = str(pr.get("name") or "").strip()
                p_cat = str(pr.get("category") or "").strip().lower()
                if any(w in p_name for w in ["ניהול", "תחנה", "נקודת מכירה"]) or p_cat in ["fee", "station_fee", "stations"]:
                    val = pr.get("price")
                    if val is not None and float(val) > 0:
                        fee_val = float(val)
                        break
            if fee_val:
                CACHE["station_fee"] = fee_val
        except Exception:
            pass

        # בעלי חשבון באתר (profiles)
        web_by_phone = {}
        for p in sb_get("profiles"):
            if p.get("blocked") is True:
                continue
            for col in ("phone", "phone2"):
                ph = normalize_phone(p.get(col))
                if ph:
                    web_by_phone[ph] = p
        CACHE["website_profiles_by_phone"] = web_by_phone

        # בעלי חשבון טלפוני (ivr_users)
        users_dict = {}
        for u in sb_get("ivr_users"):
            if u.get("is_active") is False:
                continue
            ph = normalize_phone(u.get("phone"))
            if ph:
                u["source"] = "ivr"
                users_dict[ph] = u
        CACHE["users"] = users_dict

        # קודי קהילה
        comm_dict = {}
        for cc in sb_get("community_codes"):
            code_val = normalize_code(cc.get("code"))
            if code_val:
                comm_dict[code_val] = {
                    "code": str(cc.get("code") or "").strip(),
                    "name": str(cc.get("community_name") or "").strip(),
                    "note": str(cc.get("note") or "").strip(),
                    "issued_by": str(cc.get("issued_by") or "").strip(),
                    "claimed_by": str(cc.get("claimed_by") or "").strip()
                }
        CACHE["community_codes"] = comm_dict

        # הנחות מיוחדות (discounts)
        disc_dict = {}
        for d in sb_get("discounts"):
            c_code = normalize_code(d.get("code"))
            p_sku = str(d.get("product_sku") or "").strip()
            sp = d.get("special_price")
            if c_code and p_sku and sp is not None:
                disc_dict[(c_code, p_sku)] = sp
                disc_dict[(c_code.lstrip("0"), p_sku)] = sp
        CACHE["discounts"] = disc_dict

        # קטגוריות
        cats_raw = sb_get("categories", {"order": "sort_order.asc"})
        cats = []
        for c in cats_raw:
            c_key = str(c.get("key") or "").strip()
            c_name = str(c.get("name") or "").strip()
            if c_name:
                cats.append({"category_id": c_key, "category_name": c_name, "sort_order": c.get("sort_order") or 0})
        CACHE["categories"] = cats

        # ערים
        cities_raw = sb_get("cities", {"order": "sort_order.asc"})
        CACHE["cities"] = [{"city_name": str(ct.get("name") or "").strip()} for ct in cities_raw if str(ct.get("name") or "").strip()]

        # מוצרים
        prods = []
        cat_keys_with_products = set()
        for p in sb_get("products", {"order": "sku.asc"}):
            p_sku = str(p.get("sku") or "").strip()
            p_name = str(p.get("name") or "").strip()
            p_price = str(p.get("price") or "0").strip()
            p_comm = "" if p.get("community_price") is None else str(p.get("community_price")).strip()
            raw_details = str(p.get("details") or "").strip()
            p_notes = "" if raw_details in ["-", "—", ""] else raw_details
            p_cat_key = str(p.get("category") or "").strip()

            parsed_attrs = parse_product_attributes(p.get("options"))
            if p_name:
                if p_cat_key:
                    cat_keys_with_products.add(p_cat_key.lower())
                prods.append({
                    "sku": p_sku,
                    "name": p_name,
                    "price": p_price,
                    "community_price": p_comm,
                    "notes": p_notes,
                    "category_key": p_cat_key,
                    "category_name": p_cat_key,
                    "is_out_of_stock": False,
                    "stock_qty": None,
                    "attributes": parsed_attrs
                })
        CACHE["products"] = prods

        if HIDE_EMPTY_CATEGORIES:
            CACHE["categories"] = [c for c in cats if c["category_id"].lower() in cat_keys_with_products]

        # מכירה פעילה
        sales_rows = sb_get("sales", {"order": "created_at.desc"})
        active_sale = next((s for s in sales_rows if not s.get("is_locked")), None) or (sales_rows[0] if sales_rows else None)
        CACHE["active_sale"] = active_sale
        CACHE["active_sale_id"] = active_sale.get("id") if active_sale else None

        # הזמנות
        txs = []
        for t in sb_get("orders", {"order": "created_at.desc"}):
            txs.append({
                "transaction_id": str(t.get("id") or ""),
                "timestamp": str(t.get("created_at") or ""),
                "buyer_id": str(t.get("buyer_id") or ""),
                "phone": str(t.get("phone") or ""),
                "user_name": str(t.get("buyer_name") or ""),
                "items": t.get("items") or [],
                "items_detail": str(t.get("items_desc") or ""),
                "total_amount": str(t.get("total") or "0"),
                "status": str(t.get("status") or ""),
                "method": str(t.get("method") or "")
            })
        CACHE["transactions"] = txs
        CACHE["last_loaded"] = time.time()
        print(f"[CACHE READY] חשבונות טלפון:{len(users_dict)} | אתר:{len(web_by_phone)} | מוצרים:{len(prods)} | דמי ניהול:{CACHE['station_fee']}", flush=True)
    except Exception as e:
        print(f"[Supabase ERROR] {e}", flush=True)
    finally:
        CACHE["is_loading"] = False

@app.on_event("startup")
async def startup_event():
    load_data_from_db()

@app.get("/refresh-cache")
async def refresh_cache():
    load_data_from_db()
    return {
        "status": "success",
        "source": "supabase",
        "station_fee": CACHE["station_fee"],
        "ivr_users_count": len(CACHE["users"]),
        "website_profiles_count": len(CACHE["website_profiles_by_phone"]),
        "community_codes_count": len(CACHE["community_codes"]),
        "categories_count": len(CACHE["categories"]),
        "products_count": len(CACHE["products"]),
        "cities_count": len(CACHE["cities"]),
        "transactions_count": len(CACHE["transactions"])
    }

def log_general_event(call_id: str, phone: str, event_type: str, details: str):
    sb_insert("ivr_logs", {
        "call_id": str(call_id),
        "phone": str(phone),
        "event_type": event_type,
        "details": details
    })

def _find_matching_website_profile(phone: str) -> Optional[dict]:
    norm_p = normalize_phone(phone)
    if not norm_p:
        return None
    return _live_fetch_website_profile(norm_p)

def save_new_user_to_db(user_data: dict):
    phone = normalize_phone(user_data.get("phone") or "")
    matched_profile = _find_matching_website_profile(phone)
    profile_id = matched_profile.get("id") if matched_profile else None
    tz_bool = bool(user_data.get("personal_tzintuk") in [True, "TRUE", "true", "1"])

    row = {
        "phone": phone,
        "first_name": str(user_data.get("first_name") or "").strip(),
        "city": str(user_data.get("city") or "").strip(),
        "address": str(user_data.get("address") or "").strip(),
        "community_code": str(user_data.get("community_code") or "").strip(),
        "ivr_password": str(user_data.get("ivr_password") or "").strip(),
        "personal_tzintuk": tz_bool,
        "profile_id": profile_id,
        "linked_at": datetime.utcnow().isoformat() if profile_id else None,
        "is_active": True,
        "updated_at": datetime.utcnow().isoformat()
    }
    res = sb_insert("ivr_users", row, upsert=True, on_conflict="phone")
    if res and isinstance(res, list) and res:
        saved = res[0]
        saved["source"] = "ivr"
        user_data.update(saved)
        sync_user_in_cache(saved)
    else:
        user_data["profile_id"] = profile_id
        sync_user_in_cache(user_data)

def update_user_in_db(user_data: dict):
    phone = normalize_phone(get_user_phone(user_data))
    if not phone:
        return

    if user_data.get("source") == "website" and user_data.get("profile_id"):
        prof_id = user_data["profile_id"]
        comm_code = get_user_community(user_data) or None
        _, comm_label = validate_community_code(comm_code) if comm_code else (False, "")
        sb_patch("profiles", {"id": f"eq.{prof_id}"}, {
            "first_name": get_user_name(user_data),
            "city": get_user_city(user_data),
            "address": get_user_address(user_data),
            "community_code": comm_code,
            "community_name": comm_label if comm_code else None
        })
        if is_user_personal_tzintuk(user_data) or get_user_password(user_data) or phone in CACHE["users"]:
            sb_insert("ivr_users", {
                "phone": phone,
                "first_name": get_user_name(user_data),
                "city": get_user_city(user_data),
                "address": get_user_address(user_data),
                "community_code": get_user_community(user_data),
                "ivr_password": get_user_password(user_data) or f"{random.randint(100000, 999999)}",
                "personal_tzintuk": is_user_personal_tzintuk(user_data),
                "profile_id": prof_id,
                "linked_at": datetime.utcnow().isoformat(),
                "is_active": True,
                "updated_at": datetime.utcnow().isoformat()
            }, upsert=True, on_conflict="phone")
        return

    matched = _find_matching_website_profile(phone)
    profile_id = user_data.get("profile_id") or (matched.get("id") if matched else None)
    patch_data = {
        "first_name": get_user_name(user_data),
        "city": get_user_city(user_data),
        "address": get_user_address(user_data),
        "community_code": get_user_community(user_data),
        "ivr_password": get_user_password(user_data),
        "personal_tzintuk": is_user_personal_tzintuk(user_data),
        "profile_id": profile_id,
        "updated_at": datetime.utcnow().isoformat()
    }
    sb_patch("ivr_users", {"phone": f"eq.{phone}"}, patch_data)

def log_transaction_to_db(session_data: dict, is_successful: bool = True):
    user = session_data.get("user") or {}
    cart = session_data.get("cart", [])
    fee = get_station_fee()
    total_sum = session_data.get("total_sum_with_fee", sum(item['total'] for item in cart) + fee)
    phone = get_user_phone(user) or normalize_phone(session_data.get("phone", ""))

    buyer_id = user.get("profile_id")
    if not buyer_id:
        matched = _find_matching_website_profile(phone)
        buyer_id = matched.get("id") if matched else None

    buyer_name = get_user_name(user) or "מאזין"
    city = get_user_city(user)
    addr = get_user_address(user)
    
    # תחנה מקבלת אך ורק את עיר/כתובת המשתמש או את אזור/פרטי המכירה (ללא הכיתוב 'הזמנה טלפונית')
    station = f"{city} - {addr}".strip(" -")
    if not station:
        act_sale = CACHE.get("active_sale") or {}
        station = act_sale.get("region") or act_sale.get("name") or "חלוקה מרכזית"

    order_items = []
    desc_parts = []
    for item in cart:
        sku_raw = str(item.get("sku") or "").strip()
        sku_val = int(sku_raw) if sku_raw.isdigit() else sku_raw
        qty = int(item.get("qty") or 1)
        unit_p = round(float(item.get("total") or 0) / qty, 2) if qty > 0 else 0
        if float(unit_p).is_integer():
            unit_p = int(unit_p)
        obj = {"sku": sku_val, "name": item["name"], "qty": qty, "price": unit_p}
        if item.get("opts"):
            obj["opts"] = item["opts"]
        order_items.append(obj)
        desc_parts.append(f"{item['name']} x{qty}")

    desc_parts.append("דמי ניהול נקודת מכירה")

    order_id = session_data.get("active_order_id")
    if not order_id:
        order_id = f"IVR{int(time.time() * 1000)}{random.randint(10, 99)}"
        session_data["active_order_id"] = order_id

    # אופן התשלום מקבל את הסיווג הטלפוני
    order_row = {
        "id": order_id,
        "buyer_id": buyer_id,
        "buyer_name": buyer_name,
        "phone": phone,
        "station": station,
        "items": order_items,
        "items_desc": ", ".join(desc_parts),
        "total": total_sum,
        "method": "אשראי - טלפוני",
        "sale_id": CACHE.get("active_sale_id"),
        "status": "נקלטה במערכת" if is_successful else "ממתין לתשלום",
        "transaction_id": str(session_data.get("call_id") or "")
    }
    sb_insert("orders", order_row, upsert=True, on_conflict="id")

    CACHE["transactions"].insert(0, {
        "transaction_id": order_row["id"],
        "timestamp": datetime.utcnow().isoformat(),
        "buyer_id": str(order_row["buyer_id"] or ""),
        "phone": order_row["phone"],
        "user_name": order_row["buyer_name"],
        "items": order_row["items"],
        "items_detail": order_row["items_desc"],
        "total_amount": str(order_row["total"]),
        "status": order_row["status"],
        "method": order_row["method"]
    })

# -------------------------------------------------------------------
# 3. API לחיבור "יש לי חשבון בטלפון" מתוך האתר
# -------------------------------------------------------------------
@app.post("/api/ivr-account/verify")
async def api_verify_ivr_account(payload: dict = Body(...)):
    phone = normalize_phone(payload.get("phone") or "")
    password = str(payload.get("password") or "").strip()
    if not phone or not password:
        return JSONResponse({"ok": False, "error": "יש להזין טלפון וסיסמה"}, status_code=400)

    rows = sb_get("ivr_users", {"phone": f"eq.{phone}", "is_active": "eq.true"})
    user = next((r for r in rows if str(r.get("ivr_password") or "") == password), None)
    if not user:
        return JSONResponse({"ok": False, "error": "טלפון או סיסמה שגויים"}, status_code=401)

    return {
        "ok": True,
        "already_linked": bool(user.get("profile_id")),
        "user": {
            "phone": user.get("phone"),
            "first_name": user.get("first_name") or "",
            "city": user.get("city") or "",
            "address": user.get("address") or "",
            "community_code": user.get("community_code") or ""
        }
    }

@app.post("/api/ivr-account/link")
async def api_link_ivr_account(payload: dict = Body(...)):
    phone = normalize_phone(payload.get("phone") or "")
    password = str(payload.get("password") or "").strip()
    profile_id = str(payload.get("profile_id") or "").strip()
    if not phone or not password or not profile_id:
        return JSONResponse({"ok": False, "error": "חסרים פרטים לחיבור"}, status_code=400)

    rows = sb_get("ivr_users", {"phone": f"eq.{phone}", "is_active": "eq.true"})
    user = next((r for r in rows if str(r.get("ivr_password") or "") == password), None)
    if not user:
        return JSONResponse({"ok": False, "error": "טלפון או סיסמה שגויים"}, status_code=401)

    sb_patch("ivr_users", {"id": f"eq.{user['id']}"}, {
        "profile_id": profile_id,
        "linked_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat()
    })
    sb_patch("orders", {"phone": f"eq.{phone}", "buyer_id": "is.null"}, {"buyer_id": profile_id})
    load_data_from_db()
    return {"ok": True, "profile_id": profile_id}

# -------------------------------------------------------------------
# 4. צינתוק אישי (/C -> /D) + OTP + גבאי
# -------------------------------------------------------------------
def update_yemot_tzintuk_extensions(list_name: str, base_url: str):
    if not YEMOT_TOKEN or not list_name:
        return False
    return_api_url = f"{base_url.rstrip('/')}/tzintuk-done"
    try:
        requests.post(
            "https://www.call2all.co.il/ym/api/UpdateExtension",
            data={"token": YEMOT_TOKEN, "path": "ivr2:/D", "type": "api", "api_link": return_api_url},
            timeout=5
        )
    except Exception:
        pass

    for target_path in ["ivr2:/C", "ivr2:C"]:
        try:
            res_c = requests.post(
                "https://www.call2all.co.il/ym/api/UpdateExtension",
                data={"token": YEMOT_TOKEN, "path": target_path, "type": "tzintuk", "list_tzintuk": list_name, "tzintuk_end": "/D"},
                timeout=5
            )
            if '"OK"' in res_c.text or '"responseStatus":"OK"' in res_c.text:
                return True
        except Exception:
            pass
    return False

def redirect_to_tzintuk_c(session: dict, call_id: str, phone: str, return_type: str, request: Request) -> Response:
    user = session.get("user")
    tzintuk_list_name = normalize_phone(phone or session.get("reg_data", {}).get("phone", "") or (get_user_phone(user) if user else ""))
    if return_type == "REG":
        session["reg_data"]["tzintuk_list"] = tzintuk_list_name
        session["step"] = "REG_RETURN_FROM_TZINTUK"
    elif return_type == "UPD":
        session["step"] = "UPD_RETURN_FROM_TZINTUK"
    else:
        session["step"] = "GABAI_RETURN_FROM_TZINTUK"

    base_url = get_public_base_url(request)
    update_yemot_tzintuk_extensions(tzintuk_list_name, base_url)
    save_pending_tzintuk(call_id, phone, return_type, session)
    log_step(call_id, phone, session["step"], "", f"מעבר לשלוחה /C (רשימה: {tzintuk_list_name})")
    if USE_AUDIO_FILES:
        return Response(content=f"id_list_message={audio_file('008')}&go_to_folder=/C", media_type="text/plain; charset=utf-8")
    return Response(content="id_list_message=t-הינכם מועברים לרישום לקבלת שיחות אימות והודעות מהמערכת בעת הצורך&go_to_folder=/C", media_type="text/plain; charset=utf-8")

def send_personal_tzintuk_by_list(target_phone: str):
    if not target_phone or not YEMOT_TOKEN:
        return False
    clean_p = normalize_phone(target_phone)
    params = {"token": YEMOT_TOKEN, "phones": f"tzl:{clean_p}", "TzintukTimeOut": "16"}
    if OTP_CALLER_ID:
        params["callerId"] = OTP_CALLER_ID
    try:
        requests.get("https://www.call2all.co.il/ym/api/RunTzintuk", params=params, timeout=8)
        return True
    except Exception:
        return False

@app.api_route("/send-personal-tzintuk", methods=["GET", "POST"])
async def trigger_personal_tzintuk(phone: str, background_tasks: BackgroundTasks):
    clean_phone = normalize_phone(clean_input(phone))
    background_tasks.add_task(send_personal_tzintuk_by_list, clean_phone)
    return {"status": "queued", "list": f"tzl:{clean_phone}"}

def send_otp_tzintuk_call(target_phone: str, otp_code: str):
    if not target_phone or not OTP_YEMOT_TOKEN:
        return
    digits_spaced = " ".join(list(otp_code))
    tts_msg = f"שלום, קוד האימות שלך לאיפוס הסיסמא הוא: {digits_spaced}."
    OTP_PENDING[target_phone] = otp_code

    params = {"token": OTP_YEMOT_TOKEN, "phones": target_phone, "ttsMessage": tts_msg, "repeatFile": "3", "ttsRate": "-2"}
    if OTP_CALLER_ID:
        params["callerId"] = OTP_CALLER_ID
    try:
        requests.get("https://www.call2all.co.il/ym/api/SendTTS", params=params, timeout=8)
    except Exception:
        pass

@app.api_route("/otp-play", methods=["GET", "POST"])
async def otp_play_endpoint(request: Request):
    params = dict(request.query_params)
    phone = params.get("ApiPhone", "").strip()
    code = params.get("code") or OTP_PENDING.get(phone, "")
    if not code:
        return Response(content="go_to_folder=hangup", media_type="text/plain; charset=utf-8")
    if USE_AUDIO_FILES:
        msg_chain = sound_seq(audio_file("050"), yemot_digits(code), audio_file("047"), yemot_digits(code))
        return Response(content=f"id_list_message={msg_chain}&go_to_folder=hangup", media_type="text/plain; charset=utf-8")
    digits_spaced = " ".join(list(code))
    msg = f"קוד האימות שלך הוא {digits_spaced}. " * 3
    return Response(content=f"id_list_message=t-{clean_tts(msg)}&go_to_folder=hangup", media_type="text/plain; charset=utf-8")

def process_gabai_message(rec_path: str, caller_phone: str, user: Optional[dict], token: str):
    audio_bytes = download_audio_bytes_from_yemot(rec_path, token)
    transcription = transcribe_audio_file_from_yemot(rec_path, token) if audio_bytes else ""
    sender_name = get_user_name(user) if user else "מאזין לא רשום"
    sender_phone = get_user_phone(user) if user else caller_phone
    tzintuk_status = "רשום לקבלת צינתוק אישי" if (user and is_user_personal_tzintuk(user)) else "אינו רשום לצינתוק אישי"
    ts = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    transcription_display = transcription if transcription else "לא זוהה מלל בהקלטה. קובץ השמע המקורי מצורף להודעה זו."

    prof_id = (user or {}).get("profile_id")
    if not prof_id:
        matched = _find_matching_website_profile(sender_phone or caller_phone)
        prof_id = matched.get("id") if matched else None

    msg_id = f"msg_ivr_{int(time.time() * 1000)}"
    sb_insert("messages", {
        "id": msg_id,
        "sender_id": prof_id or None,
        "sender_email": sender_phone or caller_phone,
        "sender_name": f"{sender_name} ({sender_phone or caller_phone}) [טלפוני]",
        "subject": "הודעה קולית מהטלפון להנהלה",
        "content": f"{transcription_display}\n\n[נתיב הקלטה בימות: {rec_path}]",
        "msg_date": datetime.now().strftime("%d.%m.%Y"),
        "status": "ממתין למענה",
        "reply": None,
        "user_read": True,
        "admin_read": False,
        "thread": []
    })

    if SMTP_USER and SMTP_PASS and GABAI_EMAIL:
        plain_text = (
            f"שלום רב,\n\nהתקבלה הודעה קולית חדשה עבור הנהלת המערכת.\n\n"
            f"שם הפונה: {sender_name}\nטלפון: {sender_phone}\n"
            f"מועד ההודעה: {ts}\nסטטוס צינתוק אישי: {tzintuk_status}\n"
            f"נתיב בימות: שלוחה 5 ({rec_path})\n\nתמלול ההודעה:\n{transcription_display}\n"
        )
        try:
            msg = EmailMessage()
            msg["Subject"] = f"הודעה קולית לניהול המערכת מאת {sender_name} ({sender_phone})"
            msg["From"] = SMTP_USER
            msg["To"] = GABAI_EMAIL
            msg.set_content(plain_text)
            if audio_bytes:
                filename = os.path.basename(rec_path) or "voice_message.wav"
                msg.add_attachment(audio_bytes, maintype="audio", subtype="wav", filename=filename)
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASS)
                server.send_message(msg)
        except Exception as e:
            print(f"[Gabai Email ERROR] {e}", flush=True)

# -------------------------------------------------------------------
# 5. פונקציות מענה והשמעת קבצי מערכת בימות המשיח
# -------------------------------------------------------------------
def audio_file(file_num: str) -> str:
    return f"f-/{AUDIO_FOLDER}/{file_num}"

def sound_seq(*items: str) -> str:
    return ".".join([x for x in items if x])

def yemot_num(val) -> str:
    s = format_price(val)
    if "." in s:
        whole, frac = s.split(".", 1)
        frac_clean = frac.rstrip("0")
        if not frac_clean:
            return f"n-{whole}"
        return f"n-{whole}.t-נקודה.n-{frac_clean}"
    if s.isdigit():
        return f"n-{s}"
    return f"t-{clean_tts(s)}"

def yemot_amount(val) -> str:
    s = format_price(val)
    if "." in s:
        whole, frac = s.split(".", 1)
        agorot = int(frac.ljust(2, "0")[:2])
        if agorot == 0:
            return f"n-{whole}.m-1907"
        return f"n-{whole}.m-1907.m-1908.n-{agorot}.m-1909"
    if s.isdigit():
        return f"n-{s}.m-1907"
    return f"t-{clean_tts(s)}.m-1907"

def yemot_digits(val: str) -> str:
    s = str(val or "").strip()
    if s.isdigit():
        return f"d-{s}"
    return f"t-{clean_tts(s)}"

def opts_menu(max_d: int = 1, min_d: int = 1, sec: int = 5, allow_star: bool = True) -> str:
    block_star = "no" if allow_star else "yes"
    return f"no,{max_d},{min_d},{sec},No,{block_star},no,,,,,,,no"

def opts_digits_confirm(max_d: int, min_d: int = 1, sec: int = 6, allow_star: bool = True) -> str:
    block_star = "no" if allow_star else "yes"
    return f"no,{max_d},{min_d},{sec},Digits,{block_star},no"

def opts_digits_no_confirm(max_d: int, min_d: int = 1, sec: int = 6, allow_star: bool = True) -> str:
    block_star = "no" if allow_star else "yes"
    return f"no,{max_d},{min_d},{sec},Digits,{block_star},no,,,,,,,no"

def build_sound(text: str, file_num: str = "", prefix_chain: str = "") -> str:
    clean_text = clean_tts(text)
    if USE_AUDIO_FILES and file_num:
        return sound_seq(prefix_chain, audio_file(file_num))
    return sound_seq(prefix_chain, f"t-{clean_text}")

def yemot_read(text: str, var_name: str, options: str = None, file_num: str = "", prefix_chain: str = "") -> Response:
    opts = options or opts_menu()
    sound_str = build_sound(text, file_num, prefix_chain)
    return Response(content=f"read={sound_str}={var_name},{opts}&rate=3&tts_rate=3", media_type="text/plain; charset=utf-8")

def yemot_read_chain(sound_chain: str, var_name: str, options: str = None) -> Response:
    opts = options or opts_menu()
    return Response(content=f"read={sound_chain}={var_name},{opts}&rate=3&tts_rate=3", media_type="text/plain; charset=utf-8")

def yemot_read_record(text: str, var_name: str, record_folder: str = "", file_num: str = "", skip_menu: bool = True, prefix_chain: str = "") -> Response:
    sound_str = build_sound(text, file_num, prefix_chain)
    folder = record_folder if (record_folder and record_folder != "/") else ""
    end_menu = "no" if skip_menu else ""
    return Response(content=f"read={sound_str}={var_name},no,record,{folder},,{end_menu}", media_type="text/plain; charset=utf-8")

def yemot_msg(text: str, file_num: str = "", prefix_chain: str = "", extra_params: str = "") -> Response:
    sound_str = build_sound(text, file_num, prefix_chain)
    suffix = f"&{extra_params}" if extra_params else ""
    return Response(content=f"id_list_message={sound_str}&rate=3&tts_rate=3{suffix}", media_type="text/plain; charset=utf-8")

def yemot_msg_chain(sound_chain: str, extra_params: str = "") -> Response:
    suffix = f"&{extra_params}" if extra_params else ""
    return Response(content=f"id_list_message={sound_chain}&rate=3&tts_rate=3{suffix}", media_type="text/plain; charset=utf-8")

# -------------------------------------------------------------------
# 6. מסכי תפריט ראשי, הזמנות, אזור אישי, הרשמה וקופה
# -------------------------------------------------------------------
WELCOME_TEXT = (
    "שלום וברוכים הבאים למערכת המכירות שעל ידי איגוד עמלי תורה בארץ הקודש. "
    "להודעות ועידכונים הקישו 1, לכניסה למערכת ההזמנות הקישו 2, "
    "לאזור האישי הקישו 3, לרישום לקבלת צינתוקים כשעולה הודעה חדשה הקישו 4, "
    "להשארת הודעה להנהלה הקישו 5"
)

def show_welcome(session: dict, prefix_chain: str = "", return_to_root: bool = False) -> Response:
    session["step"] = "WELCOME"
    if return_to_root:
        if prefix_chain:
            return Response(content=f"id_list_message={prefix_chain}&go_to_folder=/", media_type="text/plain; charset=utf-8")
        return Response(content="go_to_folder=/", media_type="text/plain; charset=utf-8")
    return yemot_read(WELCOME_TEXT, "welcome_choice", opts_menu(1, 1, 5, allow_star=True), "041", prefix_chain=prefix_chain)

def show_cities_menu(session: dict, target_step: str, var_name: str, prefix_chain: str = "") -> Response:
    cities = CACHE["cities"]
    if not cities:
        if target_step == "REG_CITY":
            session["step"] = "REG_ADDRESS"
            return yemot_read_record("אנא הקליטו בקול ברור את הכתובת שלכם שם הרחוב ומספר הבניין ולסיום הקישו סולמית", "reg_address", "", "006", skip_menu=True)
        return show_update_field_step(session, "UPD_ADDR_MENU", prefix_chain="t-לא הוגדרו ערים ברשימה")

    max_d = max(1, len(str(len(cities))))
    session["step"] = target_step

    if USE_AUDIO_FILES:
        parts = [prefix_chain, audio_file("005")]
        for i, ct in enumerate(cities, 1):
            parts.extend([audio_file("013"), f"t-{clean_tts(ct['city_name'])}", audio_file("014"), f"n-{i}"])
        return yemot_read_chain(sound_seq(*parts), var_name, opts_menu(max_d, 1, 6, allow_star=True))

    cities_text = "".join([f"ל{ct['city_name']} הקישו {i}, " for i, ct in enumerate(cities, 1)])
    return yemot_read(f"אנא בחרו את עיר המגורים שלכם. {cities_text} לחזרה לתפריט קודם הקישו כוכבית", var_name, opts_menu(max_d, 1, 6, allow_star=True), prefix_chain=prefix_chain)

def check_abandoned_cart_or_proceed(session: dict) -> Response:
    user = session.get("user", {})
    phone = get_user_phone(user) or session.get("phone", "")
    saved = get_abandoned_cart(user_id=phone, phone=phone)
    if saved and saved.get("cart"):
        session["step"] = "RESTORE_CART_CHOICE"
        msg = "המערכת מזהה כי ישנה עיסקה פעילה במערכת שעדיין לא הושלמה. למעבר להמשך ההזמנה הקישו 1, למחיקת ההזמנה ופתיחת הזמנה חדשה הקישו 2"
        return yemot_read(msg, "restore_cart_choice", opts_menu(1, 1, 5, allow_star=True), "043")
    session["step"] = "MAIN_MENU"
    return show_categories(session)

def show_categories(session: dict, prefix_chain: str = "") -> Response:
    cats = CACHE["categories"]
    if not cats:
        return yemot_msg("מצטערים, אין כרגע קטגוריות זמינות")

    max_d = max(1, len(str(len(cats))))
    session["step"] = "MAIN_MENU"

    if USE_AUDIO_FILES:
        parts = [prefix_chain, audio_file("012")]
        for i, c in enumerate(cats, 1):
            parts.extend([audio_file("013"), f"t-{clean_tts(c['category_name'])}", audio_file("014"), f"n-{i}"])
        parts.append(audio_file("015"))
        return yemot_read_chain(sound_seq(*parts), "cat_choice", opts_menu(max_d, 1, 6, allow_star=True))

    cats_text = "".join([f"ל{c['category_name']} הקישו {i}, " for i, c in enumerate(cats, 1)])
    return yemot_read(f"לתפריט ההזמנות: {cats_text} לבחירת מוצר לפי מקט הקישו 0, למעבר לתשלום הקישו 9, לחזרה לתפריט הראשי הקישו כוכבית", "cat_choice", opts_menu(max_d, 1, 6, allow_star=True), prefix_chain=prefix_chain)

def show_category_products_menu(session: dict, prefix_chain: str = "") -> Response:
    cat_key = str(session.get("selected_cat_key") or "").strip().lower()
    cat_name = str(session.get("selected_cat") or "").strip().lower()

    filtered = [
        p for p in CACHE["products"]
        if str(p.get("category_key", "")).strip().lower() in [cat_key, cat_name]
    ]
    # אם אין מוצרים בקטגוריה – משמיע 096 וחוזר לתפריט
    if not filtered:
        return show_categories(session, prefix_chain=audio_file("096") if USE_AUDIO_FILES else "t-לא נמצאו מוצרים בקטגוריה זו")

    session["filtered_products"] = filtered
    max_d = max(1, len(str(len(filtered))))
    session["step"] = "PRODUCT_LIST_MENU"

    if USE_AUDIO_FILES:
        parts = [prefix_chain]
        for i, p in enumerate(filtered, 1):
            parts.extend([audio_file("016"), f"t-{clean_tts(p['name'])}", audio_file("014"), f"n-{i}"])
        parts.append(audio_file("015"))
        return yemot_read_chain(sound_seq(*parts), "prod_list_choice", opts_menu(max_d, 1, 6, allow_star=True))

    prods_text = "".join([f"ל{p['name']} הקישו {i}, " for i, p in enumerate(filtered, 1)])
    return yemot_read(f"{prods_text} לבחירת מוצר לפי מקט הקישו 0, למעבר לתשלום הקישו 9, לחזרה לתפריט הקודם הקישו כוכבית", "prod_list_choice", opts_menu(max_d, 1, 6, allow_star=True), prefix_chain=prefix_chain)

def play_current_product(session: dict, prefix_chain: str = "") -> Response:
    products = session.get("filtered_products", [])
    if not products:
        return show_categories(session, prefix_chain=audio_file("096") if USE_AUDIO_FILES else "t-לא נמצאו מוצרים בקטגוריה זו")

    idx = session.get("product_index", 0) % len(products)
    session["product_index"] = idx
    p = products[idx]

    p_name = clean_tts(p["name"])
    p_sku = str(p.get("sku") or "").strip()
    reg_price_str = format_price(p.get("price") or "0")

    user = session.get("user")
    effective_price = get_product_price_for_user(p, user)
    show_discount = (float(effective_price) < float(reg_price_str)) if (effective_price and reg_price_str) else False

    p_notes = clean_tts(p.get("notes", ""))
    session["step"] = "PRODUCT_LOOP"
    options = "no,3,1,6,No,no,no,,,1,Ok,NEXT,,no"

    if USE_AUDIO_FILES:
        parts = [prefix_chain, audio_file("017"), f"t-{p_name}", audio_file("018"), yemot_digits(p_sku)]
        parts.extend([audio_file("019"), yemot_amount(reg_price_str)])
        if show_discount:
            parts.extend([audio_file("059"), yemot_amount(effective_price)])
        if p_notes:
            parts.extend([audio_file("060"), f"t-{p_notes}"])
        parts.append(audio_file("061"))
        return Response(content=f"read={sound_seq(*parts)}=product_choice,{options}&rate=3&tts_rate=3", media_type="text/plain; charset=utf-8")

    notes_str = f" הערה: {p_notes}," if p_notes else ""
    price_phrase = f"מחיר {reg_price_str} שקלים, הנחה לחברי הקהילה {effective_price} שקלים" if show_discount else f"מחיר המוצר {reg_price_str} שקלים"
    msg = f"מוצר {p_name}, מקט {clean_tts(p_sku)}, {price_phrase},{notes_str} להוספה לסל הקישו את כמות היחידות להזמנה וסולמית לסיום, למוצר הבא הקישו סולמית בלבד, לחזרה הקישו כוכבית"
    return Response(content=f"read={sound_seq(prefix_chain, f't-{msg}')}=product_choice,{options}&rate=3&tts_rate=3", media_type="text/plain; charset=utf-8")

def ask_product_attribute(session: dict, prefix_chain: str = "") -> Response:
    products = session.get("filtered_products", [])
    p = products[session.get("product_index", 0)]
    attrs = p.get("attributes", [])
    idx = session.get("attr_index", 0)

    if idx >= len(attrs):
        return add_product_to_cart_final(session)

    attr = attrs[idx]
    attr_name = clean_tts(attr["name"])
    session["step"] = "ATTR_INPUT"

    if attr["is_numeric"]:
        msg = f"אנא הקישו את ה{attr_name} הרצויה ולאחר מכן הקישו סולמית, לחזרה הקישו כוכבית וסולמית"
        opts = opts_digits_no_confirm(max_d=max(attr["max_len"], 3), min_d=1, allow_star=True)
        return yemot_read(msg, "attr_input", opts, prefix_chain=prefix_chain)
    else:
        menu_text = "".join([f"ל{opt} הקישו {i}, " for i, opt in enumerate(attr["options"], 1)])
        msg = f"אנא בחרו {attr_name}: {menu_text} לחזרה הקישו כוכבית"
        max_d = max(1, len(str(len(attr["options"]))))
        return yemot_read(msg, "attr_input", opts_menu(max_d, 1, 6, allow_star=True), prefix_chain=prefix_chain)

def add_product_to_cart_final(session: dict) -> Response:
    products = session.get("filtered_products", [])
    p = products[session.get("product_index", 0)]
    qty = session.get("pending_qty", 1)
    effective_price = get_product_price_for_user(p, session.get("user"))
    item_total = qty * float(effective_price)

    selected_attrs = session.get("selected_attrs", {})
    opts_list = list(selected_attrs.values()) if selected_attrs else []
    full_display_name = f"{p['name']} — {' · '.join(opts_list)}" if opts_list else p["name"]

    cart_item = {"sku": p["sku"], "name": full_display_name, "qty": qty, "total": item_total}
    if opts_list:
        cart_item["opts"] = opts_list
    session["cart"].append(cart_item)

    user = session.get("user") or {}
    phone = get_user_phone(user) or session.get("phone", "")
    save_abandoned_cart(phone, session.get("phone", ""), session["cart"], user if user else None)

    log_step(session.get("call_id", ""), session.get("phone", ""), "ADD_TO_CART", str(qty), f"נוסף לסל: {full_display_name} x{qty} (סה\"כ: {format_price(item_total)})")

    session["step"] = "AFTER_ADD_MENU"
    if USE_AUDIO_FILES:
        chain = sound_seq(audio_file("062"), yemot_num(qty), audio_file("063"), yemot_num(item_total), audio_file("064"))
        return yemot_read_chain(chain, "after_add_choice", opts_menu(1, 1, 5))

    msg = f"נבחרו {qty} מוצרים, סהכ לתשלום {format_price(item_total)} שקלים. למוצר הבא הקישו 1, לחזרה לתפריט הקישו 2, למעבר לתשלום הקישו 9"
    return yemot_read(msg, "after_add_choice", opts_menu(1, 1, 5))

def initiate_checkout(session: dict, prefix_chain: str = "") -> Response:
    cart = session.get("cart", [])
    if not cart:
        return show_categories(session, prefix_chain=audio_file("119") if USE_AUDIO_FILES else "t-סל הקניות שלך ריק")

    fee = get_station_fee()
    cart_sum = sum(float(item["total"]) for item in cart)
    total_with_fee = cart_sum + fee
    total_str = format_price(total_with_fee)
    fee_str = format_price(fee)
    session["total_sum_with_fee"] = int(total_with_fee) if float(total_with_fee).is_integer() else round(total_with_fee, 2)
    session["step"] = "CONFIRM_CHECKOUT_FEE"

    if USE_AUDIO_FILES:
        fee_part = audio_file("026") if fee == 10.0 else f"t-על כל הזמנה תחויבו בנוסף לתשלום הכולל סך של {fee_str} שקלים דמי ניהול תחנה"
        chain = sound_seq(prefix_chain, fee_part, audio_file("027"), yemot_amount(total_str), audio_file("025"))
        return yemot_read_chain(chain, "checkout_confirm_choice", opts_menu(1, 1, 6, allow_star=True))

    chain = f"t-על כל הזמנה תחויבו בנוסף לתשלום הכולל סך של {fee_str} שקלים דמי ניהול תחנה הסכום לתשלום הינו.n-{total_str}.t-שקלים לאישור הקישו 1 לביטול הקישו 2"
    return yemot_read_chain(sound_seq(prefix_chain, chain), "checkout_confirm_choice", opts_menu(1, 1, 6, allow_star=True))

def finish_checkout(session: dict, background_tasks: BackgroundTasks) -> Response:
    cart = session.get("cart", [])
    call_id = session.get("call_id")
    phone = session.get("phone", "")
    if not cart:
        return yemot_msg("סל הקניות שלך ריק, תודה ולהתראות", "098")

    fee = get_station_fee()
    cart_sum = sum(float(item["total"]) for item in cart)
    total_sum = session.get("total_sum_with_fee") or (cart_sum + fee)
    total_str = format_price(total_sum)

    # שמירת הזמנה במצב ממתין לתשלום (status='ממתין לתשלום')
    log_transaction_to_db(session, is_successful=True)
    log_step(call_id, phone, "CHECKOUT_REDIRECT", "1", f"העברה לסליקת אשראי בנדרים פלוס על סך {total_str} ש\"ח")

    part1 = audio_file("028") if USE_AUDIO_FILES else "t-הינכם מועברים לתשלום"
    credit_card_cmd = f"credit_card={CREDIT_CARD_PROVIDER},{total_str},{CREDIT_CARD_MAX_PAYMENTS},{CREDIT_CARD_CURRENCY},,,,{CREDIT_CARD_REGISTER_NO}"
    return Response(content=f"id_list_message={part1}&{credit_card_cmd}", media_type="text/plain; charset=utf-8")

def show_personal_area_menu(session: dict, prefix_chain: str = "") -> Response:
    session["step"] = "PERSONAL_AREA_MENU"
    msg = (
        "איזור אישי. לעידכון הפרטים שלכם הקישו 1, להיסטוריית העיסקאות האחרונות הקישו 2, "
        "לשמיעת ההודעות שהושארו מההנהלה הקישו 3, לרישום ראשוני הקישו 4, לחזרה לתפריט הראשי הקישו כוכבית"
    )
    return yemot_read(msg, "personal_choice", opts_menu(1, 1, 5, allow_star=True), "029", prefix_chain=prefix_chain)

def show_update_field_step(session: dict, field_step: str, prefix_chain: str = "") -> Response:
    user = session.get("user") or {}
    session["step"] = field_step

    if field_step == "UPD_NAME_MENU":
        val = clean_tts(get_user_name(user))
        if USE_AUDIO_FILES:
            return yemot_read_chain(sound_seq(prefix_chain, audio_file("067"), f"t-{val}" if val else audio_file("117"), audio_file("073")), "upd_name_choice", opts_menu())
        return yemot_read(f"שם: {val or 'לא עודכן'}. לעדכון הקישו 1, להמשך הקישו 2, לחזרה הקישו כוכבית", "upd_name_choice", opts_menu(), prefix_chain=prefix_chain)

    if field_step == "UPD_CITY_MENU":
        val = clean_tts(get_user_city(user))
        if USE_AUDIO_FILES:
            return yemot_read_chain(sound_seq(prefix_chain, audio_file("068"), f"t-{val}" if val else audio_file("117"), audio_file("073")), "upd_city_choice", opts_menu())
        return yemot_read(f"עיר: {val or 'לא עודכנה'}. לעדכון הקישו 1, להמשך הקישו 2, לחזרה הקישו כוכבית", "upd_city_choice", opts_menu(), prefix_chain=prefix_chain)

    if field_step == "UPD_ADDR_MENU":
        val = clean_tts(get_user_address(user))
        if USE_AUDIO_FILES:
            return yemot_read_chain(sound_seq(prefix_chain, audio_file("069"), f"t-{val}" if val else audio_file("117"), audio_file("073")), "upd_addr_choice", opts_menu())
        return yemot_read(f"כתובת: {val or 'לא עודכנה'}. לעדכון הקישו 1, להמשך הקישו 2, לחזרה הקישו כוכבית", "upd_addr_choice", opts_menu(), prefix_chain=prefix_chain)

    if field_step == "UPD_PHONE_MENU":
        val = clean_tts(get_user_phone(user))
        if USE_AUDIO_FILES:
            return yemot_read_chain(sound_seq(prefix_chain, audio_file("070"), yemot_digits(val) if val else audio_file("117"), audio_file("073")), "upd_phone_choice", opts_menu())
        return yemot_read(f"טלפון: {val or 'לא עודכן'}. לעדכון הקישו 1, להמשך הקישו 2, לחזרה הקישו כוכבית", "upd_phone_choice", opts_menu(), prefix_chain=prefix_chain)

    if field_step == "UPD_COMMUNITY_MENU":
        comm_code = get_user_community(user)
        valid, comm_name = validate_community_code(comm_code)
        if USE_AUDIO_FILES:
            val_tok = sound_seq(yemot_digits(comm_code), f"t-{clean_tts(comm_name)}") if valid else audio_file("117")
            return yemot_read_chain(sound_seq(prefix_chain, audio_file("071"), val_tok, audio_file("073")), "upd_comm_choice", opts_menu())
        val_desc = f"{comm_code} ({comm_name})" if valid else "לא עודכן"
        return yemot_read(f"קוד קהילה: {val_desc}. לעדכון הקישו 1, להמשך הקישו 2, לחזרה הקישו כוכבית", "upd_comm_choice", opts_menu(), prefix_chain=prefix_chain)

    if field_step == "UPD_PASS_MENU":
        val = clean_tts(get_user_password(user))
        if USE_AUDIO_FILES:
            return yemot_read_chain(sound_seq(prefix_chain, audio_file("072"), yemot_digits(val) if val else audio_file("118"), audio_file("073")), "upd_pass_choice", opts_menu())
        return yemot_read(f"סיסמא: {val or 'לא הוגדרה'}. לעדכון הקישו 1, להמשך הקישו 2, לחזרה הקישו כוכבית", "upd_pass_choice", opts_menu(), prefix_chain=prefix_chain)

    if field_step == "UPD_TZINTUK_MENU":
        reg = is_user_personal_tzintuk(user)
        if USE_AUDIO_FILES:
            status_tok = audio_file("115") if reg else audio_file("114")
            return yemot_read_chain(sound_seq(prefix_chain, "t-סטטוס קבלת צינתוק אישי", status_tok, audio_file("116")), "upd_tzintuk_choice", opts_menu())
        status = "רשום" if reg else "אינך רשום"
        return yemot_read(f"סטטוס קבלת צינתוק אישי: {status}. לרישום לקבלת צינתוק אישי הקישו 1, לסיום וחזרה לאזור האישי הקישו 2, לחזרה הקישו כוכבית", "upd_tzintuk_choice", opts_menu(), prefix_chain=prefix_chain)

    return show_personal_area_menu(session)

def parse_tx_datetime(ts: str) -> tuple[str, str]:
    s = str(ts or "").strip()
    if not s:
        return "", ""
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.strftime("%d/%m/%Y"), dt.strftime("%H:%M")
    except Exception:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.strftime("%d/%m/%Y"), dt.strftime("%H:%M")
        except ValueError:
            pass
    parts = s.split()
    return (clean_tts(parts[0]) if len(parts) >= 1 else ""), (clean_tts(parts[1][:5]) if len(parts) >= 2 else "")

def build_tx_items_audio_chain(tx: dict) -> List[str]:
    parts_audio = [audio_file("035")]
    json_items = tx.get("items")
    if isinstance(json_items, list) and json_items:
        for item in json_items:
            if not isinstance(item, dict):
                continue
            item_name = clean_tts(item.get("name") or "")
            sku = str(item.get("sku") or "").strip()
            qty = int(item.get("qty") or 1)
            unit_price = format_price(item.get("price") or 0)
            parts_audio.extend([audio_file("017"), f"t-{item_name}"])
            if sku:
                parts_audio.extend([audio_file("018"), yemot_digits(sku)])
            parts_audio.extend([audio_file("019"), yemot_amount(unit_price), audio_file("036"), f"n-{qty}", audio_file("037")])
        parts_audio.append(audio_file("038"))
        return parts_audio

    items_detail = tx.get("items_detail", "")
    raw_items = [x.strip() for x in str(items_detail or "").split(";") if x.strip()]
    for raw in raw_items:
        parts_audio.extend([audio_file("017"), f"t-{clean_tts(raw)}"])
    parts_audio.append(audio_file("038"))
    return parts_audio

def show_tx_history_list(session: dict, prefix_chain: str = "") -> Response:
    user = session.get("user") or {}
    prof_uuid = str(user.get("profile_id") or "").strip()
    user_phone = get_user_phone(user)
    norm_uph = normalize_phone(user_phone)

    user_txs = [
        t for t in CACHE["transactions"]
        if (prof_uuid and str(t.get("buyer_id") or "") == prof_uuid)
        or (norm_uph and normalize_phone(t.get("phone", "")) == norm_uph)
    ]

    last_10 = user_txs[:10]
    if not last_10:
        return show_personal_area_menu(session, prefix_chain=audio_file("103") if USE_AUDIO_FILES else "t-לא נמצאו עסקאות קודמות במערכת")

    session["tx_list"] = last_10
    session["tx_index"] = 0
    return show_tx_history_item(session, prefix_chain=prefix_chain)

def show_tx_history_item(session: dict, prefix_chain: str = "") -> Response:
    tx_list = session.get("tx_list", [])
    if not tx_list:
        return show_personal_area_menu(session, prefix_chain=audio_file("103") if USE_AUDIO_FILES else "t-לא נמצאו עסקאות קודמות במערכת")

    idx = session.get("tx_index", 0)
    if idx >= len(tx_list):
        return show_personal_area_menu(session, prefix_chain=audio_file("104") if USE_AUDIO_FILES else "t-הגעת לסוף רשימת העסקאות")

    tx = tx_list[idx]
    amt = format_price(tx.get("total_amount", "0"))
    date_str, time_str = parse_tx_datetime(tx.get("timestamp", ""))
    session["step"] = "TX_HISTORY_ITEM"

    if USE_AUDIO_FILES:
        parts = [prefix_chain, audio_file("030"), f"n-{idx + 1}"]
        if date_str:
            parts.extend([audio_file("031"), f"t-{clean_tts(date_str)}"])
        if time_str:
            parts.extend([audio_file("032"), f"t-{clean_tts(time_str)}"])
        parts.extend([audio_file("033"), yemot_amount(amt), audio_file("034")])
        return yemot_read_chain(sound_seq(*parts), "tx_item_choice", opts_menu(1, 1, 5, allow_star=True))

    txt = f"עסקה מספר {idx + 1}, מתאריך {clean_tts(date_str)} בשעה {clean_tts(time_str)}. בעסקה זו חויבת בסכום בסך {amt} שקלים. לשמיעת פירוט העסקה הקישו 1, לעסקה הבאה הקישו 2, ליציאה הקישו 3"
    return yemot_read(txt, "tx_item_choice", opts_menu(1, 1, 5, allow_star=True), prefix_chain=prefix_chain)

def show_tx_history_detail(session: dict) -> Response:
    tx_list = session.get("tx_list", [])
    idx = session.get("tx_index", 0)
    if not tx_list or idx >= len(tx_list):
        return show_personal_area_menu(session)

    tx = tx_list[idx]
    session["step"] = "TX_HISTORY_ITEM"

    if USE_AUDIO_FILES:
        parts = build_tx_items_audio_chain(tx)
        parts.append(audio_file("034"))
        return yemot_read_chain(sound_seq(*parts), "tx_item_choice", opts_menu(1, 1, 5, allow_star=True))

    detail_msg = f"פירוט המוצרים בעסקה: {clean_tts(tx.get('items_detail', ''))}. סוף עסקה. לשמיעת פירוט העסקה הקישו 1, לעסקה הבאה הקישו 2, ליציאה הקישו 3"
    return yemot_read(detail_msg, "tx_item_choice", opts_menu(1, 1, 5, allow_star=True))

def start_registration_on_caller(session: dict, caller_phone: str, return_to: str = "MAIN_MENU") -> Response:
    session["reg_data"] = {}
    session["reg_return_to"] = return_to
    norm_p = normalize_phone(caller_phone)

    if norm_p and norm_p.isdigit() and len(norm_p) >= 9:
        session["reg_data"]["phone"] = norm_p
        session["step"] = "REG_NAME"
        notice = "t-אינכם רשומים במערכת החשבון החדש יירשם על מספר הטלפון שממנו הינכם מחייגים"
        log_step(session.get("call_id", ""), caller_phone, "REG_AUTO_PHONE", norm_p, "רישום מיד על המספר המחייג")
        return yemot_read_record("אנא הקליטו את שמכם המלא ולסיום הקישו סולמית", "reg_name", "", "004", skip_menu=True, prefix_chain=notice)

    session["step"] = "REG_PHONE"
    return yemot_read("אנא הקישו את מספר הטלפון שלכם ולסיום הקישו סולמית", "reg_phone", opts_digits_confirm(10, 1, 6, allow_star=True), "003", prefix_chain=audio_file("091") if USE_AUDIO_FILES else "t-המספר ממנו אתם מחייגים אינו מזוהה")

def authenticate_or_register_caller(session: dict, phone: str, target: str, background_tasks: BackgroundTasks) -> Response:
    session["auth_target"] = target
    resolve_caller_session(session, phone)

    # 1. רשום באתר -> מחובר אוטומטית מיד!
    if session.get("orders_authenticated") and session.get("user"):
        if target == "PERSONAL_UPDATE":
            return show_update_field_step(session, "UPD_NAME_MENU")
        if target == "TX_HISTORY":
            return show_tx_history_list(session)
        return check_abandoned_cart_or_proceed(session)

    # 2. רשום בטלפון -> סיסמה בלבד (011)
    ivr_u = session.get("pending_login_user")
    if ivr_u:
        saved_pass = get_user_password(ivr_u)
        if not saved_pass:
            session["step"] = "FORGOT_NEW_PASS"
            return yemot_read("טרם הוגדרה סיסמא לחשבונך. אנא בחרו סיסמא חדשה בת 6 עד 10 ספרות ולאחר מכן הקישו סולמית, לחזרה הקישו כוכבית וסולמית", "forgot_new_pass", opts_digits_confirm(10, 1, 6, allow_star=True), "048")
        session["step"] = "LOGIN_PASS"
        return yemot_read("אנא הקישו את הקוד שלכם ולסיום הקישו סולמית. באם שכחתם את הסיסמא הקישו כוכבית וסולמית", "login_pass", opts_digits_confirm(10, 1, 6, allow_star=True), "011")

    # 3. לא רשום -> רישום מיד על המספר המחייג
    reg_ret = "PERSONAL_AREA_MENU" if target in ["PERSONAL_UPDATE", "TX_HISTORY"] else "MAIN_MENU"
    return start_registration_on_caller(session, phone, return_to=reg_ret)

def start_forgot_password(session: dict, background_tasks: BackgroundTasks) -> Response:
    user = session.get("pending_login_user") or session.get("user")
    if not user:
        session["step"] = "LOGIN_PHONE"
        err_pref = audio_file("085") if USE_AUDIO_FILES else "t-לא זוהה חשבון"
        return yemot_read("אנא הקישו את מספר הטלפון שלכם ולסיום הקישו סולמית", "login_phone", opts_digits_confirm(10, 1, 6, allow_star=True), "003", prefix_chain=err_pref)

    target_phone = get_user_phone(user) or session.get("phone", "")
    otp_code = f"{random.randint(100000, 999999)}"
    session["forgot_otp"] = otp_code
    session["step"] = "FORGOT_OTP_INPUT"

    background_tasks.add_task(send_otp_tzintuk_call, target_phone, otp_code)
    background_tasks.add_task(log_general_event, session.get("call_id", ""), session.get("phone", ""), "שכחתי סיסמא", f"נשלח קוד OTP ל-{target_phone}")

    return yemot_read("שיחת קוד אימות נשלחה כעת למספר הטלפון הרשום בחשבונך. לאחר קבלת הקוד בן 6 הספרות הקישו אותו כאן.", "forgot_otp_input", opts_menu(6, 1, 10, allow_star=True), "049")

# -------------------------------------------------------------------
# 7. נתיבי ה-Webhook (שלוחה ראשית / ושלוחה /D לחזרה מצינתוק)
# -------------------------------------------------------------------
@app.api_route("/tzintuk-done", methods=["GET", "POST", "HEAD"])
async def tzintuk_done_handler(request: Request, background_tasks: BackgroundTasks):
    return await handle_ivr_request(request, background_tasks, from_tzintuk_endpoint=True)

@app.api_route("/", methods=["GET", "POST", "HEAD"])
async def ivr_handler(request: Request, background_tasks: BackgroundTasks):
    return await handle_ivr_request(request, background_tasks, from_tzintuk_endpoint=False)

async def handle_ivr_request(request: Request, background_tasks: BackgroundTasks, from_tzintuk_endpoint: bool = False):
    if request.method == "HEAD":
        return Response(content="OK", media_type="text/plain")

    call_id = "default_session"
    try:
        params = dict(request.query_params)
        if request.method == "POST":
            form_data = await request.form()
            params.update(dict(form_data))

        call_id = params.get("ApiCallId") or params.get("phone") or "default_session"
        phone = params.get("ApiPhone", "").strip()
        token = params.get("token") or YEMOT_TOKEN
        api_ext = params.get("ApiExtension", "").strip()

        # ניתוק שיחה
        if params.get("hangup") == "yes":
            ext_hangup = params.get("ApiHangupExtension", "")
            sess = SESSIONS.get(call_id)
            if sess and sess.get("cart") and not sess.get("checkout_completed") and not sess.get("incomplete_logged"):
                sess["incomplete_logged"] = True
                u = sess.get("user") or {}
                uid = get_user_phone(u) or phone
                save_abandoned_cart(uid, phone, sess["cart"], u if u else None)
                background_tasks.add_task(log_general_event, call_id, phone, "ניתוק באמצע הזמנה", f"סל נשמר בהמתנה בשלוחה {ext_hangup}")
                log_step(call_id, phone, "HANGUP", "", f"ניתוק באמצע הזמנה (שלוחה {ext_hangup}) -> סל נשמר")
            else:
                log_step(call_id, phone, "HANGUP", "", f"השיחה נותקה בשלוחה {ext_hangup}")
            return Response(content="ok", media_type="text/plain; charset=utf-8")

        if call_id not in SESSIONS:
            SESSIONS[call_id] = {
                "step": "WELCOME",
                "user": None,
                "orders_authenticated": False,
                "is_website_user": False,
                "account_type": "none",
                "entry_cart_handled": False,
                "checkout_completed": False,
                "incomplete_logged": False,
                "pending_login_user": None,
                "active_order_id": None,
                "cart": [],
                "selected_cat": None,
                "selected_cat_key": None,
                "filtered_products": [],
                "product_index": 0,
                "pending_qty": 1,
                "attr_index": 0,
                "selected_attrs": {},
                "tx_list": [],
                "tx_index": 0,
                "call_id": call_id,
                "phone": phone,
                "reg_data": {},
                "reg_return_to": "MAIN_MENU",
                "auth_target": "MAIN_MENU"
            }
            log_step(call_id, phone, "NEW_CALL", "", "פתיחת שיחה חדשה")
            background_tasks.add_task(log_general_event, call_id, phone, "כניסה לשיחה", "התחלת שיחה חדשה")
            if time.time() - CACHE.get("last_loaded", 0.0) > 120 and not CACHE.get("is_loading"):
                background_tasks.add_task(load_data_from_db)

        session = SESSIONS[call_id]
        resolve_caller_session(session, phone)
        step = session["step"]

        # ---------------------------------------------------------
        # בדיקת חזרה מסליקת אשראי (הצלחה או שגיאה)
        # ---------------------------------------------------------
        cc_status = params.get("credit_card_status") or params.get("credit_card_success")
        if cc_status is not None:
            status_clean = str(cc_status).strip().upper()
            if status_clean in ["OK", "1", "TRUE", "SUCCESS"]:
                log_step(call_id, phone, "CREDIT_CARD_RETURN", status_clean, "הסליקה אושרה בהצלחה!")
                session["checkout_completed"] = True
                u = session.get("user") or {}
                uid = get_user_phone(u) or phone
                delete_abandoned_cart(user_id=uid, phone=phone)
                # עדכון סטטוס סופי של ההזמנה ב-orders ל'נקלטה במערכת'
                log_transaction_to_db(session, is_successful=True)
                return yemot_msg("תשלומכם נקלט בהצלחה במערכת, תודה ולהתראות!", extra_params="go_to_folder=hangup")
            else:
                # שגיאה / סירוב באשראי -> לא מוציא מההזמנה! מחזיר מיד לתשלום כשהסל מלא
                err_code = params.get("credit_card_error") or params.get("credit_card_message") or "סירוב"
                log_step(call_id, phone, "CREDIT_CARD_ERROR", str(err_code), "הסליקה נכשלה/סורבה -> חוזר לתשלום בלי לאבד את הסל")
                return initiate_checkout(session, prefix_chain="t-התשלום לא אושר או שחלה שגיאה בפרטי הכרטיס אנא נסו שוב")

        non_api_params = {k: v for k, v in params.items() if not k.startswith("Api")}
        print(f"[REQ ext={api_ext or '/'} ep={'D' if from_tzintuk_endpoint else '/'}] שיחה:{str(call_id)[-6:]} | טל:{phone} | סוג={session.get('account_type')} | שלב={step} | פרמטרים={non_api_params}", flush=True)

        # שחזור וחזרה משלוחה /C -> /D
        is_awaiting_c = step in ["REG_RETURN_FROM_TZINTUK", "UPD_RETURN_FROM_TZINTUK", "GABAI_RETURN_FROM_TZINTUK"]
        if is_awaiting_c or (from_tzintuk_endpoint and "reg_password" not in params and "reg_end_choice" not in params and step in ["WELCOME", "REG_RETURN_FROM_TZINTUK", "UPD_RETURN_FROM_TZINTUK", "GABAI_RETURN_FROM_TZINTUK"]):
            pending_c = pop_pending_tzintuk(call_id, phone)
            rtype = (pending_c or {}).get("return_type")
            if not rtype:
                if step == "UPD_RETURN_FROM_TZINTUK":
                    rtype = "UPD"
                elif step == "GABAI_RETURN_FROM_TZINTUK":
                    rtype = "GABAI"
                else:
                    rtype = "REG"

            if rtype == "REG":
                if pending_c:
                    session["reg_data"] = pending_c.get("reg_data", {})
                    session["reg_return_to"] = pending_c.get("reg_return_to", "MAIN_MENU")
                session["reg_data"]["personal_tzintuk"] = "TRUE"
                session["step"] = "REG_PASSWORD"
                return yemot_read("אנא הקישו קוד בן 6 ספרות. קוד זה יהיה קוד הגישה לחשבון שלכם במערכת", "reg_password", opts_digits_confirm(6, 1, 6, allow_star=True), "009")

            if rtype == "UPD":
                if pending_c and pending_c.get("user"):
                    session["user"] = pending_c["user"]
                return show_personal_area_menu(session, prefix_chain=audio_file("113") if USE_AUDIO_FILES else "t-נרשמתם בהצלחה לקבלת צינתוקים")

            if rtype == "GABAI":
                if pending_c and pending_c.get("user"):
                    session["user"] = pending_c["user"]
                session["step"] = "GABAI_RECORD_MSG"
                return yemot_read_record("לאחר הצליל אנא השאירו את ההודעה להנהלה בקול ברור.", "gabai_msg", "/5", "039", skip_menu=False, prefix_chain=audio_file("081") if USE_AUDIO_FILES else "t-נרשמתם לצינתוק אישי")

        raw_user_input = ""
        expected_keys = STEP_PARAM_MAP.get(step, [])
        for key in expected_keys:
            if params.get(key) is not None and str(params.get(key)).strip() != "":
                raw_user_input = str(params.get(key)).strip()
                break

        if not raw_user_input and step != "WELCOME":
            for k, v in params.items():
                if not k.startswith("Api") and v is not None and str(v).strip() != "":
                    raw_user_input = str(v).strip()
                    break

        user_input = clean_input(raw_user_input)
        is_back = (user_input == "*")
        err_wrong_key = audio_file("082") if USE_AUDIO_FILES else "t-הקשה שגויה"

        # ---------------------------------------------------------
        # בדיקת עסקה פעילה בכניסה לשיחה
        # ---------------------------------------------------------
        if step == "ENTRY_ABANDONED_CART_CHOICE":
            known_user = session.get("user") or find_any_user_by_phone(phone) or {}
            saved = get_abandoned_cart(user_id=get_user_phone(known_user), phone=phone)

            if user_input == "1":
                session["entry_cart_handled"] = True
                if saved and saved.get("cart"):
                    session["cart"] = list(saved["cart"])
                    if not session.get("user") and (saved.get("user") or known_user):
                        session["user"] = saved.get("user") or known_user
                    if session.get("user"):
                        session["orders_authenticated"] = True
                    cart_sum = sum(float(i["total"]) for i in session["cart"])
                    pref = sound_seq(audio_file("046"), yemot_amount(cart_sum)) if USE_AUDIO_FILES else f"t-סכום ההזמנה הנוכחי עומד על {format_price(cart_sum)} שקלים"
                    return show_categories(session, prefix_chain=pref)
                return show_welcome(session, prefix_chain=audio_file("095") if USE_AUDIO_FILES else "t-לא נמצאה הזמנה פעילה")

            elif user_input == "2":
                session["entry_cart_handled"] = True
                return show_welcome(session, prefix_chain=audio_file("044") if USE_AUDIO_FILES else "t-ההזמנה נשמרה")

            elif user_input == "3":
                session["entry_cart_handled"] = True
                session["cart"] = []
                delete_abandoned_cart(user_id=get_user_phone(known_user), phone=phone)
                return show_welcome(session, prefix_chain=audio_file("045") if USE_AUDIO_FILES else "t-ההזמנה נמחקה")

            else:
                msg = "המערכת מזהה כי ישנה עיסקה פעילה במערכת שעדיין לא הושלמה. למעבר להמשך ההזמנה הקישו 1, לשמירת ההזמנה עד לכניסה הבאה למערכת ההזמנות הקישו 2, למחיקת ההזמנה הקישו 3"
                return yemot_read(msg, "entry_cart_choice", opts_menu(1, 1, 5, allow_star=False), "042", prefix_chain=err_wrong_key)

        # ---------------------------------------------------------
        # תפריט ראשי
        # ---------------------------------------------------------
        if step == "WELCOME":
            if not user_input and not session.get("entry_cart_handled"):
                known_user = session.get("user") or find_any_user_by_phone(phone) or {}
                saved_entry = get_abandoned_cart(user_id=get_user_phone(known_user), phone=phone)
                if saved_entry and saved_entry.get("cart"):
                    session["step"] = "ENTRY_ABANDONED_CART_CHOICE"
                    msg = "המערכת מזהה כי ישנה עיסקה פעילה במערכת שעדיין לא הושלמה. למעבר להמשך ההזמנה הקישו 1, לשמירת ההזמנה עד לכניסה הבאה למערכת ההזמנות הקישו 2, למחיקת ההזמנה הקישו 3"
                    return yemot_read(msg, "entry_cart_choice", opts_menu(1, 1, 5, allow_star=False), "042")

            if not user_input or is_back:
                return show_welcome(session)

            is_vip = normalize_phone(phone) in [normalize_phone(p) for p in ALLOWED_PHONES_WHEN_CLOSED]
            if user_input in ["1", "2", "3", "4", "5"] and not OPEN_BRANCHES.get(user_input, True) and not is_vip:
                return show_welcome(session, prefix_chain=audio_file("083") if USE_AUDIO_FILES else "t-שלוחה זו סגורה כעת")

            if user_input == "1":
                return Response(content="go_to_folder=/1", media_type="text/plain; charset=utf-8")

            elif user_input == "2":
                return authenticate_or_register_caller(session, phone, "MAIN_MENU", background_tasks)

            elif user_input == "3":
                return show_personal_area_menu(session)

            elif user_input == "4":
                return Response(content="go_to_folder=/4", media_type="text/plain; charset=utf-8")

            elif user_input == "5":
                user = session.get("user") or session.get("pending_login_user") or find_any_user_by_phone(phone)
                if user:
                    session["user"] = user
                    if is_user_personal_tzintuk(user):
                        session["step"] = "GABAI_RECORD_MSG"
                        return yemot_read_record("לאחר הצליל אנא השאירו את ההודעה להנהלה בקול ברור.", "gabai_msg", "/5", "039", skip_menu=False)
                    session["step"] = "GABAI_TZINTUK_PROMPT"
                    return yemot_read("שימו לב, אינכם רשומים באזור האישי לקבלת צינתוק בעת קבלת תשובה. לרישום לקבלת צינתוק הקישו 1, להמשך השארת ההודעה להנהלה הקישו 2, לחזרה הקישו כוכבית", "gabai_tzintuk_choice", opts_menu(), "080")

                if normalize_phone(phone):
                    session["step"] = "GABAI_TZINTUK_PROMPT"
                    return yemot_read("אינכם מזוהים כרשומים לקבלת צינתוק. לרישום לצינתוק הקישו 1, להשארת הודעה לגבאי הקישו 2", "gabai_tzintuk_choice", opts_menu(), "105")

                session["step"] = "GABAI_AUTH_PHONE"
                return yemot_read("להשארת הודעה לגבאי אנא הקישו את מספר הטלפון שלכם לצורך הזיהוי שלכם", "gabai_auth_phone", opts_digits_confirm(10, 1, 6, allow_star=True), "079")

            else:
                return show_welcome(session, prefix_chain=err_wrong_key)

        # ---------------------------------------------------------
        # הזנת טלפון ידנית (למספר חסוי בלבד) + סיסמה
        # ---------------------------------------------------------
        elif step == "LOGIN_PHONE":
            if is_back:
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)

            norm_inp = normalize_phone(user_input)
            if not norm_inp or not norm_inp.isdigit() or len(norm_inp) < 9 or len(norm_inp) > 10:
                return yemot_read("מספר לא תקין. אנא הקישו מספר טלפון בן 9 עד 10 ספרות ולאחר מכן הקישו סולמית", "login_phone", opts_digits_confirm(10, 1, 6, allow_star=True), "090")

            found_user = find_any_user_by_phone(norm_inp)
            if found_user:
                session["pending_login_user"] = found_user
                saved_pass = get_user_password(found_user)
                if not saved_pass:
                    session["step"] = "FORGOT_NEW_PASS"
                    return yemot_read("טרם הוגדרה סיסמא לחשבונך. אנא בחרו סיסמא חדשה בת 6 עד 10 ספרות ולאחר מכן הקישו סולמית, לחזרה הקישו כוכבית וסולמית", "forgot_new_pass", opts_digits_confirm(10, 1, 6, allow_star=True), "048")
                session["step"] = "LOGIN_PASS"
                return yemot_read("אנא הקישו את הקוד שלכם ולסיום הקישו סולמית. באם שכחתם את הסיסמא הקישו כוכבית וסולמית", "login_pass", opts_digits_confirm(10, 1, 6, allow_star=True), "011")

            reg_ret = "PERSONAL_AREA_MENU" if session.get("auth_target") in ["PERSONAL_UPDATE", "TX_HISTORY"] else "MAIN_MENU"
            return start_registration_on_caller(session, norm_inp, return_to=reg_ret)

        elif step == "LOGIN_PASS":
            if is_back or user_input == "0":
                return start_forgot_password(session, background_tasks)

            user = session.get("pending_login_user")
            if not user:
                return authenticate_or_register_caller(session, phone, session.get("auth_target", "MAIN_MENU"), background_tasks)

            if user_input == get_user_password(user):
                session["user"] = user
                session["orders_authenticated"] = True
                session["pending_login_user"] = None
                log_step(call_id, phone, step, "******", f"סיסמא תקינה (טלפון {get_user_phone(user)}) -> כניסה")
                background_tasks.add_task(log_general_event, call_id, phone, "כניסה מוצלחת", f"התחבר טלפון {get_user_phone(user)}")

                target = session.get("auth_target", "MAIN_MENU")
                if target == "PERSONAL_UPDATE":
                    return show_update_field_step(session, "UPD_NAME_MENU")
                elif target == "TX_HISTORY":
                    return show_tx_history_list(session)
                return check_abandoned_cart_or_proceed(session)
            else:
                session["step"] = "LOGIN_WRONG_PASS"
                return yemot_read("הסיסמא שהוקשה שגויה. לניסיון הקשה נוסף הקישו 1, לאיפוס הקישו 2, לחזרה הקישו כוכבית", "wrong_pass_choice", opts_menu(), "086")

        elif step == "LOGIN_WRONG_PASS":
            if is_back:
                if session.get("auth_target") in ["PERSONAL_UPDATE", "TX_HISTORY"]:
                    return show_personal_area_menu(session)
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)
            if user_input == "1":
                session["step"] = "LOGIN_PASS"
                return yemot_read("אנא הקישו את הקוד שלכם ולסיום הקישו סולמית. באם שכחתם את הסיסמא הקישו כוכבית וסולמית", "login_pass", opts_digits_confirm(10, 1, 6, allow_star=True), "011")
            elif user_input == "2":
                return start_forgot_password(session, background_tasks)
            else:
                return yemot_read("הסיסמא שהוקשה שגויה. לניסיון הקשה נוסף הקישו 1, לאיפוס הקישו 2, לחזרה הקישו כוכבית", "wrong_pass_choice", opts_menu(), "086", prefix_chain=err_wrong_key)

        # ---------------------------------------------------------
        # שכחתי סיסמא
        # ---------------------------------------------------------
        elif step == "FORGOT_OTP_INPUT":
            if is_back:
                session["step"] = "LOGIN_PASS"
                return yemot_read("אנא הקישו את הקוד שלכם ולסיום הקישו סולמית. באם שכחתם את הסיסמא הקישו כוכבית וסולמית", "login_pass", opts_digits_confirm(10, 1, 6, allow_star=True), "011")
            if user_input == "2":
                return start_forgot_password(session, background_tasks)

            expected = session.get("forgot_otp", "")
            if user_input == expected and expected:
                session["step"] = "FORGOT_NEW_PASS"
                return yemot_read("הקוד אומת בהצלחה. אנא הקישו סיסמא חדשה בת 6 עד 10 ספרות ולאחר מכן הקישו סולמית, לחזרה הקישו כוכבית וסולמית", "forgot_new_pass", opts_digits_confirm(10, 1, 6, allow_star=True), "051")
            else:
                return yemot_read("קוד האימות שגוי. אנא הקישו שוב את 6 הספרות שקיבלתם בשיחה, לקבלת שיחה נוספת הקישו 2. לביטול והקשת סיסמא הקישו כוכבית וסולמית", "forgot_otp_input", opts_menu(6, 1, 10, allow_star=True), "087")

        elif step == "FORGOT_NEW_PASS":
            if is_back:
                if session.get("auth_target") in ["PERSONAL_UPDATE", "TX_HISTORY"]:
                    return show_personal_area_menu(session)
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)
            if not user_input or not user_input.isdigit() or len(user_input) < 6 or len(user_input) > 10:
                return yemot_read("סיסמא חייבת להיות בת 6 עד 10 ספרות, אנא הקישו שנית ולאחר מכן סולמית", "forgot_new_pass", opts_digits_confirm(10, 1, 6, allow_star=True), "088")

            user = session.get("pending_login_user") or session.get("user")
            if user:
                user["ivr_password"] = user_input
                sync_user_in_cache(user)
                session["user"] = user
                session["orders_authenticated"] = True
                session["pending_login_user"] = None
                background_tasks.add_task(update_user_in_db, dict(user))
                background_tasks.add_task(log_general_event, call_id, phone, "איפוס סיסמא", f"סיסמא עודכנה עבור {get_user_phone(user)}")

            pref_52 = audio_file("052") if USE_AUDIO_FILES else "t-הסיסמא עודכנה בהצלחה"
            target = session.get("auth_target", "MAIN_MENU")
            if target == "PERSONAL_UPDATE":
                return show_update_field_step(session, "UPD_NAME_MENU", prefix_chain=pref_52)
            elif target == "TX_HISTORY":
                return show_tx_history_list(session, prefix_chain=pref_52)
            return check_abandoned_cart_or_proceed(session)

        # ---------------------------------------------------------
        # תהליך רישום טלפוני (אוטומטי על המספר המחייג)
        # ---------------------------------------------------------
        elif step == "REG_PHONE":
            if is_back:
                if session.get("reg_return_to") == "PERSONAL_AREA_MENU":
                    return show_personal_area_menu(session)
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)

            norm_inp = normalize_phone(user_input)
            if not norm_inp or not norm_inp.isdigit() or len(norm_inp) < 9 or len(norm_inp) > 10:
                return yemot_read("מספר לא תקין. אנא הקישו מספר טלפון בן 9 עד 10 ספרות ולאחר מכן הקישו סולמית", "reg_phone", opts_digits_confirm(10, 1, 6, allow_star=True), "090")
            if find_any_user_by_phone(norm_inp):
                return yemot_read("מספר טלפון זה כבר רשום במערכת, אנא הקישו מספר אחר", "reg_phone", opts_digits_confirm(10, 1, 6, allow_star=True), "084")

            session["reg_data"]["phone"] = norm_inp
            session["step"] = "REG_NAME"
            return yemot_read_record("אנא הקליטו את שמכם המלא ולסיום הקישו סולמית", "reg_name", "", "004", skip_menu=True)

        elif step == "REG_NAME":
            if not raw_user_input:
                return yemot_read_record("אנא הקליטו את שמכם המלא ולסיום הקישו סולמית", "reg_name", "", "004", skip_menu=True)

            transcribed_text = transcribe_audio_file_from_yemot(raw_user_input, token)
            if not transcribed_text:
                return yemot_read_record("לא הצלחנו לפענח את ההקלטה, אנא אמרו שוב בקול ברור את שמכם המלא ולאחר מכן הקישו סולמית", "reg_name", "", "092", skip_menu=True)

            session["reg_data"]["temp_name"] = transcribed_text
            session["step"] = "REG_NAME_CONFIRM"
            clean_name = clean_tts(transcribed_text)
            if USE_AUDIO_FILES:
                return yemot_read_chain(sound_seq(audio_file("053"), f"t-{clean_name}", audio_file("055")), "reg_name_confirm_choice", opts_menu())
            return yemot_read(f"השם שנקלט הוא {clean_name}. לאישור הקישו 1, להקלטה מחדש הקישו 2, לחזרה הקישו כוכבית", "reg_name_confirm_choice", opts_menu())

        elif step == "REG_NAME_CONFIRM":
            if is_back:
                if session.get("reg_return_to") == "PERSONAL_AREA_MENU":
                    return show_personal_area_menu(session)
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)
            if user_input == "1":
                session["reg_data"]["first_name"] = session["reg_data"].get("temp_name", "")
                return show_cities_menu(session, "REG_CITY", "reg_city")
            elif user_input == "2":
                session["step"] = "REG_NAME"
                return yemot_read_record("אנא הקליטו את שמכם המלא ולסיום הקישו סולמית", "reg_name", "", "004", skip_menu=True)
            else:
                clean_name = clean_tts(session["reg_data"].get("temp_name", ""))
                if USE_AUDIO_FILES:
                    return yemot_read_chain(sound_seq(err_wrong_key, audio_file("053"), f"t-{clean_name}", audio_file("055")), "reg_name_confirm_choice", opts_menu())
                return yemot_read(f"הקשה שגויה. השם שנקלט הוא {clean_name}. לאישור הקישו 1, להקלטה מחדש הקישו 2, לחזרה הקישו כוכבית", "reg_name_confirm_choice", opts_menu())

        elif step == "REG_CITY":
            if is_back:
                session["step"] = "REG_NAME"
                return yemot_read_record("אנא הקליטו את שמכם המלא ולסיום הקישו סולמית", "reg_name", "", "004", skip_menu=True)
            cities = CACHE["cities"]
            try:
                idx = int(user_input) - 1
                if 0 <= idx < len(cities):
                    session["reg_data"]["city"] = cities[idx]["city_name"]
                    session["step"] = "REG_ADDRESS"
                    return yemot_read_record("אנא הקליטו בקול ברור את הכתובת שלכם שם הרחוב ומספר הבניין ולסיום הקישו סולמית", "reg_address", "", "006", skip_menu=True)
                return show_cities_menu(session, "REG_CITY", "reg_city", prefix_chain=err_wrong_key)
            except ValueError:
                return show_cities_menu(session, "REG_CITY", "reg_city", prefix_chain=err_wrong_key)

        elif step == "REG_ADDRESS":
            if not raw_user_input:
                return yemot_read_record("אנא הקליטו בקול ברור את הכתובת שלכם שם הרחוב ומספר הבניין ולסיום הקישו סולמית", "reg_address", "", "006", skip_menu=True)

            transcribed_text = transcribe_audio_file_from_yemot(raw_user_input, token)
            if not transcribed_text:
                return yemot_read_record("לא הצלחנו לפענח את ההקלטה, אנא אמרו שוב בקול ברור את הרחוב ומספר הבית ללא שם העיר ולאחר מכן הקישו סולמית", "reg_address", "", "093", skip_menu=True)

            session["reg_data"]["temp_address"] = transcribed_text
            session["step"] = "REG_ADDRESS_CONFIRM"
            clean_addr = clean_tts(transcribed_text)
            if USE_AUDIO_FILES:
                return yemot_read_chain(sound_seq(audio_file("054"), f"t-{clean_addr}", audio_file("055")), "reg_address_confirm_choice", opts_menu())
            return yemot_read(f"הכתובת שנקלטה היא {clean_addr}. לאישור הקישו 1, להקלטה מחדש הקישו 2, לחזרה הקישו כוכבית", "reg_address_confirm_choice", opts_menu())

        elif step == "REG_ADDRESS_CONFIRM":
            if is_back:
                return show_cities_menu(session, "REG_CITY", "reg_city")
            if user_input == "1":
                session["reg_data"]["address"] = session["reg_data"].get("temp_address", "")
                session["step"] = "REG_COMMUNITY_CHOICE"
                return yemot_read("להקשת קוד הקהילה שלכם הקישו 1 להמשך ללא הקשת קוד קהילה הקישו 2", "reg_community_choice", opts_menu(), "007")
            elif user_input == "2":
                session["step"] = "REG_ADDRESS"
                return yemot_read_record("אנא הקליטו בקול ברור את הכתובת שלכם שם הרחוב ומספר הבניין ולסיום הקישו סולמית", "reg_address", "", "006", skip_menu=True)
            else:
                clean_addr = clean_tts(session["reg_data"].get("temp_address", ""))
                if USE_AUDIO_FILES:
                    return yemot_read_chain(sound_seq(err_wrong_key, audio_file("054"), f"t-{clean_addr}", audio_file("055")), "reg_address_confirm_choice", opts_menu())
                return yemot_read(f"הקשה שגויה. הכתובת שנקלטה היא {clean_addr}. לאישור הקישו 1, להקלטה מחדש הקישו 2, לחזרה הקישו כוכבית", "reg_address_confirm_choice", opts_menu())

        elif step == "REG_COMMUNITY_CHOICE":
            if is_back:
                session["step"] = "REG_ADDRESS"
                return yemot_read_record("אנא הקליטו בקול ברור את הכתובת שלכם שם הרחוב ומספר הבניין ולסיום הקישו סולמית", "reg_address", "", "006", skip_menu=True)
            if user_input == "1":
                session["step"] = "REG_COMMUNITY_CODE"
                return yemot_read("אנא הקישו את קוד הקהילה שלכם ולסיום הקישו סולמית. לדילוג הקישו כוכבית וסולמית", "reg_community_code", opts_digits_confirm(9, 1, 6, allow_star=True), "056")
            elif user_input == "2":
                session["reg_data"]["community_code"] = ""
                return redirect_to_tzintuk_c(session, call_id, phone, "REG", request)
            else:
                return yemot_read("להקשת קוד הקהילה שלכם הקישו 1 להמשך ללא הקשת קוד קהילה הקישו 2", "reg_community_choice", opts_menu(), "007", prefix_chain=err_wrong_key)

        elif step == "REG_COMMUNITY_CODE":
            if is_back:
                session["step"] = "REG_COMMUNITY_CHOICE"
                return yemot_read("להקשת קוד הקהילה שלכם הקישו 1 להמשך ללא הקשת קוד קהילה הקישו 2", "reg_community_choice", opts_menu(), "007")

            is_valid_code, _ = validate_community_code(user_input)
            if not is_valid_code:
                return yemot_read("קוד הקהילה שהוקש אינו מוגדר או שאינו משויך לקהילה פעילה במערכת. אנא הקישו קוד תקין ולאחר מכן סולמית, או הקישו כוכבית וסולמית לדילוג וחזרה", "reg_community_code", opts_digits_confirm(9, 1, 6, allow_star=True), "094")

            session["reg_data"]["community_code"] = normalize_code(user_input)
            return redirect_to_tzintuk_c(session, call_id, phone, "REG", request)

        elif step == "REG_PASSWORD":
            if is_back:
                session["step"] = "REG_COMMUNITY_CHOICE"
                return yemot_read("להקשת קוד הקהילה שלכם הקישו 1 להמשך ללא הקשת קוד קהילה הקישו 2", "reg_community_choice", opts_menu(), "007")
            if not user_input or not user_input.isdigit() or len(user_input) != 6:
                return yemot_read("הקוד חייב להיות בן 6 ספרות בלבד, אנא הקישו שוב ולאחר מכן סולמית", "reg_password", opts_digits_confirm(6, 1, 6, allow_star=True), "089")

            session["reg_data"]["password"] = user_input
            user_info = session["reg_data"]
            matched_prof = _find_matching_website_profile(user_info.get("phone", ""))
            new_user = {
                "source": "ivr",
                "phone": normalize_phone(user_info.get("phone", "")),
                "first_name": user_info.get("first_name", ""),
                "city": user_info.get("city", ""),
                "address": user_info.get("address", ""),
                "community_code": user_info.get("community_code", ""),
                "ivr_password": user_input,
                "personal_tzintuk": user_info.get("personal_tzintuk", "TRUE") in [True, "TRUE", "1"],
                "profile_id": matched_prof.get("id") if matched_prof else None,
                "is_active": True
            }
            sync_user_in_cache(new_user)
            session["user"] = new_user
            session["orders_authenticated"] = True
            background_tasks.add_task(save_new_user_to_db, new_user)
            background_tasks.add_task(log_general_event, call_id, phone, "הרשמה הושלמה", f"נרשם לקוח קו: {new_user['first_name']} | טלפון: {new_user['phone']} | עיר: {new_user['city']}")

            ret = session.get("reg_return_to", "MAIN_MENU")
            if ret == "PERSONAL_AREA_MENU":
                return show_personal_area_menu(session, prefix_chain=audio_file("057") if USE_AUDIO_FILES else "t-הרישום הושלם בהצלחה")

            session["step"] = "REG_END_MENU"
            return yemot_read("חשבונכם נוצר בהצלחה! למעבר למערכת ההזמנות הקישו 1 לחזרה לתפריט הראשי הקישו 2", "reg_end_choice", opts_menu(1, 1, 5), "010")

        elif step == "REG_END_MENU":
            if is_back or user_input == "2":
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)
            if user_input == "1":
                return show_categories(session)
            return yemot_read("חשבונכם נוצר בהצלחה! למעבר למערכת ההזמנות הקישו 1 לחזרה לתפריט הראשי הקישו 2", "reg_end_choice", opts_menu(1, 1, 5), "010", prefix_chain=err_wrong_key)

        # ---------------------------------------------------------
        # שחזור סל פתוח בשלוחה 2
        # ---------------------------------------------------------
        elif step == "RESTORE_CART_CHOICE":
            if is_back:
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)
            user = session.get("user") or {}
            user_phone = get_user_phone(user) or phone
            if user_input == "1":
                saved = get_abandoned_cart(user_id=user_phone, phone=phone)
                session["cart"] = list(saved["cart"]) if saved and saved.get("cart") else []
                cart_sum = sum(float(i["total"]) for i in session["cart"])
                pref = sound_seq(audio_file("046"), yemot_amount(cart_sum)) if USE_AUDIO_FILES else f"t-סכום ההזמנה הנוכחי עומד על {format_price(cart_sum)} שקלים"
                return show_categories(session, prefix_chain=pref)
            elif user_input == "2":
                session["cart"] = []
                delete_abandoned_cart(user_id=user_phone, phone=phone)
                return show_categories(session, prefix_chain=audio_file("045") if USE_AUDIO_FILES else "t-ההזמנה נמחקה")
            else:
                msg = "המערכת מזהה כי ישנה עיסקה פעילה במערכת שעדיין לא הושלמה. למעבר להמשך ההזמנה הקישו 1, למחיקת ההזמנה ופתיחת הזמנה חדשה הקישו 2"
                return yemot_read(msg, "restore_cart_choice", opts_menu(1, 1, 5), "043", prefix_chain=err_wrong_key)

        elif step == "MAIN_MENU":
            if is_back:
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)

            if user_input == "9":
                return initiate_checkout(session)
            if user_input == "0":
                session["step"] = "SKU_INPUT"
                return yemot_read("אנא הקישו את מספר המקט בן 4 ספרות ולסיום הקישו סולמית. לחזרה לתפריט הקישו כוכבית וסולמית", "sku_input", opts_digits_confirm(4, 1, 6, allow_star=True), "058")

            cats = CACHE["categories"]
            try:
                choice_idx = int(user_input) - 1
                if 0 <= choice_idx < len(cats):
                    selected_cat = cats[choice_idx]
                    session["selected_cat"] = selected_cat["category_name"]
                    session["selected_cat_key"] = selected_cat["category_id"]
                    return show_category_products_menu(session)
                return show_categories(session, prefix_chain=err_wrong_key)
            except ValueError:
                return show_categories(session, prefix_chain=err_wrong_key)

        elif step == "SKU_INPUT":
            if is_back:
                return show_categories(session)

            matched = next((p for p in CACHE["products"] if p["sku"] == user_input or p["sku"].zfill(4) == user_input.zfill(4)), None)
            if not matched:
                return yemot_read("לא נמצא מוצר עם מקט זה, אנא הקישו מקט בן 4 ספרות או כוכבית וסולמית לביטול וחזרה", "sku_input", opts_digits_confirm(4, 1, 6, allow_star=True), "097")

            cat_prods = [p for p in CACHE["products"] if str(p.get("category_key", "")).strip().lower() == str(matched.get("category_key", "")).strip().lower()]
            session["filtered_products"] = cat_prods or [matched]
            try:
                session["product_index"] = session["filtered_products"].index(matched)
            except ValueError:
                session["product_index"] = 0
            return play_current_product(session)

        elif step == "PRODUCT_LIST_MENU":
            if is_back:
                return show_categories(session)

            if user_input == "9":
                return initiate_checkout(session)
            if user_input == "0":
                session["step"] = "SKU_INPUT"
                return yemot_read("אנא הקישו את מספר המקט בן 4 ספרות ולסיום הקישו סולמית. לחזרה לתפריט הקישו כוכבית וסולמית", "sku_input", opts_digits_confirm(4, 1, 6, allow_star=True), "058")

            products = session.get("filtered_products", [])
            try:
                choice_idx = int(user_input) - 1
                if 0 <= choice_idx < len(products):
                    session["product_index"] = choice_idx
                    return play_current_product(session)
                return show_category_products_menu(session, prefix_chain=err_wrong_key)
            except ValueError:
                return show_category_products_menu(session, prefix_chain=err_wrong_key)

        elif step == "PRODUCT_LOOP":
            if is_back:
                return show_category_products_menu(session)

            if user_input in ["NEXT", "None", "", "ok"]:
                products = session.get("filtered_products", [])
                session["product_index"] = (session.get("product_index", 0) + 1) % len(products)
                return play_current_product(session)

            products = session.get("filtered_products", [])
            idx = session.get("product_index", 0)
            p = products[idx]

            try:
                qty = int(user_input)
                if qty <= 0:
                    return play_current_product(session, prefix_chain="t-כמות חייבת להיות גדולה מאפס")

                session["pending_qty"] = qty
                attrs = p.get("attributes", [])

                if attrs:
                    session["attr_index"] = 0
                    session["selected_attrs"] = {}
                    return ask_product_attribute(session)
                else:
                    return add_product_to_cart_final(session)

            except ValueError:
                return play_current_product(session, prefix_chain=err_wrong_key)

        elif step == "ATTR_INPUT":
            products = session.get("filtered_products", [])
            p = products[session.get("product_index", 0)]
            attrs = p.get("attributes", [])
            idx = session.get("attr_index", 0)
            attr = attrs[idx]

            if is_back:
                if idx > 0:
                    session["attr_index"] = idx - 1
                    prev_name = attrs[idx - 1]["name"]
                    session["selected_attrs"].pop(prev_name, None)
                    return ask_product_attribute(session)
                else:
                    return play_current_product(session)

            if attr["is_numeric"]:
                typed_val = user_input
                if typed_val in attr["options"]:
                    session["selected_attrs"][attr["name"]] = typed_val
                    session["attr_index"] = idx + 1
                    return ask_product_attribute(session)
                else:
                    err_chain = sound_seq(audio_file("102"), f"t-{clean_tts(attr['name'])} {clean_tts(typed_val)}") if USE_AUDIO_FILES else f"t-מוצר זה אינו קיים במלאי ב{clean_tts(attr['name'])} {typed_val}"
                    return ask_product_attribute(session, prefix_chain=err_chain)
            else:
                try:
                    choice_opt_idx = int(user_input) - 1
                    if 0 <= choice_opt_idx < len(attr["options"]):
                        chosen_opt = attr["options"][choice_opt_idx]
                        session["selected_attrs"][attr["name"]] = chosen_opt
                        session["attr_index"] = idx + 1
                        return ask_product_attribute(session)
                    return ask_product_attribute(session, prefix_chain=err_wrong_key)
                except ValueError:
                    return ask_product_attribute(session, prefix_chain=err_wrong_key)

        elif step == "AFTER_ADD_MENU":
            if is_back:
                return play_current_product(session)
            if user_input == "9":
                return initiate_checkout(session)
            elif user_input == "1":
                session["product_index"] = (session["product_index"] + 1) % len(session["filtered_products"])
                return play_current_product(session)
            elif user_input == "2":
                return show_category_products_menu(session)
            else:
                return yemot_read("למוצר הבא הקישו 1, לחזרה לתפריט הקישו 2, למעבר לתשלום הקישו 9", "after_add_choice", opts_menu(1, 1, 5), prefix_chain=err_wrong_key)

        elif step == "CONFIRM_CHECKOUT_FEE":
            if is_back or user_input == "2":
                return show_categories(session)
            if user_input == "1":
                return finish_checkout(session, background_tasks)
            return initiate_checkout(session)

        # ---------------------------------------------------------
        # אזור אישי: תפריט, עדכון פרטים סדרתי והיסטוריית עסקאות
        # ---------------------------------------------------------
        elif step == "PERSONAL_AREA_MENU":
            if is_back or user_input == "9":
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)
            if user_input == "1":
                return authenticate_or_register_caller(session, phone, "PERSONAL_UPDATE", background_tasks)
            elif user_input == "2":
                return authenticate_or_register_caller(session, phone, "TX_HISTORY", background_tasks)
            elif user_input == "3":
                return Response(content="go_to_folder=/1/3", media_type="text/plain; charset=utf-8")
            elif user_input == "4":
                if session.get("user") or session.get("pending_login_user"):
                    return show_personal_area_menu(session, prefix_chain="t-מספר טלפון זה כבר רשום במערכת")
                return start_registration_on_caller(session, phone, return_to="PERSONAL_AREA_MENU")
            else:
                return show_personal_area_menu(session, prefix_chain=err_wrong_key)

        elif step == "UPD_NAME_MENU":
            if is_back:
                return show_personal_area_menu(session)
            if user_input == "1":
                session["step"] = "UPD_NAME_REC"
                return yemot_read_record("אנא הקליטו את שמכם המלא ולסיום הקישו סולמית", "upd_name_rec", "", "004", skip_menu=True)
            elif user_input == "2":
                return show_update_field_step(session, "UPD_CITY_MENU")
            return show_update_field_step(session, "UPD_NAME_MENU", prefix_chain=err_wrong_key)

        elif step == "UPD_NAME_REC":
            text = transcribe_audio_file_from_yemot(raw_user_input, token)
            if not text:
                return yemot_read_record("לא הצלחנו לפענח את ההקלטה, אנא אמרו שוב בקול ברור את שמכם המלא ולאחר מכן הקישו סולמית", "upd_name_rec", "", "092", skip_menu=True)
            session["reg_data"]["temp_upd_name"] = text
            session["step"] = "UPD_NAME_CONFIRM"
            if USE_AUDIO_FILES:
                return yemot_read_chain(sound_seq(audio_file("053"), f"t-{clean_tts(text)}", audio_file("055")), "upd_name_confirm", opts_menu())
            return yemot_read(f"השם שנקלט הוא {clean_tts(text)}. לאישור הקישו 1, להקלטה מחדש הקישו 2, לחזרה הקישו כוכבית", "upd_name_confirm", opts_menu())

        elif step == "UPD_NAME_CONFIRM":
            if is_back:
                return show_update_field_step(session, "UPD_NAME_MENU")
            if user_input == "1":
                user = session["user"]
                user["first_name"] = session["reg_data"].get("temp_upd_name", "")
                sync_user_in_cache(user)
                background_tasks.add_task(update_user_in_db, dict(user))
                return show_update_field_step(session, "UPD_CITY_MENU", prefix_chain=audio_file("074") if USE_AUDIO_FILES else "t-השם עודכן בהצלחה")
            session["step"] = "UPD_NAME_REC"
            return yemot_read_record("אנא הקליטו את שמכם המלא ולסיום הקישו סולמית", "upd_name_rec", "", "004", skip_menu=True)

        elif step == "UPD_CITY_MENU":
            if is_back:
                return show_update_field_step(session, "UPD_NAME_MENU")
            if user_input == "1":
                return show_cities_menu(session, "UPD_CITY_SELECT", "upd_city_select")
            elif user_input == "2":
                return show_update_field_step(session, "UPD_ADDR_MENU")
            return show_update_field_step(session, "UPD_CITY_MENU", prefix_chain=err_wrong_key)

        elif step == "UPD_CITY_SELECT":
            if is_back:
                return show_update_field_step(session, "UPD_CITY_MENU")
            cities = CACHE["cities"]
            try:
                idx = int(user_input) - 1
                if 0 <= idx < len(cities):
                    user = session["user"]
                    user["city"] = cities[idx]["city_name"]
                    sync_user_in_cache(user)
                    background_tasks.add_task(update_user_in_db, dict(user))
                    return show_update_field_step(session, "UPD_ADDR_MENU", prefix_chain=audio_file("108") if USE_AUDIO_FILES else "t-העיר עודכנה בהצלחה")
                return show_cities_menu(session, "UPD_CITY_SELECT", "upd_city_select", prefix_chain=err_wrong_key)
            except ValueError:
                return show_cities_menu(session, "UPD_CITY_SELECT", "upd_city_select", prefix_chain=err_wrong_key)

        elif step == "UPD_ADDR_MENU":
            if is_back:
                return show_update_field_step(session, "UPD_CITY_MENU")
            if user_input == "1":
                session["step"] = "UPD_ADDR_REC"
                return yemot_read_record("אנא הקליטו בקול ברור את הכתובת שלכם שם הרחוב ומספר הבניין ולסיום הקישו סולמית", "upd_addr_rec", "", "006", skip_menu=True)
            elif user_input == "2":
                return show_update_field_step(session, "UPD_PHONE_MENU")
            return show_update_field_step(session, "UPD_ADDR_MENU", prefix_chain=err_wrong_key)

        elif step == "UPD_ADDR_REC":
            text = transcribe_audio_file_from_yemot(raw_user_input, token)
            if not text:
                return yemot_read_record("לא הצלחנו לפענח את ההקלטה, אנא אמרו שוב בקול ברור את הרחוב ומספר הבית ללא שם העיר ולאחר מכן הקישו סולמית", "upd_addr_rec", "", "093", skip_menu=True)
            session["reg_data"]["temp_upd_addr"] = text
            session["step"] = "UPD_ADDR_CONFIRM"
            if USE_AUDIO_FILES:
                return yemot_read_chain(sound_seq(audio_file("054"), f"t-{clean_tts(text)}", audio_file("055")), "upd_addr_confirm", opts_menu())
            return yemot_read(f"הכתובת שנקלטה היא {clean_tts(text)}. לאישור הקישו 1, להקלטה מחדש הקישו 2, לחזרה הקישו כוכבית", "upd_addr_confirm", opts_menu())

        elif step == "UPD_ADDR_CONFIRM":
            if is_back:
                return show_update_field_step(session, "UPD_ADDR_MENU")
            if user_input == "1":
                user = session["user"]
                user["address"] = session["reg_data"].get("temp_upd_addr", "")
                sync_user_in_cache(user)
                background_tasks.add_task(update_user_in_db, dict(user))
                return show_update_field_step(session, "UPD_PHONE_MENU", prefix_chain=audio_file("109") if USE_AUDIO_FILES else "t-הכתובת עודכנה בהצלחה")
            session["step"] = "UPD_ADDR_REC"
            return yemot_read_record("אנא הקליטו בקול ברור את הכתובת שלכם שם הרחוב ומספר הבניין ולסיום הקישו סולמית", "upd_addr_rec", "", "006", skip_menu=True)

        elif step == "UPD_PHONE_MENU":
            if is_back:
                return show_update_field_step(session, "UPD_ADDR_MENU")
            if user_input == "1":
                session["step"] = "UPD_PHONE_INPUT"
                return yemot_read("אנא הקישו מספר טלפון מעודכן בן 9 עד 10 ספרות ולסיום סולמית. לבחירת המספר ממנו אתם מחייגים הקישו 1 וסולמית. לחזרה הקישו כוכבית וסולמית", "upd_phone_input", opts_digits_confirm(10, 1, 6, allow_star=True), "075")
            elif user_input == "2":
                return show_update_field_step(session, "UPD_COMMUNITY_MENU")
            return show_update_field_step(session, "UPD_PHONE_MENU", prefix_chain=err_wrong_key)

        elif step == "UPD_PHONE_INPUT":
            if is_back:
                return show_update_field_step(session, "UPD_PHONE_MENU")
            new_phone = normalize_phone(user_input)
            if user_input == "1":
                norm_caller = normalize_phone(phone)
                if norm_caller and norm_caller.isdigit() and len(norm_caller) >= 9:
                    new_phone = norm_caller
                else:
                    return yemot_read("אנא הקישו מספר טלפון מעודכן בן 9 עד 10 ספרות ולסיום סולמית. לבחירת המספר ממנו אתם מחייגים הקישו 1 וסולמית. לחזרה הקישו כוכבית וסולמית", "upd_phone_input", opts_digits_confirm(10, 1, 6, allow_star=True), "075", prefix_chain=audio_file("091") if USE_AUDIO_FILES else "t-המספר ממנו אתם מחייגים אינו מזוהה")
            elif not new_phone or not new_phone.isdigit() or len(new_phone) < 9 or len(new_phone) > 10:
                return yemot_read("מספר לא תקין. אנא הקישו מספר טלפון בן 9 עד 10 ספרות ולאחר מכן הקישו סולמית", "upd_phone_input", opts_digits_confirm(10, 1, 6, allow_star=True), "090")

            user = session["user"]
            old_phone = normalize_phone(get_user_phone(user))
            user["phone"] = new_phone
            if old_phone and old_phone != new_phone:
                CACHE["users"].pop(old_phone, None)
                if user.get("source") != "website":
                    sb_patch("ivr_users", {"phone": f"eq.{old_phone}"}, {"phone": new_phone, "updated_at": datetime.utcnow().isoformat()})
            sync_user_in_cache(user)
            background_tasks.add_task(update_user_in_db, dict(user))
            return show_update_field_step(session, "UPD_COMMUNITY_MENU", prefix_chain=audio_file("110") if USE_AUDIO_FILES else "t-הטלפון עודכן בהצלחה")

        elif step == "UPD_COMMUNITY_MENU":
            if is_back:
                return show_update_field_step(session, "UPD_PHONE_MENU")
            if user_input == "1":
                session["step"] = "UPD_COMMUNITY_INPUT"
                return yemot_read("אנא הקישו קוד קהילה חדש ולאחר מכן סולמית, לחזרה הקישו כוכבית וסולמית", "upd_comm_input", opts_digits_confirm(9, 1, 6, allow_star=True), "076")
            elif user_input == "2":
                return show_update_field_step(session, "UPD_PASS_MENU")
            return show_update_field_step(session, "UPD_COMMUNITY_MENU", prefix_chain=err_wrong_key)

        elif step == "UPD_COMMUNITY_INPUT":
            if is_back:
                return show_update_field_step(session, "UPD_COMMUNITY_MENU")

            is_valid_code, _ = validate_community_code(user_input)
            if not is_valid_code:
                return yemot_read("קוד הקהילה שהוקש אינו מוגדר או שאינו משויך לקהילה פעילה במערכת. אנא הקישו קוד תקין ולאחר מכן סולמית, או הקישו כוכבית וסולמית לדילוג וחזרה", "upd_comm_input", opts_digits_confirm(9, 1, 6, allow_star=True), "094")

            user = session["user"]
            user["community_code"] = normalize_code(user_input)
            sync_user_in_cache(user)
            background_tasks.add_task(update_user_in_db, dict(user))
            return show_update_field_step(session, "UPD_PASS_MENU", prefix_chain=audio_file("111") if USE_AUDIO_FILES else "t-קוד הקהילה עודכן בהצלחה")

        elif step == "UPD_PASS_MENU":
            if is_back:
                return show_update_field_step(session, "UPD_COMMUNITY_MENU")
            if user_input == "1":
                session["step"] = "UPD_PASS_INPUT"
                return yemot_read("אנא הקישו סיסמא חדשה בת 6 עד 10 ספרות ולסיום סולמית, לחזרה הקישו כוכבית וסולמית", "upd_pass_input", opts_digits_confirm(10, 1, 6, allow_star=True), "077")
            elif user_input == "2":
                return show_update_field_step(session, "UPD_TZINTUK_MENU")
            return show_update_field_step(session, "UPD_PASS_MENU", prefix_chain=err_wrong_key)

        elif step == "UPD_PASS_INPUT":
            if is_back:
                return show_update_field_step(session, "UPD_PASS_MENU")
            if not user_input or not user_input.isdigit() or len(user_input) < 6 or len(user_input) > 10:
                return yemot_read("סיסמא חייבת להיות בת 6 עד 10 ספרות, אנא הקישו שנית ולאחר מכן סולמית", "upd_pass_input", opts_digits_confirm(10, 1, 6, allow_star=True), "088")
            user = session["user"]
            user["ivr_password"] = user_input
            sync_user_in_cache(user)
            background_tasks.add_task(update_user_in_db, dict(user))
            return show_update_field_step(session, "UPD_TZINTUK_MENU", prefix_chain=audio_file("052") if USE_AUDIO_FILES else "t-הסיסמא עודכנה בהצלחה")

        elif step == "UPD_TZINTUK_MENU":
            if is_back:
                return show_update_field_step(session, "UPD_PASS_MENU")
            if user_input == "1":
                user = session["user"]
                user["personal_tzintuk"] = True
                sync_user_in_cache(user)
                background_tasks.add_task(update_user_in_db, dict(user))
                return redirect_to_tzintuk_c(session, call_id, phone, "UPD", request)
            elif user_input == "2":
                return show_personal_area_menu(session, prefix_chain=audio_file("112") if USE_AUDIO_FILES else "t-עדכון הפרטים הסתיים")
            return show_update_field_step(session, "UPD_TZINTUK_MENU", prefix_chain=err_wrong_key)

        # --- היסטוריית עסקאות ---
        elif step == "TX_HISTORY_ITEM":
            if is_back or user_input == "3":
                return show_personal_area_menu(session)
            if user_input == "1":
                return show_tx_history_detail(session)
            if user_input == "2":
                session["tx_index"] = session.get("tx_index", 0) + 1
                return show_tx_history_item(session)
            return show_tx_history_item(session, prefix_chain=err_wrong_key)

        # ---------------------------------------------------------
        # שלוחה 5: השארת הודעה לגבאי / הנהלה
        # ---------------------------------------------------------
        elif step == "GABAI_AUTH_PHONE":
            if is_back:
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)
            norm_inp = normalize_phone(user_input)
            if not norm_inp or not norm_inp.isdigit() or len(norm_inp) < 9 or len(norm_inp) > 10:
                return yemot_read("להשארת הודעה לגבאי אנא הקישו את מספר הטלפון שלכם לצורך הזיהוי שלכם", "gabai_auth_phone", opts_digits_confirm(10, 1, 6, allow_star=True), "079", prefix_chain=err_wrong_key)

            found_user = find_any_user_by_phone(norm_inp)
            if found_user:
                session["user"] = found_user
                if is_user_personal_tzintuk(found_user):
                    session["step"] = "GABAI_RECORD_MSG"
                    return yemot_read_record("לאחר הצליל אנא השאירו את ההודעה להנהלה בקול ברור.", "gabai_msg", "/5", "039", skip_menu=False)
                session["step"] = "GABAI_TZINTUK_PROMPT"
                return yemot_read("שימו לב, אינכם רשומים באזור האישי לקבלת צינתוק בעת קבלת תשובה. לרישום לקבלת צינתוק הקישו 1, להמשך השארת ההודעה להנהלה הקישו 2, לחזרה הקישו כוכבית", "gabai_tzintuk_choice", opts_menu(), "080")

            session["step"] = "GABAI_TZINTUK_PROMPT"
            return yemot_read("אינכם מזוהים כרשומים לקבלת צינתוק. לרישום לצינתוק הקישו 1, להשארת הודעה לגבאי הקישו 2", "gabai_tzintuk_choice", opts_menu(), "105")

        elif step == "GABAI_TZINTUK_PROMPT":
            if is_back:
                return show_welcome(session, return_to_root=from_tzintuk_endpoint)
            if user_input == "1":
                user = session.get("user")
                if user:
                    user["personal_tzintuk"] = True
                    sync_user_in_cache(user)
                    background_tasks.add_task(update_user_in_db, dict(user))
                return redirect_to_tzintuk_c(session, call_id, phone, "GABAI", request)
            elif user_input == "2":
                session["step"] = "GABAI_RECORD_MSG"
                return yemot_read_record("לאחר הצליל אנא השאירו את ההודעה להנהלה בקול ברור.", "gabai_msg", "/5", "039", skip_menu=False)
            return yemot_read("שימו לב, אינכם רשומים באזור האישי לקבלת צינתוק בעת קבלת תשובה. לרישום לקבלת צינתוק הקישו 1, להמשך השארת ההודעה להנהלה הקישו 2, לחזרה הקישו כוכבית", "gabai_tzintuk_choice", opts_menu(), "080", prefix_chain=err_wrong_key)

        elif step == "GABAI_RECORD_MSG":
            if not raw_user_input:
                return yemot_read_record("לאחר הצליל אנא השאירו את ההודעה להנהלה בקול ברור.", "gabai_msg", "/5", "039", skip_menu=False)

            log_step(call_id, phone, step, raw_user_input, "הודעה נשמרה ב-/5 ונשלחת ל-Supabase ולמייל הגבאי -> 040")
            background_tasks.add_task(process_gabai_message, raw_user_input, phone, session.get("user"), token)
            background_tasks.add_task(log_general_event, call_id, phone, "הודעה לגבאי", f"נשמרה ב-/5: {raw_user_input}")
            SESSIONS.pop(call_id, None)
            if USE_AUDIO_FILES:
                return yemot_msg_chain(audio_file("040"), extra_params="go_to_folder=hangup")
            return yemot_msg("הודעתכם נשלחה בהצלחה! שלום ותודה!", extra_params="go_to_folder=hangup")

        return yemot_msg("אירעה שגיאה במערכת, השיחה תנותק", "107")

    except Exception as e:
        print(f"[CRITICAL ERROR] {e}\n{traceback.format_exc()}", flush=True)
        return show_welcome(SESSIONS.get(call_id, {}), prefix_chain=audio_file("106") if USE_AUDIO_FILES else "t-אירעה שגיאה זמנית")
