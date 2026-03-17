import time
import threading
import random
import datetime
from curl_cffi import requests
import json
import re

TOKENS_FILE = "tokens.txt"
PROXY_FILE = "proxy.txt"
START_TIME = time.time()

COOLING_TIME = 3

MAX_ERRORS_BEFORE_CD = 50
ERROR_COOLING_TIME = 3

REQUEST_DELAY = 1.5

RATE_LIMIT_TIMEOUT = 3

MAX_REQUESTS_BEFORE_TOKEN_REFRESH = 600

SSO_TOKEN_URL = "https://sso.t2.ru/auth/realms/tele2-b2c/protocol/openid-connect/token"

BASE_URL_TEMPLATE = "https://api.t2.ru/api/lk-b2c/subscribers/{msisdn}/changenumber/numbers"

FILE_LOCK = threading.Lock()
TOKENS_LOCK = threading.Lock()
UNIQUE_NUMBERS = set()

TOKENS_DATA = {}

def load_existing_numbers():
    try:
        with open("num.txt", "r", encoding="utf-8") as f:
            for line in f:
                number = line.strip()
                if number:
                    UNIQUE_NUMBERS.add(number)
        print(f"> загружено существующих номеров: {len(UNIQUE_NUMBERS)}")
    except FileNotFoundError:
        print("> num.txt не найден, начинаем с нуля")

def save_numbers(numbers):
    if not numbers:
        return 0
    
    new_count = 0
    with FILE_LOCK:
        new_numbers = []
        for number in numbers:
            if number not in UNIQUE_NUMBERS:
                UNIQUE_NUMBERS.add(number)
                new_numbers.append(number)
                new_count += 1
        
        if new_numbers:
            with open("num.txt", "a", encoding="utf-8") as f:
                for number in new_numbers:
                    f.write(number + "\n")
    
    return new_count

def custom_log(msisdn, mask, found_count, request_num=False, total_requests=False, timeout=False, error_msg=""):
    elapsed_time = time.time() - START_TIME
    time_str = str(datetime.timedelta(seconds=int(elapsed_time)))
    
    log_msg = f"[{time_str}] > лк: {msisdn} | маска: {mask:0>4} | найдено номеров: {found_count}"

    if request_num and total_requests:
        log_msg += f" | запросы {request_num}/{total_requests}"

    if error_msg:
        log_msg += f" | {error_msg}"
    
    if timeout:
        log_msg += f" -> таймаут {timeout} минут"
    
    print(log_msg)

def load_tokens():
    global TOKENS_DATA
    tokens_map = {}
    try:
        with open(TOKENS_FILE, 'r') as f:
            for line in f:
                parts = line.strip().split(':')
                if len(parts) >= 2:
                    msisdn = parts[0]
                    access_token = parts[1]
                    refresh_token = parts[2] if len(parts) >= 3 else ""
                    
                    tokens_map[msisdn] = access_token
                    
                    with TOKENS_LOCK:
                        TOKENS_DATA[msisdn] = {
                            'access': access_token,
                            'refresh': refresh_token
                        }
        return tokens_map
    except FileNotFoundError:
        print(f"Файл {TOKENS_FILE} не найден.")
        return {}


def save_tokens():
    with TOKENS_LOCK:
        try:
            with open(TOKENS_FILE, 'w', encoding='utf-8') as f:
                for msisdn, data in TOKENS_DATA.items():
                    access = data.get('access', '')
                    refresh = data.get('refresh', '')
                    f.write(f"{msisdn}:{access}:{refresh}\n")
        except Exception as e:
            print(f"> ошибка сохранения токенов: {e}")


