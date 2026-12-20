import java.util.Properties

// The college this app is built for: android/college.properties, written by build_college.ps1
// from colleges/<code>/college.json. Without it the app is built as MIT College.
val college = Properties().apply {
    val file = rootProject.file("college.properties")
    if (file.exists()) file.inputStream().use { load(it) }
}

// The college's signing key (release builds from build_college.ps1 -Release): a key.properties file
// OUTSIDE the project (made by make_signing_key.ps1). Without it, release builds use the debug key
// (fine for `flutter run --release` on this PC, never for the store).
val signingKey = Properties().apply {
    val path = college.getProperty("keyProperties")
    if (path != null && file(path).exists()) file(path).inputStream().use { load(it) }
}

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Push notifications need the college's Firebase file (copied here by build_college.ps1).
// Without it the app is built without notifications and works the same otherwise.
if (file("google-services.json").exists()) {
    apply(plugin = "com.google.gms.google-services")
}

android {
    namespace = "com.mitcollege.mit_college"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // The app's ID on the Play Store: one per college (college.app_id in college.json).
        applicationId = college.getProperty("appId", "com.mitcollege.app")
        // The name under the icon on the phone (college.name in college.json).
        resValue("string", "app_name", college.getProperty("appName", "MIT College"))
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    buildFeatures {
        resValues = true
    }

    signingConfigs {
        if (!signingKey.isEmpty) {
            create("college") {
                storeFile = file(signingKey.getProperty("storeFile"))
                storePassword = signingKey.getProperty("storePassword")
                keyAlias = signingKey.getProperty("keyAlias")
                keyPassword = signingKey.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            signingConfig = if (signingKey.isEmpty) signingConfigs.getByName("debug")
                            else signingConfigs.getByName("college")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}
