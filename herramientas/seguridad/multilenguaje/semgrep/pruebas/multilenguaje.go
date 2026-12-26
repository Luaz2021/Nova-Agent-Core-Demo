package main

func a(db *sql.DB, n string, ctx context.Context, cmd string) {
	// ruleid: nova-go-tls-insecure
	_ = &tls.Config{InsecureSkipVerify: true}
	// ok: nova-go-tls-insecure
	_ = &tls.Config{MinVersion: tls.VersionTLS12}
	// ruleid: nova-go-exec-shell
	exec.Command("sh", "-c", cmd).Run()
	// ok: nova-go-exec-shell
	exec.Command("sh", "-c", "ls -l").Run()
	// ok: nova-go-exec-shell
	exec.Command("ls", "-l", cmd).Run()
	// ruleid: nova-go-sql-sprintf
	db.Query(fmt.Sprintf("SELECT * FROM t WHERE n = '%s'", n))
	// ok: nova-go-sql-sprintf
	db.Query("SELECT * FROM t WHERE n = $1", n)
}