def refresh_token(msisdn, refresh_token_value, proxy_manager):
    if not refresh_token_value:
        print(f"> лк {msisdn}: нет refresh token, пропускаем обновление")
        return None, None
    
    client_ids = ['android-app', 'digital-suite-web-app']
    
    for client_id in client_ids:
        url = f"{SSO_TOKEN_URL}?msisdn={msisdn}&action=refresh"
        
        body = f"refresh_token={refresh_token_value}&grant_type=refresh_token&client_id={client_id}"
        
        max_proxy_retries = 3
        for proxy_attempt in range(max_proxy_retries):
            current_proxy = proxy_manager.get_random_proxy() if proxy_manager else None
            
            headers = {
                'X-API-Version': '1',
                'Tele2-User-Agent': generate_tele2_user_agent(),
                'Content-Type': 'application/x-www-form-urlencoded',
                'Accept-Encoding': 'gzip',
                'User-Agent': 'okhttp/4.12.0'
            }
            
            try:
                response = requests.post(
                    url,
                    headers=headers,
                    data=body,
                    proxies=current_proxy,
                    timeout=5,
                    impersonate="safari15_3"
                )
                
                response_text = response.text
                
                if response.status_code != 200 or "error" in response_text.lower():
                    print(f"> лк {msisdn}: ответ API (client_id={client_id}): {response_text[:200]}...")
                
                if "Invalid client credentials" in response_text:
                    break
                
                if "Invalid refresh token" in response_text:
                    print(f"> лк {msisdn}: невалидный refresh token (client_id={client_id})")
                    break
                
                if "UNAUTHORIZED" in response_text:
                    print(f"> лк {msisdn}: аккаунт заблокирован (UNAUTHORIZED)")
                    return None, None
                
                if "User disabled" in response_text:
                    print(f"> лк {msisdn}: аккаунт заблокирован (User disabled)")
                    return None, None
                
                if "Offline user session not found" in response_text:
                    print(f"> лк {msisdn}: Offline user session not found")
                    return None, None
                
                new_access = None
                new_refresh = None
                
                access_match = re.search(r'"access_token":"([^"]+)"', response_text)
                if access_match:
                    new_access = access_match.group(1)
                
                refresh_match = re.search(r'"refresh_token":"([^"]+)"', response_text)
                if refresh_match:
                    new_refresh = refresh_match.group(1)
                
                if new_access and new_refresh:
                    with TOKENS_LOCK:
                        TOKENS_DATA[msisdn] = {
                            'access': new_access,
                            'refresh': new_refresh
                        }
                    
                    save_tokens()
                    
                    print(f"> лк {msisdn}: токен успешно обновлен (client_id={client_id})")
                    return new_access, new_refresh
                
                break
                    
            except Exception as e:
                error_str = str(e)
                proxy_errors = ["connection was reset", "timed out", "Recv failure", "connection closed abruptly", 
                               "curl: (56)", "Connection refused", "Could not resolve", "SSL", "CONNECT",
                               "Connection timed out"]
                
                if any(err in error_str for err in proxy_errors):
                    if proxy_attempt < max_proxy_retries - 1:
                        print(f"> лк {msisdn}: ошибка прокси при обновлении токена (попытка {proxy_attempt + 1}/{max_proxy_retries}), пробую другой прокси...")
                        continue
                    else:
                        print(f"> лк {msisdn}: ошибка обновления токена (client_id={client_id}): {error_str}")
                        break
                else:
                    print(f"> лк {msisdn}: ошибка обновления токена (client_id={client_id}): {e}")
                    break
    
    print(f"> лк {msisdn}: не удалось обновить токен ни с одним client_id")
    return None, None


