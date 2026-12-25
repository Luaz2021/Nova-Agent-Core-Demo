"""generar_laravel.py - trampa_laravel (proyecto Laravel minimo con cada fallo a proposito) y su version limpia (17/12/2026).

Se GENERAN en una carpeta temporal (ojo: no escribir aqui nada con forma de webshell, p. ej. eval/exec/system con $_GET o `<?php exec($x); ?>`: Defender lo pone en cuarentena como Trojan:PHP/Chopper y semgrep revienta; en las exclusiones usar unserialize/include/popen, que la regla tambien caza) (como los ejemplos de Flet y FastAPI): no hay secretos falsos en el repo. La APP_KEY es
un valor derivado de una semilla de prueba, no es de nadie.

Uso:  python generar_laravel.py malo|limpio <carpeta>
Lo usan test_construccion.py (TestLaravel) y qa/test_seguridad_auto.py (casos PHP).
"""
from __future__ import annotations

import base64
import hashlib
import sys
from pathlib import Path
from textwrap import dedent

APP_KEY_FALSA = "base64:" + base64.b64encode(hashlib.sha256(b"semilla-laravel-nova").digest()).decode()  # 44 car., de nadie


def w(dest: Path, rel: str, texto: str = "") -> None:
    p = dest / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dedent(texto).lstrip("\n"), encoding="utf-8")


# ----------------------------------------------------------------------------------------------- MALO
def generar_laravel_malo(dest: Path) -> Path:
    """Cada regla de PHP/Laravel salta al menos una vez. No hay .gitignore: el .env viaja con el repo."""
    dest.mkdir(parents=True, exist_ok=True)
    w(dest, ".env", f"APP_NAME=Cerca\nAPP_ENV=production\nAPP_DEBUG=true\nAPP_KEY={APP_KEY_FALSA}\nSESSION_SECURE_COOKIE=false\n")
    w(dest, "composer.json", '{\n  "name": "demo/cerca",\n  "require": {"php": "^8.2", "laravel/framework": "^11.0"}\n}\n')
    w(dest, "config/app.php", """
        <?php

        return [
            'name' => env('APP_NAME', 'Cerca'),
            'debug' => (bool) env('APP_DEBUG', true),
        ];
    """)
    w(dest, "config/cors.php", """
        <?php

        return [
            'paths' => ['api/*'],
            'allowed_origins' => ['*'],
            'supports_credentials' => true,
        ];
    """)
    w(dest, "config/session.php", """
        <?php

        return [
            'http_only' => false,
        ];
    """)
    w(dest, "bootstrap/app.php", """
        <?php

        use Illuminate\\Foundation\\Application;

        return Application::configure(basePath: dirname(__DIR__))
            ->withMiddleware(function ($middleware) {
                $middleware->trustProxies(at: '*');
            })->create();
    """)
    w(dest, "app/Models/Nota.php", """
        <?php

        namespace App\\Models;

        use Illuminate\\Database\\Eloquent\\Model;

        class Nota extends Model
        {
            protected $guarded = [];
        }
    """)
    w(dest, "app/Models/Comentario.php", """
        <?php

        namespace App\\Models;

        use Illuminate\\Database\\Eloquent\\Model;

        class Comentario extends Model
        {
            protected $table = 'comentarios';
        }
    """)
    w(dest, "app/Http/Controllers/NotaController.php", """
        <?php

        namespace App\\Http\\Controllers;

        use App\\Models\\Comentario;
        use App\\Models\\Nota;
        use Illuminate\\Http\\Request;
        use Illuminate\\Support\\Facades\\DB;
        use Illuminate\\Support\\Facades\\Http;

        class NotaController extends Controller
        {
            public function show($id)
            {
                return Nota::findOrFail($id);
            }

            public function edit(Nota $nota)
            {
                return view('notas.edit', ['nota' => $nota]);
            }

            public function store(Request $request)
            {
                Comentario::create($request->all());
                return Nota::create($request->all());
            }

            public function buscar(Request $request)
            {
                $q = $request->input('q');
                $a = DB::select("select * from notas where titulo = '$q'");
                $b = Nota::whereRaw("titulo like '%" . $q . "%'")->get();
                return [$a, $b];
            }

            public function herramientas(Request $request)
            {
                $salida = popen('ping ' . $request->input('host'), 'r');
                $datos = unserialize($request->input('datos'));
                $vista = $request->input('vista');
                include $vista;
                extract($_GET);
                return $salida;
            }

            public function registrar(Request $request)
            {
                $clave = md5($request->input('password'));
                $r = Http::withoutVerifying()->get('https://api.example.test/ping');
                $request->file('adjunto')->store('docs', 'public');
                $request->validate(['foto' => 'image']);
                return $clave;
            }
        }
    """)
    w(dest, "routes/web.php", """
        <?php

        use App\\Http\\Controllers\\NotaController;
        use Illuminate\\Support\\Facades\\Route;

        Route::post('/login', [NotaController::class, 'registrar']);
        Route::resource('notas', NotaController::class);
        Route::delete('/notas/{id}', function ($id) {
            return 'borrada';
        });
    """)
    w(dest, "resources/views/notas/show.blade.php", """
        <h1>{{ $nota->titulo }}</h1>
        <div>{!! $nota->cuerpo !!}</div>
    """)
    w(dest, "routes/api.php", """
        <?php

        use Illuminate\\Support\\Facades\\Route;

        Route::get('/chat/{chat}/mensajes', fn ($chat) => []);
    """)
    w(dest, "app/Services/TokenService.php", """
        <?php

        namespace App\\Services;

        use Firebase\\JWT\\JWT;
        use Firebase\\JWT\\Key;

        class TokenService
        {
            public function leer(string $t)
            {
                $a = JWT::decode($t, new Key('secretocorto123', 'HS256'));
                $b = JWT::decode($t, $this->clave);
                $c = JWT::decode($t, new Key($this->pub, 'RS256'), ['HS256', 'RS256']);
                return [$a, $b, $c, ['alg' => 'none']];
            }
        }
    """)
    w(dest, "public/phpinfo.php", "<?php phpinfo();\n")
    w(dest, "public/index.php", "<?php\nrequire __DIR__.'/../vendor/autoload.php';\n")
    return dest


