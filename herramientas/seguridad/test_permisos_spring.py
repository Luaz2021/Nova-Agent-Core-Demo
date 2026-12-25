r"""
TEST de permisos_spring.py (24/12/2026): un backend Spring Boot de mentira con rutas que fallan y su pareja que no falla.
Solo lee texto: no compila ni arranca nada. Uso: <PYTHON> test_permisos_spring.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import permisos_rutas as PR  # noqa: E402

TOTAL = FALLOS = 0
P = "backend/src/main/java/com/x/"

SEGURIDAD = '''package com.x;
@Configuration
@EnableMethodSecurity
public class SecurityConfig {
    private static final String[] PUBLICAS = { "/actuator/health", "/auth/**" };
    // .requestMatchers("/vehicles/**").permitAll()   <- comentado: no cuenta
    @Bean
    SecurityFilterChain cadena(HttpSecurity http) throws Exception {
        return http.csrf(c -> c.disable())
            .authorizeHttpRequests(auth -> auth
                .requestMatchers(PUBLICAS).permitAll()
                .requestMatchers(HttpMethod.GET, "/catalogo/**", "/abierto/{id}").permitAll()
                .requestMatchers("/admin/**").hasRole("ADMIN")
                .anyRequest().authenticated())
            .build();
    }
}'''

CONTROLADOR = '''package com.x;
@RestController
@RequestMapping("/vehicles")
@RequiredArgsConstructor
public class VehicleController {
    private final VehicleService vehicleService;
    private final VehicleRepository vehicleRepository;

    @GetMapping
    public List<VehicleDto> lista(@AuthenticationPrincipal Jwt jwt) { return vehicleService.deUsuario(jwt.getSubject()); }

    /** Falla: no mira de quien es { "/truco" } */
    @GetMapping("/{id}")
    public VehicleDto ver(@PathVariable Long id) { return vehicleService.ver(id); }

    @GetMapping("/{id}/bien")
    public ResponseEntity<VehicleDto> verBien(@PathVariable Long id, Authentication auth) {
        return ResponseEntity.ok(vehicleService.verDe(id, auth.getName()));
    }

    @PutMapping(value = "/{id}", consumes = "application/json")
    public VehicleDto cambiar(@PathVariable Long id, @Valid @RequestBody VehicleDto dto, Principal principal) {
        return vehicleService.cambiar(id, dto, principal.getName());
    }

    @PatchMapping("/{id}/log")
    public void soloLog(@PathVariable Long id, Principal principal) { vehicleService.soloLog(id, principal.getName()); }

    @DeleteMapping(path = {"/{id}", "/borrar/{id}"})
    public void borrar(@PathVariable Long id) { vehicleRepository.deleteById(id); }

    @GetMapping("/usuario/{userId}/{id}")
    public VehicleDto idDeLaPeticion(@PathVariable Long userId, @PathVariable Long id) {
        return vehicleRepository.findByIdAndUserId(id, userId).orElseThrow();
    }

    @PostMapping("/lecturas")
    public void lectura(@RequestBody LecturaDto dto, Principal p) { vehicleService.guardarLectura(dto); }

    @PostMapping("/lecturas-bien")
    public void lecturaBien(@RequestBody LecturaDto dto, Principal p) { vehicleService.guardarLecturaDe(dto, p.getName()); }

    @GetMapping("/{id}/anotada")
    @PreAuthorize("@permisos.esDueno(#id, authentication.name)")
    public VehicleDto anotada(@PathVariable Long id) { return vehicleService.ver(id); }

    @GetMapping("/{id}/perdida")
    public VehicleDto perdida(@PathVariable Long id) { return vehicleService.noExiste(id); }

    @GetMapping("/{id}/consulta")
    public VehicleDto consulta(@PathVariable Long id, Principal p) { return vehicleRepository.conDueno(id, p.getName()); }
}'''

SERVICIO = '''package com.x;
@Service
public class VehicleServiceImpl implements VehicleService {
    private final VehicleRepository vehicleRepository;
    public List<VehicleDto> deUsuario(String email) { return vehicleRepository.findAllByOwnerEmail(email); }
    public VehicleDto ver(Long id) { return mapa(vehicleRepository.findById(id).orElseThrow()); }
    public VehicleDto verDe(Long id, String email) { return mapa(vehicleRepository.findByIdAndOwnerEmail(id, email).orElseThrow()); }
    @Transactional
    public VehicleDto cambiar(Long id, VehicleDto dto, String email) {
        Vehicle v = buscar(id);
        if (!v.getOwner().getEmail().equals(email)) { throw new AccessDeniedException("no es tuyo"); }
        return mapa(v);
    }
    public void soloLog(Long id, String email) {
        Vehicle v = vehicleRepository.findById(id).get();
        if (!v.getOwnerEmail().equals(email)) { log.warn("raro"); }
        v.setNombre("x");
        vehicleRepository.save(v);
        contador.sumar(1); contador.sumar(2); contador.sumar(3); contador.sumar(4); contador.sumar(5); contador.sumar(6); contador.sumar(7);
    }
    public void guardarLectura(LecturaDto dto) { vehicleRepository.findById(dto.vehicleId()).ifPresent(v -> v.poner(dto.km())); }
    public void guardarLecturaDe(LecturaDto dto, String email) { vehicleRepository.findByIdAndOwnerEmail(dto.vehicleId(), email).orElseThrow().poner(dto.km()); }
    private Vehicle buscar(Long id) { return vehicleRepository.findById(id).orElseThrow(); }
    private VehicleDto mapa(Vehicle v) { return new VehicleDto(v); }
}'''

RESTO = {
    "VehicleService.java": "package com.x;\npublic interface VehicleService { VehicleDto ver(Long id); VehicleDto verDe(Long id, String email); void soloLog(Long id, String e); }",
    "VehicleRepository.java": '''package com.x;
public interface VehicleRepository extends JpaRepository<Vehicle, Long> {
    Optional<Vehicle> findByIdAndOwnerEmail(Long id, String email);
    Optional<Vehicle> findByIdAndUserId(Long id, Long userId);
    @Query("select v from Vehicle v where v.id = :id and v.owner.id = :email")
    VehicleDto conDueno(Long id, String email);
}''',
    "LecturaDto.java": "package com.x;\npublic record LecturaDto(@NotNull Long vehicleId, int km) {}",
    "VehicleDto.java": "package com.x;\npublic class VehicleDto { private Long id; private String nombre; }",
    "AdminController.java": '''package com.x;
@RestController
public class AdminController {
    @GetMapping("/admin/usuarios") public List<U> usuarios() { return s.todos(); }
    @GetMapping("/administracion/admin") public List<U> escapada() { return s.todos(); }
    @GetMapping("/abierto/{id}") public U abierto(@PathVariable Long id) { return repo.findById(id).get(); }
    @RequestMapping(value = "/abierto/{id}", method = RequestMethod.POST) public U escribe(@PathVariable Long id) { return repo.findById(id).get(); }
    @PostMapping("/auth/login") public T entrar(@RequestBody L l) { return s.entrar(l); }
    @GetMapping(Rutas.RARA + "/x") public T rara() { return null; }
}''',
}


def comprueba(nombre: str, cond: bool, detalle="") -> None:
    global TOTAL, FALLOS
    TOTAL += 1
    FALLOS += not cond
    print(("OK  " if cond else "MAL ") + nombre + ("" if cond or detalle == "" else f" -> {detalle}"))


def proyecto(**cambios) -> list[tuple[str, str, str]]:
    a = {"SecurityConfig.java": SEGURIDAD, "VehicleController.java": CONTROLADOR, "VehicleServiceImpl.java": SERVICIO, **RESTO, **{k.replace("_", "."): v for k, v in cambios.items()}}
    return [(P + k, "." + k.rsplit(".", 1)[1], v) for k, v in a.items() if v] + [
        ("backend/src/main/resources/application.yml", ".yml", "server:\n  servlet:\n    context-path: /api/v1\n")]


def tabla(archivos) -> dict:
    an = PR.analizar(archivos)
    return {(f["met"], f["ruta"]): f for f in an["filas"]} | {"no": an["no_probado"]}


def main() -> int:
    t = tabla(proyecto())
    v = "/api/v1/vehicles"

    def es(met, ruta, acceso, sev=None, nombre=""):
        f = t.get((met, ruta))
        comprueba(f"{nombre or met + ' ' + ruta}: {acceso}{' ' + sev if sev else ''}", bool(f) and f["acceso"] == acceso and (sev is None or f["sev"] == sev),
                  f and {k: f[k] for k in ("acceso", "sev", "nota", "ids", "perdido")})

    es("GET", v, PR.SESION, "", "lista propia")
    es("GET", v + "/{id}", PR.SESION, "MEDIA", "id sin mirar dueno, a traves del servicio")
    es("GET", v + "/{id}/bien", PR.DUENO, "", "consulta filtrando por dueno")
    es("PUT", v + "/{id}", PR.DUENO, "", "compara el dueno y corta")
    es("PATCH", v + "/{id}/log", PR.SESION, "ALTA", "compara pero solo lo apunta en el log")
    es("DELETE", v + "/{id}", PR.SESION, "ALTA", "borra por id sin mirar dueno")
    es("DELETE", v + "/borrar/{id}", PR.SESION, "ALTA", "segunda ruta de la misma anotacion")
    f = t.get(("GET", v + "/usuario/{userId}/{id}"), {})
    comprueba("el id del usuario viene en la ruta: NO es comprobar el dueno", f.get("acceso") == PR.SESION and f.get("sev") in ("ALTA", "MEDIA") and "no de la sesion" in f.get("nota", ""), f)
    f = t.get(("POST", v + "/lecturas"), {})
    comprueba("vehicleId dentro del cuerpo sin mirar dueno: aviso", f.get("sev") == "MEDIA" and f.get("ids") == ["vehicleId"], f)
    es("POST", v + "/lecturas-bien", PR.DUENO, "", "vehicleId en el cuerpo, filtrando por dueno")
    es("GET", v + "/{id}/anotada", PR.DUENO, "", "@PreAuthorize con #id y el usuario")
    f = t.get(("GET", v + "/{id}/perdida"), {})
    comprueba("servicio que no aparece: se dice, no se da por bueno", f.get("perdido") and f.get("sev") == "MEDIA", f)
    es("GET", v + "/{id}/consulta", PR.DUENO, "", "@Query con el dueno")
    es("GET", "/api/v1/admin/usuarios", PR.ROL, "", "hasRole en la cadena")
    es("GET", "/api/v1/administracion/admin", PR.SESION, "ALTA", "administracion que solo pide sesion")
    es("GET", "/api/v1/abierto/{id}", PR.PUBLICA, "MEDIA", "permitAll con metodo GET")
    es("POST", "/api/v1/abierto/{id}", PR.SESION, None, "el permitAll de GET no abre el POST")
    es("POST", "/api/v1/auth/login", PR.PUBLICA, "", "entrar es publico")
    comprueba("ruta con una constante que no se lee: no se sabe", any(k != "no" and x["perdido"] and "constante" in x["nota"] for k, x in t.items()))
    comprueba("los comentarios no crean rutas ni permisos", not any("truco" in k[1] for k in t if k != "no"))
    comprueba("ya no sale Spring entero como NO PROBADO", not any("Spring" in x for x in t["no"]), t["no"])

    sin = tabla(proyecto(SecurityConfig_java=SEGURIDAD.replace("@EnableMethodSecurity\n", "")))
    f = sin[("GET", v + "/{id}/anotada")]
    comprueba("@PreAuthorize sin @EnableMethodSecurity: no protege y lo dice", f["acceso"] == PR.SESION and f["sev"] and "no hace nada" in f["nota"], f)
    todo = tabla(proyecto(SecurityConfig_java=SEGURIDAD.replace("anyRequest().authenticated()", "anyRequest().permitAll()")))
    comprueba("anyRequest().permitAll(): borrar por id pasa a ser publico y ALTA", (todo[("DELETE", v + "/{id}")]["acceso"], todo[("DELETE", v + "/{id}")]["sev"]) == (PR.PUBLICA, "ALTA"))
    orden = tabla(proyecto(SecurityConfig_java=SEGURIDAD.replace(".requestMatchers(PUBLICAS).permitAll()", '.requestMatchers("/**").permitAll()')))
    comprueba("manda la primera regla: /** publico delante tapa a hasRole", orden[("GET", "/api/v1/admin/usuarios")]["acceso"] == PR.PUBLICA)
    for nombre, cambio in (("sin SecurityFilterChain", ""), ("dos cadenas", SEGURIDAD.replace("@Bean", "@Bean SecurityFilterChain otra(HttpSecurity h) { return h.build(); }\n @Bean")),
                           ("securityMatcher", SEGURIDAD.replace("http.csrf", 'http.securityMatcher("/x/**").csrf')),
                           ("regla con una variable", SEGURIDAD.replace("requestMatchers(PUBLICAS)", "requestMatchers(props.abiertas())"))):
        x = tabla(proyecto(SecurityConfig_java=cambio))
        comprueba(f"{nombre}: no se sabe, nunca protegida", x[("DELETE", v + "/{id}")]["acceso"] == PR.NO_SE_SABE and x[("DELETE", v + "/{id}")]["sev"] == "MEDIA", x[("DELETE", v + "/{id}")])
    api = tabla([(P + "Api.java", ".java", "public interface Api { @GetMapping(\"/x/{id}\") X x(Long id); }"), (P + "C.java", ".java", "@RestController class C implements Api { public X x(Long id) { return null; } }")])
    comprueba("rutas en una interfaz: NO PROBADO", any("interfaz" in x for x in api["no"]) and any("hereda" in x for x in api["no"]), api["no"])
    vacio = tabla([(P + "App.java", ".java", "@SpringBootApplication public class App {}")])
    comprueba("sin controladores todavia: lo dice", any("ningun controlador" in x for x in vacio["no"]), vacio["no"])
    kt = tabla([(P + "C.kt", ".kt", "@RestController class C { @GetMapping(\"/x\") fun x() = 1 }")])
    comprueba("Kotlin sigue saliendo NO PROBADO", any("Kotlin" in x for x in kt["no"]), kt["no"])
    print(f"{TOTAL - FALLOS}/{TOTAL} comprobaciones bien")
    return 1 if FALLOS else 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
