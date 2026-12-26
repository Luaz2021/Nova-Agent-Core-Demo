"""VENTANA DE CLAVES de Nova (06/12/2026). Tkinter, solo biblioteca estandar.

Tres modos: "gestion" (tabla de claves), "nueva" (el usuario pega la clave de NOMBRE) y "detectada" (la aduana retuvo algo
que parece una clave en el chat). La logica vive en Controlador (sin pantalla, testeable); Ventana solo pinta.
El valor de una clave NUNCA se imprime, ni se registra, ni sale en la tabla (solo los 3 ultimos caracteres).
"""

from __future__ import annotations

import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guardian_claves as G  # noqa: E402

TITULO = "Nova · Claves (solo en este equipo)"
AZUL = "#0F2240"
FONDO = "#F6F7F9"
LETRA = {"win32": "Segoe UI", "darwin": "Helvetica Neue"}.get(sys.platform, "DejaVu Sans")
ETIQUETA = {"funciona": "Funciona", "rechazada": "Rechazada", "sin_cuota": "Sin cuota", "sin_respuesta": "Sin respuesta",
            "sin_prueba": "Sin prueba posible", "dudosa": "Dudosa", "sin_probar": "Sin probar"}
MSG_NO_ES_CLAVE = "Copiado: pégalo en el chat con Ctrl+Shift+V (así la aduana no lo para)"
PREGUNTA_RECHAZADA = "El servicio la rechaza. ¿Guardarla igualmente?"


class Controlador:
    """Logica de la ventana, sin Tkinter. `confirmar(texto)->bool` y `copiar(texto)` los pone la interfaz."""

    def __init__(self, modo="gestion", nombre="", clave="", servicio=None, confirmar=None, copiar=None):
        self.modo = modo
        self.nombre = nombre
        self.clave = clave          # en modo detectada: lo cazado; en nueva: lo que escriba el usuario (via valor=)
        self.servicio = servicio
        self.confirmar = confirmar or (lambda texto: False)
        self.copiar = copiar or (lambda texto: None)
        self.estado = None          # ultimo estado de prueba
        self.detalle = ""
        self.resultado = {"guardada": False, "nombre": nombre, "tipo": None, "estado": None}

    # --- pruebas
    def probar(self, valor: str | None = None, nombre: str | None = None) -> tuple[str, str]:
        valor = (valor if valor is not None else self.clave).strip()
        nombre = nombre or self.nombre
        if not valor:
            self.estado, self.detalle = "sin_prueba", "no hay nada que probar"
        elif not G.RE_NOMBRE.match(nombre or ""):
            self.estado, self.detalle = "sin_prueba", "el nombre no es valido"
        else:
            self.estado, self.detalle = G.probar(nombre, valor, G._extra_de(nombre))
        return self.estado, self.detalle

    def probar_todas(self) -> list[tuple[str, str, str]]:
        salida = []
        for f in G.filas():
            e, d = G.probar_guardada(f["nombre"])
            salida.append((f["nombre"], e, d))
        return salida

    # --- guardar
    def _guardar(self, valor, nombre, tipo, preguntar_rechazada, probado=None) -> bool:
        valor = (valor if valor is not None else self.clave).strip()
        nombre = (nombre or self.nombre).strip()
        if not G.RE_NOMBRE.match(nombre):
            self.detalle = "Nombre no válido: MAYÚSCULAS_Y_GUIONES_BAJOS (ej. TRELLO_API_KEY)"
            return False
        if not valor:
            self.detalle = "No has pegado ninguna clave"
            return False
        existente = G.valor_de(nombre)
        if existente is not None and existente != valor and not self.confirmar(f"Ya existe {nombre}. ¿Sustituirla?"):
            self.detalle = "No se ha sustituido"
            return False
        estado, detalle = probado if probado else self.probar(valor, nombre)
        self.estado, self.detalle = estado, detalle
        if estado == "rechazada" and preguntar_rechazada and not self.confirmar(PREGUNTA_RECHAZADA):
            return False
        G.guardar(valor, nombre, tipo=tipo, estado=estado, servicio=self.servicio)
        self.nombre = nombre
        self.resultado = {"guardada": True, "nombre": nombre, "tipo": tipo, "estado": estado}
        return True

    def guardar(self, valor=None, nombre=None, probado=None) -> bool:
        """Guardar como clave real: prueba antes (o usa `probado`=(estado, detalle) ya hecho); si el servicio la
        rechaza, pregunta."""
        return self._guardar(valor, nombre, "real", True, probado)

    def guardar_como_prueba(self, valor=None, nombre=None, probado=None) -> bool:
        """Guardar marcada como clave de prueba (se prueba para anotar el estado, sin preguntar)."""
        return self._guardar(valor, nombre, "prueba", False, probado)

    es_de_prueba = guardar_como_prueba

    # --- modo detectada
    def no_es_clave(self) -> str:
        """Copia el texto original al portapapeles para pegarlo con Ctrl+Shift+V. No guarda nada."""
        self.copiar(self.clave)
        return MSG_NO_ES_CLAVE

    def descartar(self) -> None:
        """No guarda nada."""
        self.resultado = {"guardada": False, "nombre": self.nombre, "tipo": None, "estado": None}

    # --- gestion
    def borrar(self, nombre: str) -> bool:
        if not G.existe(nombre) or not self.confirmar(f"¿Borrar {nombre} de este equipo? No se puede deshacer."):
            return False
        G.borrar(nombre)
        return True

    def filas(self, nombre_resaltado: str | None = None) -> list[dict]:
        """Filas de la tabla (sin valores). Si hay fila nueva/detectada que aun no esta guardada, se añade resaltada."""
        filas = G.filas()
        for f in filas:
            f["resaltada"] = f["nombre"] == nombre_resaltado
        if nombre_resaltado and not any(f["nombre"] == nombre_resaltado for f in filas):
            filas.append({"nombre": nombre_resaltado, "servicio": self.servicio or G.servicio_de(nombre_resaltado),
                          "tipo": "(nueva)", "estado": "sin guardar",
                          "probada": "", "termina": f"...{self.clave.strip()[-3:]}" if self.clave.strip() else "",
                          "resaltada": True})
        return filas