def update_all_tokens(proxy_manager):
    print(f"\n> обновление токенов...\n")
    
    updated_count = 0
    failed_count = 0
    
    with TOKENS_LOCK:
        msisdn_list = list(TOKENS_DATA.keys())
    
    for msisdn in msisdn_list:
        with TOKENS_LOCK:
            token_data = TOKENS_DATA.get(msisdn, {})
            refresh_token_value = token_data.get('refresh', '')
        
        if refresh_token_value:
            print(f"> лк {msisdn}: обновляем токен...")
            
            max_retries = 3
            success = False
            
            for attempt in range(max_retries):
                new_access, new_refresh = refresh_token(msisdn, refresh_token_value, proxy_manager)
                if new_access:
                    updated_count += 1
                    success = True
                    break
                else:
                    if attempt < max_retries - 1:
                        print(f"> лк {msisdn}: попытка {attempt + 1}/{max_retries} не удалась, пробую еще раз...")
                        time.sleep(1)
            
            if not success:
                failed_count += 1
        else:
            print(f"> лк {msisdn}: нет refresh token")
            failed_count += 1
        
        time.sleep(0.5)
    
    print(f"\n> обновлено: {updated_count}, ошибок: {failed_count}")
    return updated_count

def get_proxies_from_file():
    try:
        print("> загружаем прокси из proxy.txt")
        with open(PROXY_FILE, 'r', encoding='utf-8') as f:
            raw_proxies = [p.strip() for p in f.readlines() if p.strip()]
        
        proxies = []
        for p in raw_proxies:
            parsed = parse_proxy(p)
            if parsed:
                proxies.append(parsed)
        
        print(f"> получено {len(proxies)} прокси")
        return proxies
    except FileNotFoundError:
        print(f"> файл {PROXY_FILE} не найден")
        return []
    except Exception as e:
        print(f"> ошибка при загрузке прокси: {e}")
        return []

def check_proxy(proxy_url):
    proxy_dict = {
        'http': proxy_url,
        'https': proxy_url
    }
    
    try:
        response = requests.get(
            'http://ip-api.com/json/',
            proxies=proxy_dict,
            timeout=2,
            impersonate="safari15_3"
        )
        if response.status_code == 200:
            return True
    except:
        pass
    return False

def get_random_working_proxy(proxy_list):
    if not proxy_list:
        return None
    
    shuffled_proxies = proxy_list.copy()
    random.shuffle(shuffled_proxies)
    
    for proxy_url in shuffled_proxies:
        display_proxy = proxy_url.split('@')[-1] if '@' in proxy_url else proxy_url.replace('http://', '')
        print(f"> проверяю прокси {display_proxy}...")
        if check_proxy(proxy_url):
            print(f"> прокси {display_proxy} - ворк")
            return proxy_url
        else:
            print(f"> прокси {display_proxy} - не ворк")
    
    return None

