// 태블릿의 두뇌와 화면을 이 PC에서 그대로 돌려 본다. 개발과 시험에만 쓰고 앱에는 넣지 않는다.
plugins {
    alias(libs.plugins.kotlin.jvm)
    alias(libs.plugins.kotlin.serialization)
    application
}

dependencies {
    implementation(project(":core"))
    implementation(project(":host"))
    implementation(libs.okhttp)
    implementation(libs.mockwebserver)
    implementation(libs.okhttp.tls)
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
        allWarningsAsErrors.set(true)
    }
}
java { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
application { mainClass.set("deck.dev.MainKt"); applicationDefaultJvmArgs = listOf("-Ddeck.local=true") }
