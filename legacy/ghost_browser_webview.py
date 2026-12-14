import webview
import os
import shutil
import subprocess
import urllib.request
import zipfile
import time

class GhostBrowser:
    def __init__(self):
        # 1. Временная папка (всё удалится)
        self.temp_dir = os.path.join(os.environ['TEMP'], 'ghost_browser_cache')
        self.clear_cache()
        
        # 2. Запускаем Tor
        self.tor_process = None
        self.start_tor()
        
        # 3. Создаём окно браузера
        self.window = webview.create_window(
            "👻 Ghost Browser",
            "https://check.torproject.org",
            width=1400,
            height=800,
            resizable=True,
            min_size=(800, 600),
            confirm_close=True
        )
    
    def clear_cache(self):
        """Удаляет все следы"""
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
        os.makedirs(self.temp_dir, exist_ok=True)
        print("🧹 Кэш очищен")
    
    def start_tor(self):
        """Автоматическая загрузка и запуск Tor"""
        tor_dir = os.path.join(os.path.dirname(__file__), "tor")
        tor_exe = os.path.join(tor_dir, "tor.exe")
        
        # Скачиваем Tor если нет
        if not os.path.exists(tor_exe):
            print("🧅 Скачиваю Tor...")
            os.makedirs(tor_dir, exist_ok=True)
            url = "https://archive.torproject.org/tor-package-archive/torbrowser/13.5.5/tor-win32-0.4.8.11.zip"
            zip_path = os.path.join(tor_dir, "tor.zip")
            urllib.request.urlretrieve(url, zip_path)
            with zipfile.ZipFile(zip_path, 'r') as z:
                z.extractall(tor_dir)
            os.remove(zip_path)
            for root, dirs, files in os.walk(tor_dir):
                for f in files:
                    if f == "tor.exe":
                        tor_exe = os.path.join(root, f)
                        break
        
        # Запускаем Tor
        if self.tor_process is None:
            print("🧅 Запускаю Tor...")
            self.tor_process = subprocess.Popen(
                [tor_exe],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=os.path.dirname(tor_exe)
            )
            time.sleep(2)
            print("🧅 Tor работает на 127.0.0.1:9050")
    
    def run(self):
        webview.start()
        self.cleanup()
    
    def cleanup(self):
        """Очистка при закрытии"""
        if self.tor_process:
            self.tor_process.terminate()
            print("🧅 Tor остановлен")
        
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
            print("🧹 Всё удалено")

if __name__ == "__main__":
    browser = GhostBrowser()
    browser.run()