def auth_requests():
    proxy_list = get_proxies_from_file()
    
    if not proxy_list:
        print("> не удалось получить прокси, продолжить без прокси? (да/нет)")
        choice = input("> ").strip().lower()
        if choice != 'да':
            print("> выход...")
            return
    
    while True:
        phone_number = input("\n> введи номер с 7 или 'exit' для выхода: ").strip()
        
        if phone_number.lower() == 'exit':
            break
        
        proxies = None
        if proxy_list:
            working_proxy = get_random_working_proxy(proxy_list)
            if working_proxy:
                proxies = {
                    'http': working_proxy,
                    'https': working_proxy
                }
                display_proxy = working_proxy.split('@')[-1] if '@' in working_proxy else working_proxy.replace('http://', '')
                print(f"> использую прокси: {display_proxy}")
            else:
                print("> не найдено рабочих прокси, использую прямое подключение")
        else:
            print("> использую прямое подключение (без прокси)")
            
        validation_url = f"https://api.t2.ru/api/validation/number/{phone_number}"
        
        headers_validation = {
            'Host': 'api.t2.ru',
            'Content-Type': 'text/plain',
            'X-API-Version': '1',
            'User-Agent': 'tele2-selfcare/6558 CFNetwork/3826.400.120 Darwin/24.3.0',
            'Connection': 'keep-alive',
            'Accept': '*/*',
            'Accept-Language': 'ru',
            'Tele2-User-Agent': generate_tele2_user_agent(),
            'Accept-Encoding': 'deflate, gzip'
        }
        
        post_data = '{"sender":"Tele2"}'
        
        max_sms_retries = 3
        sms_sent = False
        
        for sms_attempt in range(max_sms_retries):
            if proxy_list and sms_attempt > 0:
                working_proxy = get_random_working_proxy(proxy_list)
                if working_proxy:
                    proxies = {
                        'http': working_proxy,
                        'https': working_proxy
                    }
                    display_proxy = working_proxy.split('@')[-1] if '@' in working_proxy else working_proxy.replace('http://', '')
                    print(f"> пробую другой прокси: {display_proxy}")
            
            try:
                validation_response = requests.post(
                    validation_url, 
                    headers=headers_validation, 
                    data=post_data,
                    proxies=proxies,
                    timeout=5,
                    impersonate="safari15_3"
                )
                print(f"> статус для лк: {validation_response.status_code}")
                sms_sent = True
                break
                
            except Exception as e:
                error_str = str(e)
                proxy_errors = ["connection was reset", "timed out", "Recv failure", "connection closed abruptly", 
                               "curl: (56)", "Connection refused", "Could not resolve", "SSL", "CONNECT",
                               "Connection timed out"]
                
                if any(err in error_str for err in proxy_errors):
                    if sms_attempt < max_sms_retries - 1:
                        print(f"> ошибка прокси при отправке SMS (попытка {sms_attempt + 1}/{max_sms_retries}), пробую другой прокси...")
                        continue
                    else:
                        print(f"> не удалось отправить SMS после {max_sms_retries} попыток: {e}")
                        break
                else:
                    print(f"> ошибка: {e}")
                    break
        
        if not sms_sent:
            print("> не удалось отправить SMS, пропускаем номер")
            continue
        
        password = input("> введи sms: ")
        
        auth_url = "https://sso.t2.ru/auth/realms/tele2-b2c/protocol/openid-connect/token"
        params = {
            'action': 'auth',
            'msisdn': phone_number,
            'authType': 'sms'
        }
        
        data = {
            'password': password,
            'grant_type': 'password',
            'password_type': 'sms_code',
            'username': phone_number,
            'client_id': 'android-app'
        }
        
        headers_auth = {
            'Host': 'sso.t2.ru',
            'Content-Type': 'application/x-www-form-urlencoded',
            'User-Agent': 'tele2-selfcare/6558 CFNetwork/3826.400.120 Darwin/24.3.0',
            'Connection': 'keep-alive',
            'Accept': '*/*',
            'Accept-Language': 'ru',
            'Tele2-User-Agent': generate_tele2_user_agent(),
            'Accept-Encoding': 'deflate, gzip'
        }
        
        try:
            auth_response = requests.post(
                auth_url, 
                params=params, 
                data=data, 
                headers=headers_auth,
                proxies=proxies,
                timeout=5,
                impersonate="safari15_3"
            )
            
            access_token = None
            refresh_token_val = None
            
            try:
                response_json = auth_response.json()
                
                if 'access_token' in response_json:
                    access_token = response_json['access_token']
                    refresh_token_val = response_json.get('refresh_token', '')
                    print(f"> получил токены для лк {phone_number}")
                else:
                    response_text = auth_response.text
                    access_match = re.search(r'"access_token":"([^"]+)"', response_text)
                    refresh_match = re.search(r'"refresh_token":"([^"]+)"', response_text)
                    if access_match:
                        access_token = access_match.group(1)
                        refresh_token_val = refresh_match.group(1) if refresh_match else ''
                        print(f"> получил токены для лк {phone_number}")
                    else:
                        print(f"> не получил токены для лк {phone_number}")
                        continue
                        
            except json.JSONDecodeError:
                response_text = auth_response.text
                access_match = re.search(r'"access_token":"([^"]+)"', response_text)
                refresh_match = re.search(r'"refresh_token":"([^"]+)"', response_text)
                if access_match:
                    access_token = access_match.group(1)
                    refresh_token_val = refresh_match.group(1) if refresh_match else ''
                    print(f"> получил токены для лк {phone_number}")
                else:
                    print(f"> не получил токены для лк {phone_number}")
                    continue
            
            with open(TOKENS_FILE, 'a', encoding='utf-8') as f:
                f.write(f"{phone_number}:{access_token}:{refresh_token_val}\n")
            
            print(f"> токены для лк {phone_number} записаны в файл {TOKENS_FILE}")
            
        except Exception as e:
            print(f"> ошибка: {e}")
            continue


