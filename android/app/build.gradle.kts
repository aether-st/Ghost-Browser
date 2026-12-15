import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Ключ подписи лежит ВНЕ репозитория (см. docs/PLAY_STORE.md).
// Без него релизная сборка останется неподписанной — это заметно и безопасно.
val keystorePropsFile = rootProject.file("keystore.properties")
val keystoreProps = Properties().apply {
    if (keystorePropsFile.exists()) {
        keystorePropsFile.inputStream().use { load(it) }
    }
}
if (!keystorePropsFile.exists()) {
    logger.lifecycle(
        "keystore.properties не найден: релиз будет неподписанным. " +
            "Создайте ключ: ./scripts/make_upload_key.sh",
    )
}

android {
    namespace = "dev.aetherst.ghostbrowser"
    compileSdk = 36

    defaultConfig {
        applicationId = "dev.aetherst.ghostbrowser"
        minSdk = 29          // ProxyController для WebView появился в Android 10
        // Требование Google Play для новых приложений (с 31.08.2026 — API 36).
        targetSdk = 36
        versionCode = 900    // 0.9.0
        versionName = "0.9.0-pre-release"
    }

    signingConfigs {
        if (keystorePropsFile.exists()) {
            create("release") {
                storeFile = file(keystoreProps.getProperty("storeFile"))
                storePassword = keystoreProps.getProperty("storePassword")
                keyAlias = keystoreProps.getProperty("keyAlias")
                keyPassword = keystoreProps.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            signingConfig = signingConfigs.findByName("release")
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    // Единственная зависимость. Нужна потому, что подмена прокси у WebView
    // живёт НЕ в платформе, а в androidx.webkit (ProxyController/ProxyConfig).
    // Через неё трафик WebView уходит в HTTP-прокси Orbot, то есть в Tor.
    implementation("androidx.webkit:webkit:1.11.0")
}
