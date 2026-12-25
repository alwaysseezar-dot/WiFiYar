plugins {
    id("com.android.application")
}

android {
    namespace = "com.wifiyar.mobile"
    compileSdk = 37

    defaultConfig {
        applicationId = "com.wifiyar.mobile"
        minSdk = 24
        targetSdk = 37
        versionCode = 3
        versionName = "0.3.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
        release {
            isMinifyEnabled = false
            // Alpha builds are privately distributed. Configure a protected signing
            // key in CI before producing a distributable release APK.
        }
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

dependencies {
    implementation("androidx.activity:activity:1.13.1")
    testImplementation("junit:junit:4.13.2")
}
