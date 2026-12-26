<?php
// Pruebas de las reglas PHP de endurecimiento.yml. Lanzar:  semgrep --test --config endurecimiento.yml .
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;

class PruebaController
{
    public function ejecucion(Request $request)
    {
        // ruleid: nova-php-ejecucion-peticion
        $a = unserialize($request->input('datos'));
        // ruleid: nova-php-ejecucion-peticion
        popen('ping ' . $_GET['host'], 'r');
        // ruleid: nova-php-ejecucion-peticion
        include $request->input('vista');
        // ok: nova-php-ejecucion-peticion
        $b = json_decode($request->input('datos'), true);
        // ok: nova-php-ejecucion-peticion
        popen('ping ' . escapeshellarg($_GET['host']), 'r');
        // ok: nova-php-ejecucion-peticion
        popen('ls -la', 'r');
    }

    public function sql(Request $request)
    {
        $q = $request->input('q');
        // ruleid: nova-php-sql-peticion
        DB::select("select * from notas where titulo = '$q'");
        // ruleid: nova-php-sql-peticion
        Nota::whereRaw("titulo like '%" . $request->query('q') . "%'")->get();
        // ruleid: nova-php-sql-peticion
        Nota::orderByRaw($_GET['orden'])->get();
        // ruleid: nova-php-sql-peticion
        Nota::whereRaw("titulo = '$q'", [1])->get();
        // ok: nova-php-sql-peticion
        Nota::whereRaw('titulo like ?', ["%$q%"])->get();
        $id = intval($request->input('id'));
        // ok: nova-php-sql-peticion
        DB::select('select * from notas where id = ' . $id);
        // ok: nova-php-sql-peticion
        DB::select('select count(*) from notas');
    }

    public function masiva(Request $request, Nota $nota)
    {
        // ruleid: nova-php-asignacion-masiva
        Nota::create($request->all());
        // ruleid: nova-php-asignacion-masiva
        $nota->update($request->all());
        // ok: nova-php-asignacion-masiva
        Nota::create($request->validated());
        // ok: nova-php-asignacion-masiva
        $nota->update($request->only(['titulo']));
    }
}