# ----------------------------------------------------------------------------------------------- LIMPIO
def generar_laravel_limpio(dest: Path) -> Path:
    """La misma app bien hecha: CERO hallazgos de PHP/Laravel. Incluye, a proposito, lo que NO debe dar falso positivo:
    .env local ignorado (con APP_DEBUG=true y APP_KEY), .env.example, vendor/, storage/ y tests/ con funciones peligrosas."""
    dest.mkdir(parents=True, exist_ok=True)
    w(dest, ".gitignore", "/vendor\n/node_modules\n/storage/*.key\n.env\n.env.backup\n")
    w(dest, ".env", f"APP_ENV=local\nAPP_DEBUG=true\nAPP_KEY={APP_KEY_FALSA}\n")
    w(dest, ".env.example", "APP_NAME=Cerca\nAPP_ENV=local\nAPP_DEBUG=true\nAPP_KEY=base64:CAMBIAR_POR_php_artisan_key_generate\nSESSION_SECURE_COOKIE=false\n")
    w(dest, "composer.json", '{\n  "name": "demo/cerca",\n  "require": {"php": "^8.3", "laravel/framework": "^12.0"}\n}\n')
    w(dest, "composer.lock", '{\n  "_readme": ["lock de prueba"],\n  "packages": [],\n  "packages-dev": []\n}\n')
    w(dest, "config/app.php", """
        <?php

        return [
            'name' => env('APP_NAME', 'Cerca'),
            'debug' => (bool) env('APP_DEBUG', false),
            'key' => env('APP_KEY'),
        ];
    """)
    w(dest, "config/cors.php", """
        <?php

        return [
            'paths' => ['api/*'],
            'allowed_origins' => ['https://cerca.example.test'],
            'supports_credentials' => true,
        ];
    """)
    w(dest, "config/session.php", "<?php\n\nreturn [\n    'http_only' => true,\n    'secure' => env('SESSION_SECURE_COOKIE', true),\n];\n")
    w(dest, "bootstrap/app.php", """
        <?php

        use Illuminate\\Foundation\\Application;

        return Application::configure(basePath: dirname(__DIR__))
            ->withMiddleware(function ($middleware) {
                $middleware->trustProxies(at: ['127.0.0.1']);
            })->create();
    """)
    w(dest, "app/Providers/AppServiceProvider.php", """
        <?php

        namespace App\\Providers;

        use Illuminate\\Cache\\RateLimiting\\Limit;
        use Illuminate\\Support\\Facades\\RateLimiter;
        use Illuminate\\Support\\ServiceProvider;

        class AppServiceProvider extends ServiceProvider
        {
            public function boot(): void
            {
                RateLimiter::for('login', fn ($request) => Limit::perMinute(5)->by($request->ip()));
            }
        }
    """)
    w(dest, "app/Models/Nota.php", """
        <?php

        namespace App\\Models;

        use Illuminate\\Database\\Eloquent\\Model;

        class Nota extends Model
        {
            protected $fillable = ['titulo', 'cuerpo'];
        }
    """)
    w(dest, "app/Models/Comentario.php", """
        <?php

        namespace App\\Models;

        use Illuminate\\Database\\Eloquent\\Model;

        class Comentario extends Model
        {
            protected $fillable = ['texto'];
        }
    """)
    w(dest, "app/Policies/NotaPolicy.php", """
        <?php

        namespace App\\Policies;

        class NotaPolicy
        {
            public function view($user, $nota): bool
            {
                return $user->id === $nota->user_id;
            }
        }
    """)
    w(dest, "app/Http/Requests/GuardarNotaRequest.php", """
        <?php

        namespace App\\Http\\Requests;

        use Illuminate\\Foundation\\Http\\FormRequest;

        class GuardarNotaRequest extends FormRequest
        {
            public function authorize(): bool
            {
                return $this->user() !== null;
            }

            public function rules(): array
            {
                return ['titulo' => 'required|string|max:120', 'cuerpo' => 'required|string'];
            }
        }
    """)
    w(dest, "app/Http/Controllers/NotaController.php", """
        <?php

        namespace App\\Http\\Controllers;

        use App\\Http\\Requests\\GuardarNotaRequest;
        use App\\Models\\Nota;
        use Illuminate\\Http\\Request;
        use Illuminate\\Support\\Facades\\Hash;
        use Illuminate\\Support\\Facades\\Http;

        class NotaController extends Controller
        {
            public function show(Request $request, $id)
            {
                return $request->user()->notas()->findOrFail($id);
            }

            public function edit(Nota $nota)
            {
                $this->authorize('view', $nota);
                return view('notas.edit', ['nota' => $nota]);
            }

            public function update(GuardarNotaRequest $request, Nota $nota)
            {
                $nota->update($request->validated());
                return $nota;
            }

            public function destroy(Nota $nota)
            {
                $this->verificarPropietario($nota);
                $nota->delete();
            }

            public function store(GuardarNotaRequest $request)
            {
                return Nota::create($request->validated());
            }

            public function buscar(Request $request)
            {
                $q = $request->input('q');
                return Nota::whereRaw('titulo like ?', ["%$q%"])->where('activa', 1)->get();
            }

            public function registrar(Request $request)
            {
                $request->validate([
                    'adjunto' => 'required|file|mimes:pdf,png|max:2048',
                    'foto' => ['required', 'image', 'mimes:jpg,png'],
                ]);
                $request->file('adjunto')->store('docs');
                Http::get('https://api.example.test/ping');
                return Hash::make($request->input('password'));
            }

            private function verificarPropietario(Nota $nota): void
            {
                abort_unless($nota->user_id === auth()->id(), 403);
            }
        }
    """)
    w(dest, "routes/web.php", """
        <?php

        use App\\Http\\Controllers\\NotaController;
        use Illuminate\\Support\\Facades\\Route;

        Route::post('/login', [NotaController::class, 'registrar'])->middleware('throttle:login');

        Route::middleware(['auth'])->group(function () {
            Route::resource('notas', NotaController::class);
            Route::delete('/archivos/{id}', function ($id) {
                return 'borrada';
            });
        });
    """)
    w(dest, "resources/views/notas/show.blade.php", """
        <h1>{{ $nota->titulo }}</h1>
        <div>{{ $nota->cuerpo }}</div>
        {{-- {!! $nota->cuerpo !!} comentado --}}
        <nav>{!! $notas->links() !!}</nav>
        <div>{!! e($nota->resumen) !!}</div>
    """)
    w(dest, "routes/api.php", """
        <?php

        use Illuminate\\Support\\Facades\\Route;

        Route::middleware(['auth:sanctum', 'throttle:chat'])->group(function () {
            Route::get('/chat/{chat}/mensajes', fn ($chat) => []);
        });
    """)
    w(dest, "app/Services/TokenService.php", """
        <?php

        namespace App\\Services;

        use Firebase\\JWT\\JWT;
        use Firebase\\JWT\\Key;

        class TokenService
        {
            public function leer(string $t)
            {
                return JWT::decode($t, new Key(config('jwt.secret'), 'HS256'));
            }
        }
    """)
    w(dest, "public/index.php", "<?php\nrequire __DIR__.'/../vendor/autoload.php';\n")
    # cosas que NO cuentan: vendor, storage y tests con funciones peligrosas
    w(dest, "vendor/paquete/ajeno/src/Util.php", "<?php\nunserialize($codigo);\npopen('ls', 'r');\nDB::raw(\"x $y\");\ninclude $f;\n")
    w(dest, "vendor/phpunit/phpunit/src/Util/PHP/eval-stdin.php", "<?php\nunserialize(file_get_contents('php://stdin'));\n")
    w(dest, "storage/framework/views/compilada.php", "<?php\nunserialize($datos);\n")
    w(dest, "tests/Feature/NotaTest.php", "<?php\n$r = DB::select(\"select * from notas where id = $id\");\nunserialize($x);\nNota::create($request->all());\n")
    return dest


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("malo", "limpio"):
        print(__doc__)
        sys.exit(2)
    d = Path(sys.argv[2])
    {"malo": generar_laravel_malo, "limpio": generar_laravel_limpio}[sys.argv[1]](d)
    print(f"Generado en {d}")
