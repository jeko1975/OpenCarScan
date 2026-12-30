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
        versionCode = 10 // quello della versione «store»; le altre hanno 1000 in piu' (in fondo)
        versionName = "0.5.2"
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
            // R8: toglie il codice non usato e mette nel pacchetto il file che il Play Store usa per leggere gli errori.
            isMinifyEnabled = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (keystore != null) signingConfig = signingConfigs.getByName("release")
        }
        // Per il test chiuso e la pubblicazione sul Play Store: senza la parte per Android Auto (src/store/AndroidManifest.xml), perche' Google
        // non ha una categoria per le app OBD. La versione «release», completa, va nel test interno, che non passa quell'esame.
        create("store") {
            initWith(getByName("release"))
            matchingFallbacks += "release"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    testOptions { unitTests.isReturnDefaultValues = true }
}

// Chi sta nel test interno riceve dal Play Store il numero piu' alto fra i canali: cosi' tiene sempre quella con Android Auto.
androidComponents {
    onVariants { v -> if (v.buildType != "store") v.outputs.forEach { it.versionCode.set(it.versionCode.get() + 1000) } }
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