def parse_proxy(raw_proxy):
    raw_proxy = raw_proxy.strip()
    if not raw_proxy:
        return None
    
    protocol = "http"
    proxy_part = raw_proxy
    
    if raw_proxy.startswith("http://"):
        protocol = "http"
        proxy_part = raw_proxy[7:]
    elif raw_proxy.startswith("https://"):
        protocol = "https"
        proxy_part = raw_proxy[8:]
    elif raw_proxy.startswith("socks5://"):
        protocol = "socks5"
        proxy_part = raw_proxy[9:]
    
    if "@" in proxy_part:
        return f"{protocol}://{proxy_part}"
    
    parts = proxy_part.split(":")
    
    if len(parts) == 4:
        host, port, username, password = parts
        return f"{protocol}://{username}:{password}@{host}:{port}"
    elif len(parts) == 2:
        host, port = parts
        return f"{protocol}://{host}:{port}"
    elif len(parts) == 3:
        host, port, username = parts
        return f"{protocol}://{username}@{host}:{port}"
    else:
        return f"{protocol}://{proxy_part}"


class ProxyManager:
    def __init__(self):
        self._lock = threading.Lock()
        self.proxies = []
        self.last_update = 0

    def update_proxies(self, force=False):
        with self._lock:
            if not force and time.time() - self.last_update < 60:
                return

            try:
                with open(PROXY_FILE, 'r', encoding='utf-8') as f:
                    raw_proxies = [p.strip() for p in f.readlines() if p.strip()]
                
                new_proxies = []
                
                for p in raw_proxies:
                    parsed = parse_proxy(p)
                    if parsed:
                        new_proxies.append(parsed)
                
                if new_proxies:
                    self.proxies = new_proxies
                    self.last_update = time.time()
                    print(f"> загружено прокси: {len(new_proxies)}")
                else:
                    print("> файл proxy.txt пустой")
            except FileNotFoundError:
                print(f"!!! Файл {PROXY_FILE} не найден")
                print("> ВНИМАНИЕ: Работа БЕЗ прокси (напрямую)")
            except Exception as e:
                print(f"!!! Ошибка при загрузке прокси: {e}")
                print("> ВНИМАНИЕ: Работа БЕЗ прокси (напрямую)")

    def get_random_proxy(self):
        with self._lock:
            if not self.proxies:
                return None
            
            proxy_url = random.choice(self.proxies)
            return {'http': proxy_url, 'https': proxy_url}


def generate_request_id():
    return f"{''.join(random.choices('0123456789abcdef', k=8))}-{''.join(random.choices('0123456789abcdef', k=4))}-{''.join(random.choices('0123456789abcdef', k=4))}-{''.join(random.choices('0123456789abcdef', k=4))}-{''.join(random.choices('0123456789abcdef', k=12))}"

def generate_user_local_time():
    now = datetime.datetime.now()
    return now.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + now.strftime('%z')

def generate_random_mask():
    length = random.randint(2, 4)
    mask = ''.join(random.choice('0123456789') for _ in range(length))
    return mask

