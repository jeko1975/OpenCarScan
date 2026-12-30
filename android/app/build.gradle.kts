plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "dev.opencarscan"
    compileSdk = 35

    defaultConfig {
        applicationId = "dev.opencarscan"
        minSdk = 26
        targetSdk = 36 // il minimo per il Play Store dal 31/08/2026
        versionCode = 9
        versionName = "0.5.1"
    }

    buildFeatures { buildConfig = true }

    // Firma della release: solo da variabili d'ambiente, mai chiavi o password nel repository. Senza, la release esce non firmata.
    val keystore = System.getenv("OBD_KEYSTORE_FILE")?.takeIf { it.isNotBlank() }
    signingConfigs {
        if (keystore != null) create("release") {
            storeFile = file(keystore)
            storePassword = System.getenv("OBD_KEYSTORE_PASSWORD")
            keyAlias = System.getenv("OBD_KEY_ALIAS")
            keyPassword = System.getenv("OBD_KEY_PASSWORD")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            if (keystore != null) signingConfig = signingConfigs.getByName("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    testOptions { unitTests.isReturnDefaultValues = true }
}

dependencies {
    // Condivisione del registro (FileProvider). Apache-2.0.
    implementation("androidx.core:core:1.13.1")
    // Android Auto: modelli e superficie per il cruscotto. Apache-2.0.
    implementation("androidx.car.app:app:1.4.0")
    // Cavi USB: chip FTDI, CH340, CP210x, PL2303 e CDC. MIT.
    implementation("com.github.mik3y:usb-serial-for-android:3.9.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}
