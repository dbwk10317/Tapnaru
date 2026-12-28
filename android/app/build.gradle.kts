import groovy.json.JsonSlurper
import java.util.Properties

// 태블릿 앱. 판정과 통신은 :core가 하고 여기에는 안드로이드가 하는 일만 둔다.
plugins { alias(libs.plugins.android.application) }

/** 이름, 판, 번호는 contract/product.json 하나에서 온다. */
val product = JsonSlurper().parseText(providers.fileContents(rootProject.layout.projectDirectory.file("../contract/product.json")).asText.get()) as Map<*, *>
val edition = product["version"] as String

/** 서명 키는 프로젝트 밖에 둔다. scripts/signing.ps1이 만든다. 없으면 서명하지 않은 파일이 나온다. */
val signing = providers.environmentVariable("DECK_SIGNING").orElse(providers.systemProperty("user.home").map { "$it/.deck/signing/signing.properties" }).get().let(::File)
    .takeIf(File::isFile)?.let { note -> Properties().apply { note.inputStream().use(::load) }.also { it["folder"] = note.absoluteFile.parent } }

android {
    namespace = "deck.app"
    compileSdk { version = release(37) }
    defaultConfig {
        applicationId = (product["id"] as Map<*, *>)["android"] as String
        // 34: 같은 네트워크의 컴퓨터를 찾는 API가 주소 변화까지 알려 준다.
        minSdk = 34
        // 36: 37부터는 가로 고정이 큰 화면에서 무시된다. 이 화면은 가로 거치만 기준으로 그렸다.
        //noinspection OldTargetApi
        targetSdk = 36
        versionName = edition
        versionCode = edition.split('.').map(String::toInt).let { (a, b, c) -> a * 10_000 + b * 100 + c }
        resValue("string", "app_name", product["name"] as String)
    }
    buildFeatures { resValues = true }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    if (signing != null) signingConfigs.create("release") {
        storeFile = File(signing.getProperty("folder")).resolve(signing.getProperty("storeFile")); storePassword = signing.getProperty("storePassword")
        keyAlias = signing.getProperty("keyAlias"); keyPassword = signing.getProperty("keyPassword") ?: storePassword
        enableV1Signing = false; enableV2Signing = true; enableV3Signing = true
    }
    buildTypes {
        release {
            signingConfig = signingConfigs.findByName("release")
            isMinifyEnabled = true; isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
        }
    }
    // 글꼴은 압축해도 얼마 줄지 않는다. 그대로 두면 켤 때 풀지 않아도 된다.
    androidResources { noCompress += "otf" }
    packaging { resources.excludes += setOf("META-INF/*.version", "META-INF/**/LICENSE*", "DebugProbesKt.bin", "kotlin-tooling-metadata.json") }
    lint { warningsAsErrors = true; abortOnError = true; checkReleaseBuilds = false }
    testOptions { unitTests.all { it.useJUnitPlatform() } }
}

kotlin { compilerOptions { allWarningsAsErrors.set(true) } }

dependencies {
    implementation(project(":core"))
    implementation(libs.webkit)
    implementation(libs.activity)
    implementation(libs.camera.core)
    implementation(libs.camera.camera2)
    implementation(libs.camera.lifecycle)
    implementation(libs.camera.view)
    implementation(libs.zxing)
    constraints {
        // CameraX가 가져오는 Guava의 최소 버전.
        implementation(libs.guava) { because("GHSA-xxph-c9ww-hj94") }
    }
    // 안드로이드 모듈은 시험 도구의 갈래를 스스로 고르지 못한다.
    testImplementation(kotlin("test-junit5"))
    testRuntimeOnly(libs.junit.engine)
    testRuntimeOnly(libs.junit.launcher)
}

/** 화면은 ui/에서 묶은 것을 그대로 넣는다. 먼저 ui/에서 node build.mjs를 실행한다. */
abstract class Face : DefaultTask() {
    @get:InputDirectory @get:PathSensitive(PathSensitivity.RELATIVE) abstract val from: DirectoryProperty
    @get:OutputDirectory abstract val into: DirectoryProperty
    @get:Inject abstract val files: FileSystemOperations
    @TaskAction fun run() { files.sync { from(this@Face.from); into(this@Face.into.dir("ui")) } }
}
val face = tasks.register<Face>("face") { from.set(rootDir.resolve("../ui/dist/deck")) }
androidComponents { onVariants { it.sources.assets?.addGeneratedSourceDirectory(face, Face::into) } }