class Ventana:
    def __init__(self, modo="gestion", nombre="", clave="", servicio=None):
        import tkinter as tk
        from tkinter import messagebox, ttk
        try:  # nitidez en pantallas escaladas (Windows)
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.tk, self.ttk, self.mb = tk, ttk, messagebox
        self.modo = modo
        self.raiz = tk.Tk()
        r = self.raiz
        r.title(TITULO)
        r.configure(bg=FONDO)
        r.attributes("-topmost", True)
        r.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.c = Controlador(modo, nombre, clave, servicio,
                             confirmar=lambda t: messagebox.askyesno("Nova · Claves", t, parent=r),
                             copiar=self._copiar)
        estilo = ttk.Style(r)
        try:
            estilo.theme_use("clam")
        except Exception:
            pass
        estilo.configure(".", background=FONDO, font=(LETRA, 10))
        estilo.configure("Treeview", rowheight=26, font=(LETRA, 10), background="white", fieldbackground="white")
        estilo.configure("Treeview.Heading", font=(LETRA, 10, "bold"), background="#E4E8EE", relief="flat")
        estilo.configure("Principal.TButton", background=AZUL, foreground="white", padding=(14, 7), font=(LETRA, 10, "bold"))
        estilo.map("Principal.TButton", background=[("active", "#1B3A6B"), ("disabled", "#8A94A6")])
        estilo.configure("TButton", padding=(12, 7))
        estilo.configure("Titulo.TLabel", font=(LETRA, 12, "bold"), foreground=AZUL)
        estilo.configure("Estado.TLabel", font=(LETRA, 10))

        marco = ttk.Frame(r, padding=16)
        marco.pack(fill="both", expand=True)
        self.var_nombre = tk.StringVar(value=nombre)
        self.var_valor = tk.StringVar()
        self.var_mostrar = tk.BooleanVar(value=False)
        self.var_msg = tk.StringVar(value="")

        if modo == "nueva":
            ttk.Label(marco, text=f"Pega aquí la clave para {nombre}", style="Titulo.TLabel").pack(anchor="w")
            fila = ttk.Frame(marco)
            fila.pack(fill="x", pady=(8, 4))
            self.entrada = ttk.Entry(fila, textvariable=self.var_valor, show="•", font=(LETRA, 11))
            self.entrada.pack(side="left", fill="x", expand=True, ipady=3)
            ttk.Checkbutton(fila, text="Mostrar", variable=self.var_mostrar, command=self._mostrar).pack(side="left", padx=8)
            self.entrada.focus_set()
        elif modo == "detectada":
            serv = servicio or G.servicio_de(nombre)
            cola = f"...{clave.strip()[-3:]}"
            ttk.Label(marco, text=f"He cazado en el chat algo que parece una clave de {serv}. No ha salido de tu ordenador.",
                      style="Titulo.TLabel", wraplength=700, justify="left").pack(anchor="w")
            ttk.Label(marco, text=f"Termina en {cola}").pack(anchor="w", pady=(2, 6))
            fila = ttk.Frame(marco)
            fila.pack(fill="x", pady=(0, 4))
            ttk.Label(fila, text="Nombre propuesto:").pack(side="left")
            self.entrada = ttk.Entry(fila, textvariable=self.var_nombre, font=(LETRA, 11), width=34)
            self.entrada.pack(side="left", padx=8, ipady=3)
            self.var_nombre.trace_add("write", lambda *_: self._refrescar())
        else:
            ttk.Label(marco, text="Claves guardadas en este equipo", style="Titulo.TLabel").pack(anchor="w")

        cols = ("nombre", "servicio", "tipo", "estado", "termina")
        caja = ttk.Frame(marco)
        caja.pack(fill="both", expand=True, pady=(8, 6))
        self.tabla = ttk.Treeview(caja, columns=cols, show="headings", height=8, selectmode="browse")
        for col, texto, ancho in (("nombre", "Nombre", 230), ("servicio", "Servicio", 130), ("tipo", "Tipo", 70),
                                  ("estado", "Estado", 130), ("termina", "Termina en", 90)):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, anchor="w")
        sb = ttk.Scrollbar(caja, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=sb.set)
        self.tabla.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tabla.tag_configure("resaltada", background="#FFF1C2")

        ttk.Label(marco, textvariable=self.var_msg, style="Estado.TLabel", wraplength=700, justify="left").pack(anchor="w", pady=(2, 8))

        botones = ttk.Frame(marco)
        botones.pack(fill="x")
        B = lambda t, f, estilo="TButton": ttk.Button(botones, text=t, command=f, style=estilo)
        if modo == "nueva":
            for b in (B("Probar", self.on_probar), B("Guardar", self.on_guardar, "Principal.TButton"),
                      B("Guardar como prueba", self.on_prueba), B("Cancelar", self.cerrar)):
                b.pack(side="left", padx=(0, 8))
        elif modo == "detectada":
            for b in (B("Probar", self.on_probar), B("Guardar", self.on_guardar, "Principal.TButton"),
                      B("Es de prueba", self.on_prueba), B("No es una clave", self.on_no_clave), B("Descartar", self.cerrar)):
                b.pack(side="left", padx=(0, 8))
        pie = ttk.Frame(marco)
        pie.pack(fill="x", pady=(10, 0))
        self.siguiente = None  # "Cambiar clave": nombre a reabrir en modo nueva al cerrar esta
        if modo == "gestion":
            ttk.Button(pie, text="Cambiar clave", command=self.on_cambiar, style="Principal.TButton").pack(side="left", padx=(0, 8))
        ttk.Button(pie, text="Probar todas", command=self.on_probar_todas).pack(side="left", padx=(0, 8))
        ttk.Button(pie, text="Borrar seleccionada", command=self.on_borrar).pack(side="left")
        ttk.Button(pie, text="Cerrar", command=self.cerrar).pack(side="right")

        self._refrescar()
        r.update_idletasks()
        w, h = 780, max(r.winfo_reqheight() + 20, 480)
        x, y = (r.winfo_screenwidth() - w) // 2, (r.winfo_screenheight() - h) // 3
        r.geometry(f"{w}x{h}+{x}+{max(y, 0)}")
        r.minsize(640, 420)
        r.lift()
        r.focus_force()

    # --- ayudas
    def _copiar(self, texto):
        self.raiz.clipboard_clear()
        self.raiz.clipboard_append(texto)
        self.raiz.update()

    def _mostrar(self):
        self.entrada.configure(show="" if self.var_mostrar.get() else "•")

    def _nombre(self):
        return self.var_nombre.get().strip() if self.modo == "detectada" else self.c.nombre

    def _valor(self):
        return self.var_valor.get().strip() if self.modo == "nueva" else self.c.clave

    def _refrescar(self):
        for i in self.tabla.get_children():
            self.tabla.delete(i)
        resaltado = self._nombre() if self.modo in ("nueva", "detectada") else None
        if self.modo == "nueva":
            self.c.clave = self.var_valor.get()
        for f in self.c.filas(resaltado if resaltado and G.RE_NOMBRE.match(resaltado) else None):
            self.tabla.insert("", "end", iid=f["nombre"], tags=("resaltada",) if f.get("resaltada") else (),
                              values=(f["nombre"], f["servicio"], f["tipo"], ETIQUETA.get(f["estado"], f["estado"]), f["termina"]))

    def _hilo(self, trabajo, al_acabar):
        """Red en segundo plano para no congelar la ventana."""
        def run():
            res = trabajo()
            try:
                self.raiz.after(0, lambda: al_acabar(res))
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    # --- acciones
    def on_probar(self):
        v, n = self._valor(), self._nombre()
        self.var_msg.set("Probando...")
        self._hilo(lambda: self.c.probar(v, n),
                   lambda r: self.var_msg.set(f"{ETIQUETA.get(r[0], r[0])}: {r[1]}"))

    def _tras_guardar(self, ok):
        if ok:
            self._refrescar()
            self.cerrar()
        else:
            if self.c.detalle:
                self.var_msg.set(self.c.detalle)

    def _guardar(self, funcion):
        self.var_msg.set("Probando y guardando...")
        v, n = self._valor(), self._nombre()
        self.c.nombre = n or self.c.nombre
        # la confirmacion (dialogo) debe hacerse en el hilo de la interfaz: primero la prueba, luego el resto
        def despues(probado):
            self._tras_guardar(funcion(v, n, probado))
        self._hilo(lambda: self.c.probar(v, n), despues)

    def on_guardar(self):
        self._guardar(self.c.guardar)

    def on_prueba(self):
        self._guardar(self.c.guardar_como_prueba)

    def on_no_clave(self):
        self.var_msg.set(self.c.no_es_clave())
        self.raiz.after(2500, self.cerrar)

    def on_probar_todas(self):
        self.var_msg.set("Probando todas...")
        def fin(res):
            self._refrescar()
            ok = sum(1 for _, e, _ in res if e == "funciona")
            self.var_msg.set(f"Probadas {len(res)}: {ok} funcionan")
        self._hilo(self.c.probar_todas, fin)

    def on_cambiar(self):
        sel = self.tabla.selection()
        if not sel:
            self.var_msg.set("Selecciona en la tabla la clave que quieres cambiar")
            return
        self.siguiente = sel[0]
        self.cerrar()

    def on_borrar(self):
        sel = self.tabla.selection()
        if not sel:
            self.var_msg.set("Selecciona una clave de la tabla")
            return
        if self.c.borrar(sel[0]):
            self.var_msg.set(f"{sel[0]} borrada")
            self._refrescar()

    def cerrar(self):
        try:
            self.raiz.destroy()
        except Exception:
            pass

    def correr(self) -> dict:
        self.raiz.mainloop()
        return self.c.resultado


def abrir(modo="gestion", nombre="", clave="", servicio=None) -> dict:
    """Abre la ventana y espera a que se cierre. Devuelve {guardada, nombre, tipo, estado}."""
    v = Ventana(modo, nombre, clave, servicio)
    res = v.correr()
    while getattr(v, "siguiente", None):  # "Cambiar clave": campo para pegar la nueva y vuelta a la lista
        v = Ventana("nueva", v.siguiente, "", None)
        res = v.correr()
        if modo == "gestion":
            v = Ventana("gestion")
            v.correr()
    return res


if __name__ == "__main__":
    abrir("gestion")
