// Ghost Browser для Android — отдельный проект.
//
// Почему не PySide6: в Qt WebEngine нет поддержки Android, а весь браузер для десктопа
// построен на нём. Поэтому Android-версия — нативный WebView-браузер с той же
// визуальной айдентикой и тем же принципом fail-closed.
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "GhostBrowser"
include(":app")
