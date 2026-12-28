// 안드로이드에 기대지 않는 태블릿의 두뇌. 판정, 배열, 저장, 통신을 PC에서 그대로 시험한다.
plugins {
    alias(libs.plugins.kotlin.jvm)
    alias(libs.plugins.kotlin.serialization)
}

dependencies {
    api(libs.serialization.json)
    implementation(libs.okhttp)
    testImplementation(kotlin("test"))
    testImplementation(project(":host"))
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
        allWarningsAsErrors.set(true)
    }
}
java { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }

// 계약의 팩, 키 표, 이유 코드를 앱 안에 넣는다. 원본은 contract/ 하나뿐이다.
val contract = rootDir.resolve("../contract")
sourceSets.main { resources.srcDir(tasks.register<Sync>("contractResources") {
    from(contract) { include("packs.json", "packs/*.json", "keys.json", "reasons.json", "icons.json", "agents.json", "presentation.json", "ui-text.json") }
    into(layout.buildDirectory.dir("contract"))
}) }

tasks.test {
    useJUnitPlatform()
    systemProperty("contract", contract.canonicalPath)
    inputs.dir(contract)
    maxParallelForks = (Runtime.getRuntime().availableProcessors() / 2).coerceIn(1, 8)
    testLogging { events("failed"); exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL; showStandardStreams = true }
}
