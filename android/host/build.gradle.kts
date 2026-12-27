// 컴퓨터 쪽 논리의 기준 구현과 흉내 낸 컴퓨터. 태블릿을 PC에서 시험할 때만 쓰고 앱에는 넣지 않는다.
// Windows(C#)와 macOS(Swift) 구현은 같은 벡터(contract/vectors)를 통과해야 한다.
plugins {
    alias(libs.plugins.kotlin.jvm)
    alias(libs.plugins.kotlin.serialization)
}

dependencies {
    api(project(":core"))
    implementation(libs.okhttp.tls)
    implementation(libs.mockwebserver)
    testImplementation(kotlin("test"))
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
        allWarningsAsErrors.set(true)
    }
}
java { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }

// 컴퓨터 쪽에서만 쓰는 문구. 원본은 contract/에 있다.
sourceSets.main { resources.srcDir(tasks.register<Sync>("hostResources") {
    from(rootDir.resolve("../contract")) { include("host-text.json") }
    into(layout.buildDirectory.dir("contract"))
}) }

tasks.withType<Test>().configureEach {
    val contract = rootDir.resolve("../contract")
    systemProperty("contract", contract.canonicalPath)
    systemProperty("deck.local", "true")
    // 대부분을 기다리며 보내는 시험(NetTest)만 함께 돌린다. 나머지는 묶음마다 차례로 돈다.
    systemProperty("junit.jupiter.execution.parallel.enabled", "true")
    providers.systemProperty("seeds").orNull?.let { systemProperty("seeds", it) }
    providers.systemProperty("traces").orNull?.let { systemProperty("traces", it) }
    providers.systemProperty("hops").orNull?.let { systemProperty("hops", it) }
    inputs.dir(contract)
    testLogging { events("failed"); exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL; showStandardStreams = true }
}
tasks.test {
    useJUnitPlatform { excludeTags("timing") }
    maxParallelForks = (Runtime.getRuntime().availableProcessors() / 2).coerceIn(1, 8)
}
// 반응 시간은 다른 시험이 모두 끝난 조용한 때에 따로 잰다.
val timing = tasks.register<Test>("timing") {
    testClassesDirs = sourceSets.test.get().output.classesDirs; classpath = sourceSets.test.get().runtimeClasspath
    useJUnitPlatform { includeTags("timing") }
    mustRunAfter(tasks.test, ":core:test")
}
tasks.check { dependsOn(timing) }
// 다른 언어로 만든 진짜 서버에 같은 연결 시험을 한다: gradlew :host:net -Dlab=<실행 파일>[|앞에 줄 말 …] [-Dos=macos]
tasks.register<Test>("net") {
    testClassesDirs = sourceSets.test.get().output.classesDirs; classpath = sourceSets.test.get().runtimeClasspath
    useJUnitPlatform(); filter { includeTestsMatching("deck.host.NetTest") }
    for (p in listOf("lab", "os")) providers.systemProperty(p).orNull?.let { systemProperty(p, it) }; outputs.upToDateWhen { false }
}