def generate_tele2_user_agent():
    app_versions = [
        '5.10.0', '5.11.0', '5.12.0', '5.13.0', '5.14.0', '5.15.0',
        '6.0.0', '6.1.0', '6.5.0', '6.10.0', '6.15.0', '6.20.0', '6.22.0', '6.25.0'
    ]
    
    # Случайный выбор между iOS и Android
    is_ios = random.choice([True, False])
    
    if is_ios:
        # iPhone устройства
        device_models = [
            'iPhone11', 'iPhone12', 'iPhone12Pro', 'iPhone12ProMax',
            'iPhone13', 'iPhone13Pro', 'iPhone13ProMax',
            'iPhone14', 'iPhone14Pro', 'iPhone14ProMax',
            'iPhone15', 'iPhone15Pro', 'iPhone15ProMax'
        ]
        
        os_versions = [
            '15.0', '15.1', '15.2', '15.3', '15.4', '15.5', '15.6',
            '16.0', '16.1', '16.2', '16.3', '16.4', '16.5', '16.6',
            '17.0', '17.1', '17.2', '17.3', '17.4', '17.5',
            '18.0', '18.1', '18.2', '18.3'
        ]
        
        app_version = random.choice(app_versions)
        device_model = random.choice(device_models)
        os_version = random.choice(os_versions)
        
        store_suffix = '_appstore' if random.random() > 0.3 else ''
        
        return f'\"mytele2-app/{app_version}{store_suffix}\";\"{device_model}\";\"iOS/{os_version}\"'
    
    else:
        # Android устройства
        device_models = [
            'SamsungGalaxyS21', 'SamsungGalaxyS22', 'SamsungGalaxyS23', 'SamsungGalaxyS24',
            'SamsungGalaxyA52', 'SamsungGalaxyA53', 'SamsungGalaxyA54',
            'XiaomiRedmiNote11', 'XiaomiRedmiNote12', 'XiaomiRedmiNote13',
            'Xiaomi12', 'Xiaomi13', 'Xiaomi14',
            'PocoX5', 'PocoX6', 'PocoF5',
            'OnePlus9', 'OnePlus10', 'OnePlus11',
            'GooglePixel6', 'GooglePixel7', 'GooglePixel8'
        ]
        
        os_versions = [
            '11', '12', '13', '14', '15'
        ]
        
        app_version = random.choice(app_versions)
        device_model = random.choice(device_models)
        os_version = random.choice(os_versions)
        
        return f'\"mytele2-app/{app_version}\";\"{device_model}\";\"Android/{os_version}\"'


