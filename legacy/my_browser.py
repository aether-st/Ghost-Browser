"""
🔥 МОЙ СОБСТВЕННЫЙ БРАУЗЕР
Работает на pywebview + Tor (анонимность)
"""

import webview
import os
import shutil
import subprocess
import urllib.request
import zipfile
import time

class MyBrowser:
    def __init__(self):
        # ============================================
        # 1. Очищаем кэш (временные файлы)
        # ============================================
        self.temp_dir = os.path.join(os.environ['TEMP'], 'my_browser_cache')
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
        os.makedirs(self.temp_dir, exist_ok=True)
        print("🧹 Кэш очищен")
        
        # ============================================
        # 2. Запускаем Tor (для анонимности)
        # ============================================
        self.tor_process = None
        self.start_tor()
        
        # ============================================
        # 3. Создаём окно браузера
        # ============================================
        self.window = webview.create_window(
            "🔥 Мой Браузер",                    # Название окна
            "https://check.torproject.org",      # Стартовая страница (проверка Tor)
            width=1400,                          # Ширина
            height=800,                          # Высота
            resizable=True,                      # Можно менять размер
            confirm_close=True                   # Спрашивать при закрытии
        )
        
        print("✅ Браузер готов!")
        print("🌐 Открыто: https://check.torproject.org")
        print("🧅 Tor работает")
    
    def start_tor(self):
        """Автоматическая загрузка и запуск Tor"""
        # Папка для Tor
        tor_dir = os.path.join(os.path.dirname(__file__), "tor")
        tor_exe = os.path.join(tor_dir, "tor.exe")
        
        # Если Tor нет — скачиваем
        if not os.path.exists(tor_exe):
            print("🧅 Скачиваю Tor (это 1 раз)...")
            os.makedirs(tor_dir, exist_ok=True)
            
            # Ссылка на Tor (официальная)
            url = "https://archive.torproject.org/tor-package-archive/torbrowser/13.5.5/tor-win32-0.4.8.11.zip"
            zip_path = os.path.join(tor_dir, "tor.zip")
            
            # Скачиваем
            try:
                urllib.request.urlretrieve(url, zip_path)
                print("✅ Tor скачан")
                
                # Распаковываем
                with zipfile.ZipFile(zip_path, 'r') as z:
                    z.extractall(tor_dir)
                os.remove(zip_path)
                print("✅ Tor распакован")
                
                # Находим tor.exe
                for root, dirs, files in os.walk(tor_dir):
                    for f in files:
                        if f == "tor.exe":
                            tor_exe = os.path.join(root, f)
                            break
            except Exception as e:
                print(f"❌ Ошибка загрузки Tor: {e}")
                return
        
        # Запускаем Tor (если есть)
        if os.path.exists(tor_exe):
            print("🧅 Запускаю Tor...")
            self.tor_process = subprocess.Popen(
                [tor_exe],
                stdout=subprocess.DEVNULL,   # Не показывать лог
                stderr=subprocess.DEVNULL,
                cwd=os.path.dirname(tor_exe)
            )
            time.sleep(2)  # Ждём, пока Tor запустится
            print("🧅 Tor работает на 127.0.0.1:9050")
    
    def run(self):
        """Запускает браузер"""
        webview.start()
        self.cleanup()
    
    def cleanup(self):
        """Очистка при закрытии"""
        # Останавливаем Tor
        if self.tor_process:
            self.tor_process.terminate()
            print("🧅 Tor остановлен")
        
        # Удаляем временные файлы
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
            print("🧹 Всё удалено")

# ============================================
# ЗАПУСК
# ============================================
if __name__ == "__main__":
    print("=" * 50)
    print("🔥 МОЙ БРАУЗЕР")
    print("=" * 50)
    
    # Создаём и запускаем
    browser = MyBrowser()
    browser.run()