fun a(cmd: String, input: java.io.InputStream) {
    // ruleid: nova-kotlin-runtime-exec
    Runtime.getRuntime().exec(cmd)
    // ok: nova-kotlin-runtime-exec
    Runtime.getRuntime().exec("ls")
    // ruleid: nova-kotlin-objectinputstream
    ObjectInputStream(input)
}