def worker_thread(msisdn, initial_token, global_proxy_manager, mask_mode, requests_before_cd, cooling_minutes):
    current_token = initial_token
    
    request_counter = 0
    total_request_counter = 0
    error_counter = 0
    total_found = 0
    consecutive_429_count = 0
    consecutive_proxy_errors = 0
    
    if mask_mode == 1:
        mask = 1
    else:
        mask = generate_random_mask()
    
    while True:
        if total_request_counter >= MAX_REQUESTS_BEFORE_TOKEN_REFRESH:
            print(f"> лк {msisdn}: достигнуто {total_request_counter} запросов, обновляем токен...")
            
            with TOKENS_LOCK:
                refresh_token_value = TOKENS_DATA.get(msisdn, {}).get('refresh', '')
            
            if refresh_token_value:
                new_access, new_refresh = refresh_token(msisdn, refresh_token_value, global_proxy_manager)
                if new_access:
                    current_token = new_access
                    total_request_counter = 0
                    print(f"> лк {msisdn}: токен обновлен")
                else:
                    print(f"> лк {msisdn}: не удалось обновить токен, продолжаем со старым")
            else:
                print(f"> лк {msisdn}: нет refresh token")
        
        if error_counter >= MAX_ERRORS_BEFORE_CD:
            custom_log(msisdn, mask, total_found, request_counter + 1, requests_before_cd, 
                      timeout=ERROR_COOLING_TIME)
            time.sleep(ERROR_COOLING_TIME * 60)
            error_counter = 0
        
        if request_counter >= requests_before_cd:
            custom_log(msisdn, mask, total_found, request_counter + 1, requests_before_cd, 
                      timeout=cooling_minutes)
            time.sleep(cooling_minutes * 60)
            request_counter = 0
        
        time.sleep(REQUEST_DELAY)
        
        base_url = BASE_URL_TEMPLATE.format(msisdn=msisdn)
        
        headers = {
            'X-API-Version': '1',
            'Authorization': f'Bearer {current_token}',
            'x-request-id': generate_request_id(),
            'Accept': 'application/json, text/plain, */*',
            'x-user-local-time': generate_user_local_time(),
            'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7',
            'Tele2-User-Agent': generate_tele2_user_agent(),
            'User-Agent': "tele2-selfcare/7049 CFNetwork/1498.700.2 Darwin/23.6.0"
        }
        
        url = base_url
        params = {
            "category": 1,
            "mask": mask
        }
        
        max_proxy_retries = 3
        for proxy_attempt in range(max_proxy_retries):
            current_proxy = global_proxy_manager.get_random_proxy()
            
            try:
                response = requests.get(
                    url, 
                    headers=headers, 
                    params=params,
                    proxies=current_proxy,
                    timeout=5,
                    impersonate="safari15_3"
                )
                
                break
                
            except Exception as e:
                error_str = str(e)
                proxy_errors = ["connection was reset", "timed out", "Recv failure", "connection closed abruptly", "curl: (56)", "Connection refused", "Could not resolve", "SSL", "CONNECT"]
                
                if any(err in error_str for err in proxy_errors):
                    if proxy_attempt < max_proxy_retries - 1:
                        continue
                    else:
                        response = None
                        break
                else:
                    print(f"> лк {msisdn} | {mask:0>4}: ошибка запросика: {error_str[:100]}")
                    response = None
                    break
        else:
            response = None
        
        if response is None:
            consecutive_proxy_errors += 1
            if consecutive_proxy_errors >= 10:
                print(f"> лк {msisdn}: много ошибок прокси подряд, пауза 5 сек...")
                time.sleep(5)
                consecutive_proxy_errors = 0
            if mask_mode == 1:
                mask = (mask % 9999) + 1
            else:
                mask = generate_random_mask()
            continue
        
        consecutive_proxy_errors = 0
            
        if response.status_code == 429:
            consecutive_429_count += 1
            print(f"> блядство (429) #{consecutive_429_count} | лк: {msisdn} | таймаут {RATE_LIMIT_TIMEOUT} сек")
            error_counter += 1
            
            if consecutive_429_count >= 5:
                print(f"> лк {msisdn}: много 429 подряд ({consecutive_429_count}), таймаут 1 минута")
                time.sleep(60)
                consecutive_429_count = 0
            else:
                time.sleep(RATE_LIMIT_TIMEOUT)
            continue
        else:
            consecutive_429_count = 0
        
        if response.status_code == 401:
            print(f"> лк {msisdn}: 401 ошибка, пробуем обновить токен...")
            
            with TOKENS_LOCK:
                refresh_token_value = TOKENS_DATA.get(msisdn, {}).get('refresh', '')
            
            if refresh_token_value:
                new_access, new_refresh = refresh_token(msisdn, refresh_token_value, global_proxy_manager)
                if new_access:
                    current_token = new_access
                    total_request_counter = 0
                    print(f"> лк {msisdn}: токен обновлен, продолжаем работу")
                    continue
                else:
                    print(f"> лк {msisdn}: не удалось обновить токен, пропускаем")
                    break
            else:
                print(f"> лк {msisdn}: нет refresh token, пропускаем")
                break
        
        elif response.status_code == 503:
            continue
        
        elif response.status_code == 200:
            try:
                data = response.json()
                
                found_numbers = []
                
                if data.get('meta', {}).get('status') == 'OK':
                    if data.get('data') and isinstance(data['data'], list):
                        for item in data['data']:
                            if item.get('numbers') and isinstance(item['numbers'], list):
                                for number_obj in item['numbers']:
                                    number = number_obj.get('number')
                                    if number:
                                        found_numbers.append(number)
                
                found_in_request = len(found_numbers) 
                
                new_count = 0
                if found_in_request > 0:
                    new_count = save_numbers(found_numbers)

                total_found += new_count
                
                custom_log(msisdn, mask, total_found, request_counter + 1, requests_before_cd)
                
            except Exception as json_error:
                error_msg = str(json_error)
                if "Expecting value: line 1 column 1 (char 0)" in error_msg:
                    print(f"> лк {msisdn} - возможно заблокирован")
                else:
                    print(f"> ошибка лк {msisdn} | {mask:0>4}: не смог спарсить json: {json_error}")
        
        else:
            custom_log(msisdn, mask, total_found, request_counter + 1, requests_before_cd, 
                      error_msg=f"HTTP {response.status_code}")

        request_counter += 1
        total_request_counter += 1
        if mask_mode == 1:
            mask = (mask % 9999) + 1
        else:
            mask = generate_random_mask()


