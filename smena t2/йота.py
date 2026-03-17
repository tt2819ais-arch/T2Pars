import time
import threading
import random
import datetime
from curl_cffi import requests
import json
import re
import os

# === КОНФИГУРАЦИЯ ===
TOKENS_FILE = "tokens.txt"
PROXY_FILE = "proxy.txt"
NUM_FILE = "num.txt"
START_TIME = time.time()

# Yota API Endpoints
HOST = "my.yota.ru"
BASE_AUTH_URL = f"https://my.yota.ru/selfcare/api/v1/auth"
BASE_URL_TEMPLATE = "https://my.yota.ru/selfcare/api/v1/product/mobile"

# Задержки
REQUEST_DELAY = 1.8  # Не ставьте слишком мало, чтобы не забанили
RATE_LIMIT_TIMEOUT = 5 # В минутах

FILE_LOCK = threading.Lock()
TOKENS_LOCK = threading.Lock()
UNIQUE_NUMBERS = set()
TOKENS_DATA = {}

# --- СЛУЖЕБНЫЕ ФУНКЦИИ ---

def load_existing_numbers():
    if not os.path.exists(NUM_FILE): return
    with FILE_LOCK:
        try:
            with open(NUM_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    num = line.strip()
                    if num: UNIQUE_NUMBERS.add(num)
            print(f"> Загружено из базы: {len(UNIQUE_NUMBERS)} номеров")
        except Exception as e:
            print(f"> Ошибка загрузки базы: {e}")

def save_numbers(numbers):
    if not numbers: return 0
    new_count = 0
    with FILE_LOCK:
        to_save = []
        for n in numbers:
            clean_n = "".join(filter(str.isdigit, str(n)))
            if clean_n and clean_n not in UNIQUE_NUMBERS:
                UNIQUE_NUMBERS.add(clean_n)
                to_save.append(clean_n)
                new_count += 1
        if to_save:
            with open(NUM_FILE, "a", encoding="utf-8") as f:
                for n in to_save: f.write(n + "\n")
    return new_count

def custom_log(msisdn, mask, found_count, msg=""):
    elapsed = str(datetime.timedelta(seconds=int(time.time() - START_TIME)))
    status = f"Найдено: {found_count}" if found_count > 0 else "Пусто"
    if msg: status = msg
    print(f"[{elapsed}] | Аккаунт: {msisdn} | Маска: {mask} | {status}")

# --- ЛОГИКА ТОКЕНОВ ---

def save_tokens_to_file():
    with TOKENS_LOCK:
        with open(TOKENS_FILE, 'w', encoding='utf-8') as f:
            for msisdn, data in TOKENS_DATA.items():
                f.write(f"{msisdn}:{data['access']}:{data['refresh']}\n")

def load_tokens():
    global TOKENS_DATA
    if not os.path.exists(TOKENS_FILE): return {}
    with TOKENS_LOCK:
        with open(TOKENS_FILE, 'r') as f:
            for line in f:
                p = line.strip().split(':')
                if len(p) >= 3:
                    TOKENS_DATA[p[0]] = {'access': p[1], 'refresh': p[2]}
    return TOKENS_DATA

def refresh_yota_token(msisdn, proxy=None):
    """Обновление access_token через refresh_token"""
    data = TOKENS_DATA.get(msisdn)
    if not data or not data.get('refresh'): return False
    
    url = f"{BASE_AUTH_URL}/refresh"
    payload = {"refreshToken": data['refresh']}
    headers = {"User-Agent": "Yota/2.33.1 (iPhone; iOS 16.0)", "Host": HOST}
    
    try:
        proxies = {"http": proxy, "https": proxy} if proxy else None
        r = requests.post(url, json=payload, headers=headers, proxies=proxies, impersonate="chrome110")
        if r.status_code == 200:
            res = r.json()
            with TOKENS_LOCK:
                TOKENS_DATA[msisdn] = {'access': res['accessToken'], 'refresh': res['refreshToken']}
            save_tokens_to_file()
            return True
    except: pass
    return False

import time
import threading
import random
import datetime
from curl_cffi import requests
import json
import re
import os

# === КОНФИГУРАЦИЯ ===
TOKENS_FILE = "tokens.txt"
PROXY_FILE = "proxy.txt"
NUM_FILE = "num.txt"
START_TIME = time.time()

# Yota API Endpoints
HOST = "my.yota.ru"
BASE_AUTH_URL = f"https://{HOST}/selfcare/api/v1/auth"
BASE_URL_TEMPLATE = "https://my.yota.ru/selfcare/api/v1/subscribers/{msisdn}/change-number/list"

# Задержки
REQUEST_DELAY = 1.8  # Не ставьте слишком мало, чтобы не забанили
RATE_LIMIT_TIMEOUT = 5 # В минутах

FILE_LOCK = threading.Lock()
TOKENS_LOCK = threading.Lock()
UNIQUE_NUMBERS = set()
TOKENS_DATA = {}

# --- СЛУЖЕБНЫЕ ФУНКЦИИ ---

def load_existing_numbers():
    if not os.path.exists(NUM_FILE): return
    with FILE_LOCK:
        try:
            with open(NUM_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    num = line.strip()
                    if num: UNIQUE_NUMBERS.add(num)
            print(f"> Загружено из базы: {len(UNIQUE_NUMBERS)} номеров")
        except Exception as e:
            print(f"> Ошибка загрузки базы: {e}")

def save_numbers(numbers):
    if not numbers: return 0
    new_count = 0
    with FILE_LOCK:
        to_save = []
        for n in numbers:
            clean_n = "".join(filter(str.isdigit, str(n)))
            if clean_n and clean_n not in UNIQUE_NUMBERS:
                UNIQUE_NUMBERS.add(clean_n)
                to_save.append(clean_n)
                new_count += 1
        if to_save:
            with open(NUM_FILE, "a", encoding="utf-8") as f:
                for n in to_save: f.write(n + "\n")
    return new_count

def custom_log(msisdn, mask, found_count, msg=""):
    elapsed = str(datetime.timedelta(seconds=int(time.time() - START_TIME)))
    status = f"Найдено: {found_count}" if found_count > 0 else "Пусто"
    if msg: status = msg
    print(f"[{elapsed}] | Аккаунт: {msisdn} | Маска: {mask} | {status}")

# --- ЛОГИКА ТОКЕНОВ ---

def save_tokens_to_file():
    with TOKENS_LOCK:
        with open(TOKENS_FILE, 'w', encoding='utf-8') as f:
            for msisdn, data in TOKENS_DATA.items():
                f.write(f"{msisdn}:{data['access']}:{data['refresh']}\n")

def load_tokens():
    global TOKENS_DATA
    if not os.path.exists(TOKENS_FILE): return {}
    with TOKENS_LOCK:
        with open(TOKENS_FILE, 'r') as f:
            for line in f:
                p = line.strip().split(':')
                if len(p) >= 3:
                    TOKENS_DATA[p[0]] = {'access': p[1], 'refresh': p[2]}
    return TOKENS_DATA

def refresh_yota_token(msisdn, proxy=None):
    """Обновление access_token через refresh_token"""
    data = TOKENS_DATA.get(msisdn)
    if not data or not data.get('refresh'): return False
    
    url = f"{BASE_AUTH_URL}/refresh"
    payload = {"refreshToken": data['refresh']}
    headers = {"User-Agent": "Yota/2.33.1 (iPhone; iOS 16.0)", "Host": HOST}
    
    try:
        proxies = {"http": proxy, "https": proxy} if proxy else None
        r = requests.post(url, json=payload, headers=headers, proxies=proxies, impersonate="chrome110")
        if r.status_code == 200:
            res = r.json()
            with TOKENS_LOCK:
                TOKENS_DATA[msisdn] = {'access': res['accessToken'], 'refresh': res['refreshToken']}
            save_tokens_to_file()
            return True
    except: pass
    return False

def interactive_login():
    """Сбор токена через SMS прямо в консоли"""
    print("\n--- ДОБАВЛЕНИЕ НОВОГО АККАУНТА YOTA ---")
    msisdn = input("Введите номер (79xxxxxxxxx): ").strip()
    headers = {"Content-Type": "application/json", "User-Agent": "Yota/2.33.1 (iPhone; iOS 16.0)"}
    
    try:
        # 1. Отправка SMS
        r = requests.post(f"{BASE_AUTH_URL}/sms/send", json={"msisdn": msisdn}, headers=headers)
        if r.status_code != 200:
            print(f"Ошибка отправки SMS: {r.text}"); return
        
        code = input(f"Введите код из SMS для {msisdn}: ").strip()
        
        # 2. Проверка кода и получение токенов
        r = requests.post(f"{BASE_AUTH_URL}/sms/verify", json={"msisdn": msisdn, "code": code}, headers=headers)
        if r.status_code == 200:
            res = r.json()
            with TOKENS_LOCK:
                TOKENS_DATA[msisdn] = {'access': res['accessToken'], 'refresh': res['refreshToken']}
            save_tokens_to_file()
            print("Успешно! Аккаунт добавлен.")
        else:
            print(f"Ошибка кода: {r.text}")
    except Exception as e:
        print(f"Ошибка сети: {e}")

# --- ПАРСИНГ ---

def get_yota_numbers(session, msisdn, mask, proxy):
    access = TOKENS_DATA.get(msisdn, {}).get('access')
    url = BASE_URL_TEMPLATE.format(msisdn=msisdn)
    headers = {
        "Authorization": f"Bearer {access}",
        "User-Agent": "Yota/2.33.1 (iPhone; iOS 16.0)",
        "X-App-Version": "2.33.1"
    }
    try:
        proxies = {"http": proxy, "https": proxy} if proxy else None
        r = session.get(url, params={"mask": mask, "limit": 50}, headers=headers, proxies=proxies, timeout=10)
        
        if r.status_code == 200:
            data = r.json()
            items = data.get('numbers', []) or data.get('items', [])
            return [i.get('msisdn') for i in items if isinstance(i, dict)]
        elif r.status_code == 401:
            return "REFRESH_NEEDED"
        elif r.status_code == 429:
            return "RATE_LIMIT"
    except: pass
    return []

def worker(msisdn, proxy):
    session = requests.Session(impersonate="chrome110")
    masks = ["000", "777", "888", "999", "123", "555", "00", "11"]
    
    while True:
        mask = random.choice(masks)
        res = get_yota_numbers(session, msisdn, mask, proxy)
        
        if res == "REFRESH_NEEDED":
            if not refresh_yota_token(msisdn, proxy):
                print(f"[!] Аккаунт {msisdn} требует ручного перезахода (Refresh не удался)")
                break
            continue
        elif res == "RATE_LIMIT":
            custom_log(msisdn, mask, 0, f"Лимит запросов. Спим {RATE_LIMIT_TIMEOUT} мин.")
            time.sleep(RATE_LIMIT_TIMEOUT * 60)
            continue
            
        new_count = save_numbers(res)
        custom_log(msisdn, mask, len(res))
        time.sleep(REQUEST_DELAY)

# --- ГЛАВНЫЙ ЦИКЛ ---

def main():
    print("\n1. Запустить сбор номеров")
    print("2. Добавить новый аккаунт (вход по SMS)")
    mode = input("\nВыберите режим: ")

    if mode == "2":
        interactive_login()
        return

    load_existing_numbers()
    tokens = load_tokens()
    
    if not tokens:
        print("Аккаунты не найдены. Сначала добавьте аккаунт (пункт 2).")
        return

    # Загрузка прокси
    proxies = []
    if os.path.exists(PROXY_FILE):
        with open(PROXY_FILE, "r") as f:
            proxies = [l.strip() for l in f if l.strip()]

    print(f"Запуск потоков для {len(tokens)} аккаунтов...")
    threads = []
    for i, msisdn in enumerate(tokens.keys()):
        px = proxies[i % len(proxies)] if proxies else None
        t = threading.Thread(target=worker, args=(msisdn, px), daemon=True)
        t.start()
        threads.append(t)

    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        print("\nОстановка...")

if __name__ == "__main__":
    main()
# --- ПАРСИНГ ---

def get_yota_numbers(session, msisdn, mask, proxy):
    access = TOKENS_DATA.get(msisdn, {}).get('access')
    url = BASE_URL_TEMPLATE.format(msisdn=msisdn)
    headers = {
        "Authorization": f"Bearer {access}",
        "User-Agent": "Yota/2.33.1 (iPhone; iOS 16.0)",
        "X-App-Version": "2.33.1"
    }
    try:
        proxies = {"http": proxy, "https": proxy} if proxy else None
        r = session.get(url, params={"mask": mask, "limit": 50}, headers=headers, proxies=proxies, timeout=10)
        
        if r.status_code == 200:
            data = r.json()
            items = data.get('numbers', []) or data.get('items', [])
            return [i.get('msisdn') for i in items if isinstance(i, dict)]
        elif r.status_code == 401:
            return "REFRESH_NEEDED"
        elif r.status_code == 429:
            return "RATE_LIMIT"
    except: pass
    return []

def worker(msisdn, proxy):
    session = requests.Session(impersonate="chrome110")
    masks = ["000", "777", "888", "999", "123", "555", "00", "11"]
    
    while True:
        mask = random.choice(masks)
        res = get_yota_numbers(session, msisdn, mask, proxy)
        
        if res == "REFRESH_NEEDED":
            if not refresh_yota_token(msisdn, proxy):
                print(f"[!] Аккаунт {msisdn} требует ручного перезахода (Refresh не удался)")
                break
            continue
        elif res == "RATE_LIMIT":
            custom_log(msisdn, mask, 0, f"Лимит запросов. Спим {RATE_LIMIT_TIMEOUT} мин.")
            time.sleep(RATE_LIMIT_TIMEOUT * 60)
            continue
            
        new_count = save_numbers(res)
        custom_log(msisdn, mask, len(res))
        time.sleep(REQUEST_DELAY)

# --- ГЛАВНЫЙ ЦИКЛ ---

def main():
    print("\n1. Запустить сбор номеров")
    print("2. Добавить новый аккаунт (вход по SMS)")
    mode = input("\nВыберите режим: ")

    if mode == "2":
        interactive_login()
        return

    load_existing_numbers()
    tokens = load_tokens()
    
    if not tokens:
        print("Аккаунты не найдены. Сначала добавьте аккаунт (пункт 2).")
        return

    # Загрузка прокси
    proxies = []
    if os.path.exists(PROXY_FILE):
        with open(PROXY_FILE, "r") as f:
            proxies = [l.strip() for l in f if l.strip()]

    print(f"Запуск потоков для {len(tokens)} аккаунтов...")
    threads = []
    for i, msisdn in enumerate(tokens.keys()):
        px = proxies[i % len(proxies)] if proxies else None
        t = threading.Thread(target=worker, args=(msisdn, px), daemon=True)
        t.start()
        threads.append(t)

    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        print("\nОстановка...")

if __name__ == "__main__":
    main()