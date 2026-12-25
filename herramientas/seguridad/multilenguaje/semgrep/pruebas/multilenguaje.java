import java.io.ObjectInputStream;

class Prueba {
    void a(java.sql.Statement st, java.io.InputStream in, String n, String cmd) throws Exception {
        // ruleid: nova-java-sql-concat
        st.executeQuery("SELECT * FROM t WHERE n = '" + n + "'");
        // ok: nova-java-sql-concat
        st.executeQuery("SELECT * FROM t");
        // ruleid: nova-java-objectinputstream
        new ObjectInputStream(in);
        // ruleid: nova-java-runtime-exec
        Runtime.getRuntime().exec(cmd);
        // ok: nova-java-runtime-exec
        Runtime.getRuntime().exec("ls");
    }
}