if __name__ == "__main__":
    
    while True:
        print("\n> t2 smena <")
        print("> tg: @acommedesmurson <\n")
        
        print("> выбери действие:")
        print("1 - собрать токены")
        print("2 - запустить парсер\n")
        
        action = None
        while True:
            try:
                action = int(input("> введи выбор (1 или 2): ").strip())
                if action in [1, 2]:
                    break
                else:
                    print("> выбери 1 или 2")
            except ValueError:
                print("> введи число 1 или 2")
        
        if action == 1:
            print("\n> запуск режима сбора токенов\n")
            auth_requests()
            print("\n> сбор токенов завершен")
            continue
        else:
            tokens = load_tokens()
            global_proxy_manager = ProxyManager()

            load_existing_numbers()
            global_proxy_manager.update_proxies(force=True)
            print(f"> загружено лк: {len(tokens)}")

            print("\n> выбери тип генерации масок:")
            print("1 - старт с 0001 до 9999")
            print("2 - рандомные маски\n")
            
            while True:
                try:
                    mask_mode = int(input("> введи выбор (1 или 2): ").strip())
                    if mask_mode in [1, 2]:
                        break
                    else:
                        print("> выбери 1 или 2")
                except ValueError:
                    print("> введи число 1 или 2")
            
            if mask_mode == 1:
                print("> выбран режим: последовательные маски 0001-9999\n")
            else:
                print("> выбран режим: рандомные маски (100-9999)\n")

            print("> настройка таймаутов:")
            while True:
                try:
                    requests_before_cd = int(input("> сколько запросов делать перед таймаутом? (по умолчанию 20): ").strip() or "20")
                    if requests_before_cd > 0:
                        break
                    else:
                        print("> введи число больше 0")
                except ValueError:
                    print("> введи число")
            
            while True:
                try:
                    cooling_minutes = int(input("> на сколько минут уходить в таймаут? (по умолчанию 3): ").strip() or "3")
                    if cooling_minutes > 0:
                        break
                    else:
                        print("> введи число больше 0")
                except ValueError:
                    print("> введи число")
            
            print(f"\n> настройки: {requests_before_cd} запросов → {cooling_minutes} мин таймаут\n")

            if not tokens:
                print("\nстопинкс.")
            else:
                update_all_tokens(global_proxy_manager)
                
                print(f"\n> запуск {len(tokens)} лк")
                
                threads = []
                for msisdn, token in tokens.items():
                    with TOKENS_LOCK:
                        current_token = TOKENS_DATA.get(msisdn, {}).get('access', token)
                    t = threading.Thread(target=worker_thread, args=(msisdn, current_token, global_proxy_manager, mask_mode, requests_before_cd, cooling_minutes))
                    threads.append(t)
                    t.start()
                    time.sleep(0.1)
                    
                for t in threads:
                    t.join()

                print("\nстоп.")
            
            break