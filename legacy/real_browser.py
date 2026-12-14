import sys
import os
from PyQt5.QtCore import *
from PyQt5.QtWidgets import *
from PyQt5.QtWebEngineWidgets import *

# ============================================
# ХАКЕРСКИЙ ДИЗАЙН
# ============================================
STYLE = """
    QMainWindow {
        background-color: #0a0a0f;
        color: #00ff41;
    }
    QLineEdit {
        background-color: #1a1a2e;
        color: #00ff41;
        border: 1px solid #00ff41;
        padding: 8px;
        font-size: 14px;
        border-radius: 4px;
    }
    QPushButton {
        background-color: #1a1a2e;
        color: #00ff41;
        border: 1px solid #00ff41;
        padding: 8px 16px;
        border-radius: 4px;
        font-weight: bold;
    }
    QPushButton:hover {
        background-color: #00ff41;
        color: #0a0a0f;
    }
    QTabWidget::pane {
        border: 1px solid #00ff41;
        background-color: #0a0a0f;
    }
    QTabBar::tab {
        background-color: #1a1a2e;
        color: #00ff41;
        padding: 8px 16px;
        border: 1px solid #00ff41;
        border-bottom: none;
        border-top-left-radius: 4px;
        border-top-right-radius: 4px;
    }
    QTabBar::tab:selected {
        background-color: #00ff41;
        color: #0a0a0f;
    }
"""

class GhostBrowser(QMainWindow):
    def __init__(self):
        super().__init__()
        
        self.setWindowTitle("👻 Ghost Browser")
        self.setGeometry(100, 100, 1400, 800)
        self.setStyleSheet(STYLE)
        
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Панель
        top = QWidget()
        top.setStyleSheet("background-color: #1a1a2e; padding: 5px;")
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(10, 5, 10, 5)
        
        self.back_btn = QPushButton("◀")
        self.back_btn.clicked.connect(self.go_back)
        self.forward_btn = QPushButton("▶")
        self.forward_btn.clicked.connect(self.go_forward)
        self.refresh_btn = QPushButton("⟳")
        self.refresh_btn.clicked.connect(self.refresh)
        
        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText("Введите URL и нажмите Enter...")
        self.url_bar.returnPressed.connect(self.navigate)
        
        clear_btn = QPushButton("🧹 Очистить")
        clear_btn.clicked.connect(self.clear_all)
        
        top_layout.addWidget(self.back_btn)
        top_layout.addWidget(self.forward_btn)
        top_layout.addWidget(self.refresh_btn)
        top_layout.addWidget(self.url_bar, 1)
        top_layout.addWidget(clear_btn)
        
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.setDocumentMode(True)
        
        layout.addWidget(top)
        layout.addWidget(self.tabs)
        
        self.status = QLabel("👻 Призрачный режим активен")
        self.status.setStyleSheet("background-color: #1a1a2e; color: #00ff41; padding: 4px;")
        layout.addWidget(self.status)
        
        self.add_tab("https://google.com")
    
    def add_tab(self, url=None, label="Новая"):
        browser = QWebEngineView()
        if url:
            browser.setUrl(QUrl(url))
        else:
            browser.setUrl(QUrl("https://google.com"))
        
        profile = browser.page().profile()
        profile.setHttpCacheType(QWebEngineProfile.NoCache)
        profile.setPersistentStoragePath("")
        profile.clearAllVisitedLinks()
        
        idx = self.tabs.addTab(browser, label)
        self.tabs.setCurrentIndex(idx)
        
        browser.urlChanged.connect(lambda qurl: self.url_bar.setText(qurl.toString()))
        browser.loadFinished.connect(lambda: self.update_tab_title(browser))
        
        return browser
    
    def close_tab(self, idx):
        if self.tabs.count() > 1:
            self.tabs.removeTab(idx)
        else:
            self.add_tab()
    
    def update_tab_title(self, browser):
        title = browser.page().title()
        if title:
            idx = self.tabs.indexOf(browser)
            if idx != -1:
                self.tabs.setTabText(idx, title[:20])
    
    def navigate(self):
        url = self.url_bar.text()
        if not url.startswith("http"):
            url = "https://" + url
        browser = self.tabs.currentWidget()
        if browser:
            browser.setUrl(QUrl(url))
    
    def go_back(self):
        browser = self.tabs.currentWidget()
        if browser:
            browser.back()
    
    def go_forward(self):
        browser = self.tabs.currentWidget()
        if browser:
            browser.forward()
    
    def refresh(self):
        browser = self.tabs.currentWidget()
        if browser:
            browser.reload()
    
    def clear_all(self):
        QWebEngineProfile.defaultProfile().clearAllVisitedLinks()
        QWebEngineProfile.defaultProfile().setHttpCacheType(QWebEngineProfile.NoCache)
        self.status.setText("🧹 Всё очищено!")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = GhostBrowser()
    window.show()
    sys.exit(app.exec_())