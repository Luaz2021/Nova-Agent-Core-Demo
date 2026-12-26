class Prueba
{
    void A(SqlConnection c, string n, Stream s)
    {
        // ruleid: nova-cs-binaryformatter
        var f = new BinaryFormatter();
        // ruleid: nova-cs-sqlcommand-concat
        var cmd = new SqlCommand("SELECT * FROM T WHERE N = '" + n + "'", c);
        // ok: nova-cs-sqlcommand-concat
        var ok = new SqlCommand("SELECT * FROM T WHERE N = @n", c);
        // ruleid: nova-cs-tls-callback
        ServicePointManager.ServerCertificateValidationCallback += (a, b, d, e) => true;
    }
}
