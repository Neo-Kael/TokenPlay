# TokenPlay: tienda de licencias digitales con tokens (Python + Oracle)
import configparser
import hashlib
import hmac
import secrets
import sys
from datetime import datetime
from pathlib import Path

import oracledb
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from ttkbootstrap.dialogs import Messagebox, Querybox
from ttkbootstrap.style import ThemeDefinition

# Configuración general y colores
CONFIG_POR_DEFECTO = """[oracle]
usuario = SYSTEM
clave = admin
dsn = localhost:1521/XE
"""

VALOR_TOKEN = 0.25
FUENTE = "Segoe UI"
MIN_PASSWORD = 4
ORO = "#E3C779"

C_FONDO = "#0E1120"
C_SUPERFICIE = "#1A1F3A"
C_CAMPO = "#262E55"
C_BORDE = "#5A66A0"
C_TEXTO = "#E8EAF4"
C_TEXTO_SUAVE = "#9AA3C7"
C_FILA_PAR = "#151932"
C_FILA_IMPAR = "#1B2040"

TEMA_TOKENPLAY = ThemeDefinition(
    name="tokenplay",
    themetype="dark",
    colors={
        "primary": ORO,
        "secondary": "#37417A",
        "success": "#2ECC8F",
        "info": "#5AB1FF",
        "warning": "#F5A524",
        "danger": "#FF5D6C",
        "light": C_TEXTO,
        "dark": C_SUPERFICIE,
        "bg": C_FONDO,
        "fg": C_TEXTO,
        "selectbg": ORO,
        "selectfg": C_FONDO,
        "border": C_BORDE,
        "inputfg": "#FFFFFF",
        "inputbg": C_CAMPO,
        "active": "#2F3866",
    },
)


def carpeta_app():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def leer_config():
    ruta = carpeta_app() / "config.txt"
    if not ruta.exists():
        ruta.write_text(CONFIG_POR_DEFECTO, encoding="utf-8")
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(ruta, encoding="utf-8")
    return cfg


CFG = leer_config()
DB_USER = CFG["oracle"]["usuario"]
DB_PASS = CFG["oracle"]["clave"]
DB_DSN = CFG["oracle"]["dsn"]


# Conexión y acceso a la base de datos Oracle
def mensaje_error(exc):
    if isinstance(exc, oracledb.Error) and exc.args:
        texto = getattr(exc.args[0], "message", str(exc))
        primera = texto.splitlines()[0]
        if "ORA-200" in primera:
            return primera.split(":", 1)[1].strip()
        return texto
    return str(exc)


def hashear(password, salt=None):
    salt = salt or secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${h}"


def verificar(password, guardado):
    if "$" not in guardado:
        return False
    salt = guardado.split("$")[0]
    return hmac.compare_digest(hashear(password, salt), guardado)


def parsear_monto(cadena):
    return float(cadena.replace(",", "."))


class TokenPlayDB:
    def __init__(self):
        self.conn = oracledb.connect(user=DB_USER, password=DB_PASS, dsn=DB_DSN)

    def cerrar(self):
        try:
            self.conn.close()
        except oracledb.Error:
            pass

    def _llamar(self, proc, *params):
        with self.conn.cursor() as cur:
            cur.callproc(f"pkg_tokenplay.{proc}", list(params))

    def _con_salida(self, proc, tipo, *params):
        with self.conn.cursor() as cur:
            salida = cur.var(tipo)
            cur.callproc(f"pkg_tokenplay.{proc}", [*params, salida])
            return salida.getvalue()

    def _listar(self, proc, *params):
        with self.conn.cursor() as cur:
            ref = cur.var(oracledb.CURSOR)
            cur.callproc(f"pkg_tokenplay.{proc}", [*params, ref])
            cursor = ref.getvalue()
            filas = cursor.fetchall()
            cursor.close()
            return filas

    def registrar_usuario(self, nombre, email, password):
        return self._con_salida("sp_registrar_usuario", int, nombre, email, hashear(password))

    def registrar_admin(self, nombre, email, password):
        return self._con_salida("sp_registrar_admin", int, nombre, email, hashear(password))

    def iniciar_sesion(self, email, password):
        filas = self._listar("sp_buscar_usuario", email)
        if not filas:
            return None
        id_usuario, nombre, guardado, rol = filas[0]
        if not verificar(password, guardado):
            return None
        return {"id": id_usuario, "nombre": nombre, "rol": rol}

    def saldo(self, id_usuario):
        return self._con_salida("sp_saldo", float, id_usuario)

    def listar_usuarios(self):
        return self._listar("sp_listar_usuarios")

    def insertar_categoria(self, nombre):
        return self._con_salida("sp_insertar_categoria", int, nombre)

    def listar_categorias(self):
        return self._listar("sp_listar_categorias")

    def insertar_producto(self, id_categoria, nombre, tipo, precio):
        return self._con_salida("sp_insertar_producto", int, id_categoria, nombre, tipo, precio)

    def listar_catalogo(self):
        return self._listar("sp_listar_catalogo")

    def actualizar_precio(self, id_producto, precio):
        self._llamar("sp_actualizar_precio", id_producto, precio)

    def eliminar_producto(self, id_producto):
        self._llamar("sp_eliminar_producto", id_producto)

    def generar_licencias(self, id_producto, cantidad):
        self._llamar("sp_generar_licencias", id_producto, cantidad)

    def listar_licencias(self, id_producto):
        return self._listar("sp_listar_licencias", id_producto)

    def revocar_licencia(self, id_licencia):
        self._llamar("sp_revocar_licencia", id_licencia)

    def comprar(self, id_usuario, id_producto):
        self._llamar("sp_comprar", id_usuario, id_producto)

    def renovar(self, id_usuario, id_venta):
        self._llamar("sp_renovar", id_usuario, id_venta)

    def listar_compras(self, id_usuario):
        return self._listar("sp_listar_compras", id_usuario)

    def listar_ventas(self):
        return self._listar("sp_listar_ventas")

    def resumen_ventas(self):
        with self.conn.cursor() as cur:
            ventas, tokens, ingresos = cur.var(int), cur.var(float), cur.var(float)
            cur.callproc("pkg_tokenplay.sp_resumen_ventas", [ventas, tokens, ingresos])
            return ventas.getvalue(), tokens.getvalue(), ingresos.getvalue()

    def recargar(self, id_usuario, tokens, monto):
        return self._con_salida("sp_recargar", str, id_usuario, tokens, monto)

    def listar_facturas(self, id_usuario):
        return self._listar("sp_listar_facturas", id_usuario)


# Funciones de apoyo para la interfaz
def fmt(numero):
    return f"{float(numero):,.2f}"


def fmt_fecha(fecha):
    return fecha.strftime("%Y-%m-%d %H:%M") if fecha else "—"


def estado_compra(estado_licencia, fecha_fin):
    if estado_licencia == "REVOCADA":
        return "Revocada"
    if fecha_fin is None:
        return "Permanente"
    return "Vencida" if fecha_fin < datetime.now() else "Vigente"


def confirmar(mensaje, titulo="Confirmar"):
    resp = Messagebox.show_question(mensaje, titulo, buttons=["No:secondary", "Sí:primary"])
    return resp == "Sí"


def encabezado(parent, titulo, subtitulo):
    barra = ttk.Frame(parent, bootstyle=DARK, padding=(24, 14))
    barra.pack(fill=X)
    textos = ttk.Frame(barra, bootstyle=DARK)
    textos.pack(side=LEFT)
    ttk.Label(textos, text=titulo, font=(FUENTE, 22, "bold"), foreground=ORO,
              bootstyle="inverse-dark").pack(anchor=W)
    ttk.Label(textos, text=subtitulo, foreground=C_TEXTO_SUAVE, font=(FUENTE, 10),
              bootstyle="inverse-dark").pack(anchor=W)
    ttk.Frame(parent, bootstyle=PRIMARY, height=3).pack(fill=X)
    return barra


def tarjeta(parent, titulo, padding=16):
    caja = ttk.Labelframe(parent, text=f" {titulo} ", padding=padding, bootstyle=PRIMARY)
    ttk.Style().configure("primary.TLabelframe.Label", font=(FUENTE, 10, "bold"))
    return caja


def tarjeta_dato(parent, titulo):
    marco = ttk.Frame(parent, bootstyle=DARK, padding=(18, 12))
    ttk.Label(marco, text=titulo.upper(), font=(FUENTE, 8, "bold"), foreground=C_TEXTO_SUAVE,
              bootstyle="inverse-dark").pack(anchor=W)
    valor = ttk.Label(marco, text="—", font=(FUENTE, 20, "bold"), foreground=ORO,
                      bootstyle="inverse-dark")
    valor.pack(anchor=W, pady=(2, 0))
    return marco, valor


def crear_tabla(parent, columnas):
    marco = ttk.Frame(parent, bootstyle=SECONDARY, padding=1)
    tabla = ttk.Treeview(marco, columns=[c[0] for c in columnas], show="headings",
                         selectmode="browse", height=5)
    for clave, titulo, ancho in columnas:
        tabla.heading(clave, text=titulo, anchor=W)
        tabla.column(clave, width=ancho, anchor=W)
    barra = ttk.Scrollbar(marco, orient=VERTICAL, command=tabla.yview, bootstyle="secondary-round")
    tabla.configure(yscrollcommand=barra.set)
    tabla.tag_configure("par", background=C_FILA_PAR)
    tabla.tag_configure("impar", background=C_FILA_IMPAR)
    tabla.tag_configure("mal", foreground="#FF8A94")
    tabla.tag_configure("apagado", foreground=C_TEXTO_SUAVE)
    tabla.pack(side=LEFT, fill=BOTH, expand=True)
    barra.pack(side=RIGHT, fill=Y)
    return marco, tabla


ESTADOS_MAL = {"VENCIDA", "REVOCADA"}
ESTADOS_APAGADO = {"VENDIDA", "USADA"}


def llenar(tabla, filas):
    tabla.delete(*tabla.get_children())
    for i, fila in enumerate(filas):
        etiquetas = ["par" if i % 2 == 0 else "impar"]
        for valor in fila:
            texto = str(valor).upper()
            if texto in ESTADOS_MAL:
                etiquetas.append("mal")
            elif texto in ESTADOS_APAGADO:
                etiquetas.append("apagado")
        tabla.insert("", END, iid=str(fila[0]), values=fila, tags=etiquetas)


def seleccionado(tabla, texto):
    sel = tabla.selection()
    if not sel:
        Messagebox.show_warning(f"Selecciona {texto}.", "Aviso")
        return None
    return sel[0]


class Pestana(ttk.Frame):
    def __init__(self, master, principal):
        super().__init__(master, padding=18)
        self.principal = principal
        self.db = principal.db

    def refrescar(self):
        pass


# Pantallas del cliente
class TabCatalogo(Pestana):
    def __init__(self, master, principal):
        super().__init__(master, principal)
        self.datos = []

        barra = ttk.Frame(self)
        barra.pack(fill=X, pady=(0, 12))
        ttk.Label(barra, text="Categoría:").pack(side=LEFT)
        self.cmb = ttk.Combobox(barra, state="readonly", width=25, values=["Todas"])
        self.cmb.set("Todas")
        self.cmb.pack(side=LEFT, padx=6)
        self.cmb.bind("<<ComboboxSelected>>", lambda _: self.mostrar())
        ttk.Button(barra, text="Actualizar", bootstyle="secondary",
                   command=self.refrescar).pack(side=LEFT)

        cols = [("id", "ID", 50), ("cat", "Categoría", 150), ("nom", "Producto", 280),
                ("tipo", "Tipo", 110), ("precio", "Precio (tokens)", 110), ("stock", "Stock", 70)]
        marco, self.tabla = crear_tabla(self, cols)
        marco.pack(fill=BOTH, expand=True)

        ttk.Button(self, text="Comprar seleccionado", bootstyle=SUCCESS,
                   command=self.comprar).pack(anchor=E, pady=(12, 0))

    def refrescar(self):
        try:
            self.datos = self.db.listar_catalogo()
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al consultar")
            return
        categorias = ["Todas"] + sorted({f[1] for f in self.datos})
        self.cmb["values"] = categorias
        if self.cmb.get() not in categorias:
            self.cmb.set("Todas")
        self.mostrar()

    def mostrar(self):
        filtro = self.cmb.get()
        filas = [(f[0], f[1], f[2], f[3], fmt(f[4]), f[5])
                 for f in self.datos if filtro == "Todas" or f[1] == filtro]
        llenar(self.tabla, filas)

    def comprar(self):
        iid = seleccionado(self.tabla, "un producto")
        if not iid:
            return
        producto = next(f for f in self.datos if str(f[0]) == iid)
        if not confirmar(f"¿Comprar '{producto[2]}' por {fmt(producto[4])} tokens?", "Confirmar compra"):
            return
        try:
            self.db.comprar(self.principal.usuario["id"], producto[0])
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "No se pudo comprar")
            return
        Messagebox.show_info("Compra exitosa. Tu licencia está en 'Mis compras'.", "Listo")
        self.principal.actualizar_saldo()
        self.refrescar()


class TabRecargas(Pestana):
    def __init__(self, master, principal):
        super().__init__(master, principal)

        form = tarjeta(self, "Nueva recarga (pago simulado)")
        form.pack(fill=X)
        ttk.Label(form, text="Tokens a comprar:").grid(row=0, column=0, sticky=E)
        self.var = ttk.StringVar()
        self.var.trace_add("write", self.calcular)
        ttk.Entry(form, textvariable=self.var, width=15).grid(row=0, column=1, padx=8)
        self.lbl_monto = ttk.Label(form, text="Monto a pagar: —", bootstyle=PRIMARY, font=(FUENTE, 12, "bold"))
        self.lbl_monto.grid(row=0, column=2, padx=15)
        ttk.Button(form, text="Recargar", bootstyle=SUCCESS, command=self.recargar).grid(row=0, column=3)
        ttk.Label(form, text=f"1 token = ${VALOR_TOKEN:,.2f}", foreground=C_TEXTO_SUAVE).grid(row=1, column=0, columnspan=4, sticky=W, pady=(8, 0))

        ttk.Label(self, text="Mis facturas", font=(FUENTE, 12, "bold"), foreground=ORO).pack(anchor=W, pady=(18, 8))
        cols = [("id", "ID", 50), ("num", "N.º factura", 160), ("fecha", "Fecha", 160),
                ("tokens", "Tokens", 100), ("total", "Total pagado", 120)]
        marco, self.tabla = crear_tabla(self, cols)
        marco.pack(fill=BOTH, expand=True)

    def calcular(self, *_):
        try:
            tokens = parsear_monto(self.var.get())
            self.lbl_monto.config(text=f"Monto a pagar: ${tokens * VALOR_TOKEN:,.2f}")
        except ValueError:
            self.lbl_monto.config(text="Monto a pagar: —")

    def refrescar(self):
        try:
            facturas = self.db.listar_facturas(self.principal.usuario["id"])
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al consultar")
            return
        llenar(self.tabla, [(f[0], f[1], fmt_fecha(f[2]), fmt(f[3]), fmt(f[4])) for f in facturas])

    def recargar(self):
        try:
            tokens = round(parsear_monto(self.var.get()), 2)
        except ValueError:
            Messagebox.show_warning("Escribe una cantidad válida de tokens.", "Recargar")
            return
        if tokens < 1 or tokens > 10000:
            Messagebox.show_warning("La cantidad debe estar entre 1 y 10.000 tokens.", "Recargar")
            return
        monto = round(tokens * VALOR_TOKEN, 2)
        if not confirmar(f"¿Pagar ${monto:,.2f} por {tokens:,.2f} tokens?"):
            return
        try:
            factura = self.db.recargar(self.principal.usuario["id"], tokens, monto)
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al recargar")
            return
        Messagebox.show_info(f"Se acreditaron {tokens:,.2f} tokens.\nFactura: {factura}", "Recarga exitosa")
        self.var.set("")
        self.principal.actualizar_saldo()
        self.refrescar()


class TabCompras(Pestana):
    def __init__(self, master, principal):
        super().__init__(master, principal)
        self.datos = {}

        cols = [("id", "ID", 45), ("prod", "Producto", 190), ("tipo", "Tipo", 110),
                ("cod", "Licencia", 220), ("tokens", "Tokens", 70),
                ("ini", "Inicio", 130), ("fin", "Vence", 130), ("est", "Estado", 90)]
        marco, self.tabla = crear_tabla(self, cols)
        marco.pack(fill=BOTH, expand=True)

        botones = ttk.Frame(self)
        botones.pack(anchor=E, pady=(12, 0))
        ttk.Button(botones, text="Copiar licencia", bootstyle="secondary",
                   command=self.copiar).pack(side=LEFT, padx=4)
        ttk.Button(botones, text="Renovar suscripción", bootstyle=PRIMARY,
                   command=self.renovar).pack(side=LEFT)

    def refrescar(self):
        try:
            compras = self.db.listar_compras(self.principal.usuario["id"])
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al consultar")
            return
        self.datos = {}
        filas = []
        for idv, prod, tipo, cod, tokens, ini, fin, est in compras:
            self.datos[str(idv)] = {"codigo": cod, "tipo": tipo, "producto": prod}
            filas.append((idv, prod, tipo, cod, fmt(tokens), fmt_fecha(ini), fmt_fecha(fin),
                          estado_compra(est, fin)))
        llenar(self.tabla, filas)

    def copiar(self):
        iid = seleccionado(self.tabla, "una compra")
        if iid:
            self.clipboard_clear()
            self.clipboard_append(self.datos[iid]["codigo"])
            Messagebox.show_info("La licencia se copió al portapapeles.", "Copiado")

    def renovar(self):
        iid = seleccionado(self.tabla, "una compra")
        if not iid:
            return
        info = self.datos[iid]
        if info["tipo"] != "SUSCRIPCION":
            Messagebox.show_warning("Solo las suscripciones se pueden renovar.", "Renovar")
            return
        if not confirmar(f"¿Renovar '{info['producto']}'? Se cobrará de nuevo su precio."):
            return
        try:
            self.db.renovar(self.principal.usuario["id"], int(iid))
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "No se pudo renovar")
            return
        Messagebox.show_info("Suscripción renovada exitosamente.", "Listo")
        self.principal.actualizar_saldo()
        self.refrescar()


# Pantallas del administrador
class TabProductos(Pestana):
    def __init__(self, master, principal):
        super().__init__(master, principal)

        f1 = tarjeta(self, "Categorías")
        f1.pack(fill=X)
        self.var_cat = ttk.StringVar()
        ttk.Label(f1, text="Nueva categoría:").pack(side=LEFT)
        ttk.Entry(f1, textvariable=self.var_cat, width=25).pack(side=LEFT, padx=6)
        ttk.Button(f1, text="Agregar", bootstyle=PRIMARY, command=self.agregar_categoria).pack(side=LEFT)

        f2 = tarjeta(self, "Nuevo producto")
        f2.pack(fill=X, pady=12)
        ttk.Label(f2, text="Categoría:").grid(row=0, column=0, sticky=E, pady=4)
        self.cmb_cat = ttk.Combobox(f2, state="readonly", width=22)
        self.cmb_cat.grid(row=0, column=1, padx=6)
        ttk.Label(f2, text="Nombre:").grid(row=0, column=2, sticky=E, padx=(12, 0))
        self.var_nom = ttk.StringVar()
        ttk.Entry(f2, textvariable=self.var_nom, width=28).grid(row=0, column=3, padx=6)
        ttk.Label(f2, text="Tipo:").grid(row=1, column=0, sticky=E, pady=6)
        self.cmb_tipo = ttk.Combobox(f2, state="readonly", width=22, values=["UNICA", "SUSCRIPCION"])
        self.cmb_tipo.set("UNICA")
        self.cmb_tipo.grid(row=1, column=1, padx=6)
        ttk.Label(f2, text="Precio (tokens):").grid(row=1, column=2, sticky=E, padx=(12, 0))
        self.var_precio = ttk.StringVar()
        ttk.Entry(f2, textvariable=self.var_precio, width=12).grid(row=1, column=3, sticky=W, padx=6)
        ttk.Button(f2, text="Agregar producto", bootstyle=SUCCESS, command=self.agregar_producto).grid(row=1, column=4, padx=10)

        cols = [("id", "ID", 50), ("cat", "Categoría", 150), ("nom", "Producto", 280),
                ("tipo", "Tipo", 110), ("precio", "Precio", 90), ("stock", "Stock", 70)]
        marco, self.tabla = crear_tabla(self, cols)
        marco.pack(fill=BOTH, expand=True)

        botones = ttk.Frame(self)
        botones.pack(anchor=E, pady=(12, 0))
        ttk.Button(botones, text="Cambiar precio", bootstyle="secondary", command=self.cambiar_precio).pack(side=LEFT, padx=4)
        ttk.Button(botones, text="Eliminar producto", bootstyle=DANGER, command=self.eliminar).pack(side=LEFT)

    def refrescar(self):
        try:
            cats = self.db.listar_categorias()
            catalogo = self.db.listar_catalogo()
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al consultar")
            return
        self.cmb_cat["values"] = [f"{i} - {n}" for i, n in cats]
        if cats and not self.cmb_cat.get():
            self.cmb_cat.current(0)
        llenar(self.tabla, [(f[0], f[1], f[2], f[3], fmt(f[4]), f[5]) for f in catalogo])

    def agregar_categoria(self):
        nombre = self.var_cat.get().strip()
        if not nombre:
            Messagebox.show_warning("Escribe el nombre de la categoría.", "Categorías")
            return
        try:
            self.db.insertar_categoria(nombre)
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al guardar")
            return
        self.var_cat.set("")
        self.refrescar()

    def agregar_producto(self):
        nombre = self.var_nom.get().strip()
        cat_sel = self.cmb_cat.get()
        if not nombre or not cat_sel:
            Messagebox.show_warning("Completa categoría y nombre.", "Productos")
            return
        try:
            precio = round(parsear_monto(self.var_precio.get()), 2)
            id_cat = int(cat_sel.split(" - ")[0])
        except (ValueError, IndexError):
            Messagebox.show_warning("Precio o categoría inválida.", "Productos")
            return
        try:
            self.db.insertar_producto(id_cat, nombre, self.cmb_tipo.get(), precio)
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al guardar")
            return
        self.var_nom.set("")
        self.var_precio.set("")
        self.refrescar()

    def cambiar_precio(self):
        iid = seleccionado(self.tabla, "un producto")
        if not iid:
            return
        nuevo = Querybox.get_float("Nuevo precio en tokens:", "Cambiar precio", minvalue=0, parent=self)
        if nuevo is None:
            return
        try:
            self.db.actualizar_precio(int(iid), round(nuevo, 2))
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al actualizar")
            return
        self.refrescar()

    def eliminar(self):
        iid = seleccionado(self.tabla, "un producto")
        if not iid:
            return
        if not confirmar("¿Eliminar el producto seleccionado?"):
            return
        try:
            self.db.eliminar_producto(int(iid))
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "No se puede eliminar")
            return
        self.refrescar()


class TabLicencias(Pestana):
    def __init__(self, master, principal):
        super().__init__(master, principal)

        barra = ttk.Frame(self)
        barra.pack(fill=X)
        ttk.Label(barra, text="Producto:").pack(side=LEFT)
        self.cmb = ttk.Combobox(barra, state="readonly", width=45)
        self.cmb.pack(side=LEFT, padx=6)
        self.cmb.bind("<<ComboboxSelected>>", lambda _: self.cargar_licencias())

        form = tarjeta(self, "Generar licencias automáticas")
        form.pack(fill=X, pady=12)
        ttk.Label(form, text="Cantidad:").pack(side=LEFT)
        self.spin = ttk.Spinbox(form, from_=1, to=100, width=6)
        self.spin.set(5)
        self.spin.pack(side=LEFT, padx=6)
        ttk.Button(form, text="Generar", bootstyle=SUCCESS, command=self.generar).pack(side=LEFT, padx=6)
        ttk.Label(form, text="Formato: XXXXX-XXXXX-XXXXX-XXXXX", foreground=C_TEXTO_SUAVE).pack(side=LEFT, padx=10)

        cols = [("id", "ID", 60), ("cod", "Código", 350), ("est", "Estado", 120)]
        marco, self.tabla = crear_tabla(self, cols)
        marco.pack(fill=BOTH, expand=True)

        ttk.Button(self, text="Revocar licencia seleccionada", bootstyle=DANGER, command=self.revocar).pack(anchor=E, pady=(12, 0))

    def refrescar(self):
        try:
            productos = self.db.listar_catalogo()
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al consultar")
            return
        self.cmb["values"] = [f"{f[0]} - {f[2]}" for f in productos]
        if productos and not self.cmb.get():
            self.cmb.current(0)
        self.cargar_licencias()

    def cargar_licencias(self):
        val = self.cmb.get()
        if not val:
            llenar(self.tabla, [])
            return
        try:
            id_prod = int(val.split(" - ")[0])
            llenar(self.tabla, self.db.listar_licencias(id_prod))
        except (ValueError, Exception) as e:
            Messagebox.show_error(mensaje_error(e), "Error al consultar")

    def generar(self):
        val = self.cmb.get()
        if not val:
            Messagebox.show_warning("Selecciona un producto.", "Licencias")
            return
        try:
            id_prod = int(val.split(" - ")[0])
            cantidad = int(self.spin.get())
            self.db.generar_licencias(id_prod, cantidad)
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al generar")
            return
        Messagebox.show_info(f"Se generaron {cantidad} licencias.", "Listo")
        self.cargar_licencias()

    def revocar(self):
        iid = seleccionado(self.tabla, "una licencia")
        if not iid:
            return
        if not confirmar("¿Revocar esta licencia? No se puede deshacer."):
            return
        try:
            self.db.revocar_licencia(int(iid))
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "No se pudo revocar")
            return
        Messagebox.show_info("Licencia revocada.", "Listo")
        self.cargar_licencias()


class TabVentas(Pestana):
    def __init__(self, master, principal):
        super().__init__(master, principal)
        resumen = ttk.Frame(self)
        resumen.pack(fill=X, pady=(0, 14))
        self.lbl_ventas = self._dato(resumen, "Ventas")
        self.lbl_tokens = self._dato(resumen, "Tokens gastados")
        self.lbl_ingresos = self._dato(resumen, "Ingresos por recargas")
        cols = [("id", "ID", 50), ("usr", "Usuario", 140), ("prod", "Producto", 220),
                ("cod", "Licencia", 220), ("tokens", "Tokens", 70),
                ("ini", "Inicio", 130), ("fin", "Fin", 130)]
        marco, self.tabla = crear_tabla(self, cols)
        marco.pack(fill=BOTH, expand=True)

    @staticmethod
    def _dato(padre, titulo):
        marco, valor = tarjeta_dato(padre, titulo)
        marco.pack(side=LEFT, fill=X, expand=True, padx=(0, 12))
        return valor

    def refrescar(self):
        try:
            n, tokens, ingresos = self.db.resumen_ventas()
            ventas = self.db.listar_ventas()
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al consultar")
            return
        self.lbl_ventas.config(text=str(n))
        self.lbl_tokens.config(text=fmt(tokens))
        self.lbl_ingresos.config(text=f"${fmt(ingresos)}")
        llenar(self.tabla, [(v[0], v[1], v[2], v[3], fmt(v[4]), fmt_fecha(v[5]), fmt_fecha(v[6]))
                            for v in ventas])


class TabUsuarios(Pestana):
    def __init__(self, master, principal):
        super().__init__(master, principal)
        
        form = tarjeta(self, "Registrar nuevo Administrador")
        form.pack(fill=X, pady=(0, 12))

        ttk.Label(form, text="Nombre:").grid(row=0, column=0, sticky=E, padx=4)
        self.var_nom = ttk.StringVar()
        ttk.Entry(form, textvariable=self.var_nom, width=20).grid(row=0, column=1, padx=4)

        ttk.Label(form, text="Correo:").grid(row=0, column=2, sticky=E, padx=4)
        self.var_email = ttk.StringVar()
        ttk.Entry(form, textvariable=self.var_email, width=24).grid(row=0, column=3, padx=4)

        ttk.Label(form, text="Contraseña:").grid(row=0, column=4, sticky=E, padx=4)
        self.var_pw = ttk.StringVar()
        ttk.Entry(form, textvariable=self.var_pw, show="*", width=18).grid(row=0, column=5, padx=4)

        ttk.Button(form, text="Crear Admin", bootstyle=SUCCESS, command=self.crear_admin).grid(row=0, column=6, padx=8)

        cols = [("id", "ID", 50), ("nom", "Nombre", 200), ("mail", "Correo", 260),
                ("saldo", "Saldo tokens", 110), ("rol", "Rol", 90)]
        marco, self.tabla = crear_tabla(self, cols)
        marco.pack(fill=BOTH, expand=True)

    def crear_admin(self):
        nombre = self.var_nom.get().strip()
        email = self.var_email.get().strip()
        pw = self.var_pw.get()

        if not nombre or "@" not in email:
            Messagebox.show_warning("Ingresa un nombre y un correo válido.", "Registro Admin")
            return
        if len(pw) < MIN_PASSWORD:
            Messagebox.show_warning(f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres.", "Registro Admin")
            return

        try:
            self.db.registrar_admin(nombre, email, pw)
            Messagebox.show_info(f"Administrador '{nombre}' creado exitosamente.", "Éxito")
            self.var_nom.set("")
            self.var_email.set("")
            self.var_pw.set("")
            self.refrescar()
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al registrar admin")

    def refrescar(self):
        try:
            usuarios = self.db.listar_usuarios()
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al consultar")
            return
        llenar(self.tabla, [(u[0], u[1], u[2], fmt(u[3]), u[4]) for u in usuarios])


# Login, ventana principal y arranque
class RegistroDialog(ttk.Toplevel):
    def __init__(self, master, db):
        super().__init__(master=master)
        self.db = db
        self.title("Crear cuenta")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        ttk.Frame(self, bootstyle=PRIMARY, height=3).pack(fill=X)
        marco = ttk.Frame(self, bootstyle=DARK, padding=(36, 28))
        marco.pack(fill=BOTH, expand=True)
        ttk.Label(marco, text="Crear cuenta", font=(FUENTE, 18, "bold"), foreground=ORO,
                  bootstyle="inverse-dark").pack(anchor=W)
        ttk.Label(marco, text="Regístrate para comprar licencias con tokens",
                  foreground=C_TEXTO_SUAVE, bootstyle="inverse-dark").pack(anchor=W, pady=(0, 18))

        self.campos = {}
        datos = [("nombre", "Nombre", False), ("email", "Correo", False),
                 ("pw", "Contraseña", True), ("pw2", "Repetir contraseña", True)]
        for clave, texto, oculto in datos:
            ttk.Label(marco, text=texto, font=(FUENTE, 9, "bold"),
                      bootstyle="inverse-dark").pack(anchor=W)
            entrada = ttk.Entry(marco, width=34, font=(FUENTE, 11), show="*" if oculto else "")
            entrada.pack(fill=X, pady=(4, 12))
            self.campos[clave] = entrada
        ttk.Button(marco, text="Crear cuenta", bootstyle=SUCCESS,
                   command=self.crear).pack(fill=X, pady=(10, 0))
        self.campos["nombre"].focus()
        self.place_window_center()

    def crear(self):
        nombre = self.campos["nombre"].get().strip()
        email = self.campos["email"].get().strip()
        pw = self.campos["pw"].get()
        pw2 = self.campos["pw2"].get()
        if not nombre or "@" not in email:
            Messagebox.show_warning("Escribe un nombre y un correo válido.", "Registro", parent=self)
            return
        if len(pw) < MIN_PASSWORD:
            Messagebox.show_warning(f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres.", "Registro", parent=self)
            return
        if pw != pw2:
            Messagebox.show_warning("Las contraseñas no coinciden.", "Registro", parent=self)
            return
        try:
            self.db.registrar_usuario(nombre, email, pw)
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al registrar", parent=self)
            return
        Messagebox.show_info("Cuenta creada. Ya puedes iniciar sesión.", "Listo", parent=self)
        self.destroy()


class LoginFrame(ttk.Frame):
    def __init__(self, app):
        super().__init__(app)
        self.app = app

        borde = ttk.Frame(self, bootstyle=PRIMARY, padding=(0, 4, 0, 0))
        borde.place(relx=0.5, rely=0.5, anchor=CENTER)
        caja = ttk.Frame(borde, bootstyle=DARK, padding=(48, 36))
        caja.pack(fill=BOTH, expand=True)

        ttk.Label(caja, text="TokenPlay", font=(FUENTE, 32, "bold"), foreground=ORO,
                  bootstyle="inverse-dark").pack()
        ttk.Label(caja, text="Tienda de licencias digitales", foreground=C_TEXTO_SUAVE,
                  bootstyle="inverse-dark").pack(pady=(0, 26))

        ttk.Label(caja, text="Correo", font=(FUENTE, 9, "bold"), bootstyle="inverse-dark").pack(anchor=W)
        self.email = ttk.Entry(caja, width=34, font=(FUENTE, 11))
        self.email.pack(fill=X, pady=(4, 14))

        ttk.Label(caja, text="Contraseña", font=(FUENTE, 9, "bold"), bootstyle="inverse-dark").pack(anchor=W)
        self.pw = ttk.Entry(caja, width=34, font=(FUENTE, 11), show="*")
        self.pw.pack(fill=X, pady=(4, 0))

        ttk.Button(caja, text="Ingresar", bootstyle=PRIMARY, command=self.ingresar).pack(fill=X, pady=(24, 10))

        fila = ttk.Frame(caja, bootstyle=DARK)
        fila.pack()
        ttk.Label(fila, text="¿No tienes cuenta?", foreground=C_TEXTO_SUAVE,
                  bootstyle="inverse-dark").pack(side=LEFT)
        link = ttk.Label(fila, text="Regístrate", foreground=ORO, cursor="hand2",
                         font=(FUENTE, 10, "bold", "underline"), bootstyle="inverse-dark")
        link.pack(side=LEFT, padx=(6, 0))
        link.bind("<Button-1>", lambda _: RegistroDialog(app, app.db))

        self.pw.bind("<Return>", lambda _: self.ingresar())
        self.email.bind("<Return>", lambda _: self.pw.focus())
        self.email.focus()

    def ingresar(self):
        email, pw = self.email.get().strip(), self.pw.get()
        if not email or not pw:
            Messagebox.show_warning("Escribe tu correo y contraseña.", "Ingresar")
            return
        try:
            usuario = self.app.db.iniciar_sesion(email, pw)
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al ingresar")
            return
        if usuario is None:
            Messagebox.show_error("Correo o contraseña incorrectos.", "Ingresar")
            return
        self.app.mostrar_principal(usuario)


class PrincipalFrame(ttk.Frame):
    def __init__(self, app):
        super().__init__(app)
        self.db = app.db
        self.usuario = app.usuario

        barra = encabezado(self, "TokenPlay", f"{self.usuario['nombre']} ({self.usuario['rol']})")
        ttk.Button(barra, text="Cerrar sesión", bootstyle="secondary", command=app.mostrar_login).pack(side=RIGHT)
        self.lbl_saldo = ttk.Label(barra, bootstyle="inverse-primary", padding=(16, 7), font=(FUENTE, 12, "bold"))
        self.lbl_saldo.pack(side=RIGHT, padx=18)

        if self.usuario["rol"] == "ADMIN":
            pestanas = [("Productos", TabProductos), ("Licencias", TabLicencias),
                        ("Ventas", TabVentas), ("Usuarios", TabUsuarios)]
        else:
            pestanas = [("Catálogo", TabCatalogo), ("Recargar tokens", TabRecargas),
                        ("Mis compras", TabCompras)]

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill=BOTH, expand=True, padx=18, pady=16)
        for texto, clase in pestanas:
            self.nb.add(clase(self.nb, self), text=texto)

        self.nb.bind("<<NotebookTabChanged>>", self.al_cambiar_pestana)
        self.al_cambiar_pestana()

    def al_cambiar_pestana(self, _evento=None):
        self.actualizar_saldo()
        self.nb.nametowidget(self.nb.select()).refrescar()

    def actualizar_saldo(self):
        try:
            saldo = self.db.saldo(self.usuario["id"])
        except Exception as e:
            Messagebox.show_error(mensaje_error(e), "Error al consultar el saldo")
            return
        etiqueta = "Tokens recaudados" if self.usuario["rol"] == "ADMIN" else "Saldo"
        self.lbl_saldo.config(text=f"◆  {etiqueta}: {fmt(saldo)} tokens")


class App(ttk.Window):
    def __init__(self, db):
        super().__init__(title="TokenPlay", themename="darkly", size=(1150, 720), minsize=(1000, 660))
        self.db = db
        self.usuario = None
        self.frame = None
        self.aplicar_estilo()
        self.place_window_center()
        
        ruta_icono = carpeta_app() / "icono.ico"
        if ruta_icono.exists():
            try:
                self.iconbitmap(ruta_icono)
            except Exception:
                pass

        self.protocol("WM_DELETE_WINDOW", self.cerrar_app)
        self.mostrar_login()

    def aplicar_estilo(self):
        st = self.style
        st.register_theme(TEMA_TOKENPLAY)
        st.theme_use("tokenplay")
        st.configure("TButton", font=(FUENTE, 10, "bold"), padding=(16, 8))
        st.configure("TEntry", padding=(8, 7))
        st.configure("TCombobox", padding=(8, 7))
        st.configure("TSpinbox", padding=(8, 7))
        st.configure("TNotebook.Tab", font=(FUENTE, 10, "bold"), padding=(22, 10))
        st.configure("Treeview", font=(FUENTE, 10), rowheight=32, borderwidth=0, fieldbackground=C_FILA_PAR)
        st.map("Treeview", fieldbackground=[("!disabled", C_FILA_PAR)])
        st.configure("Treeview.Heading", font=(FUENTE, 10, "bold"), background=C_SUPERFICIE,
                     foreground=ORO, relief="flat", padding=(8, 10))
        st.map("Treeview.Heading", background=[("active", "#2F3866")])

    def cambiar(self, clase):
        if self.frame:
            self.frame.destroy()
        self.frame = clase(self)
        self.frame.pack(fill=BOTH, expand=True)

    def mostrar_login(self):
        self.usuario = None
        self.cambiar(LoginFrame)

    def mostrar_principal(self, usuario):
        self.usuario = usuario
        self.cambiar(PrincipalFrame)

    def cerrar_app(self):
        self.db.cerrar()
        self.destroy()

    def report_callback_exception(self, tipo, error, rastro):
        Messagebox.show_error(f"Ocurrió un error inesperado:\n{error}", "Error")


if __name__ == "__main__":
    try:
        db = TokenPlayDB()
    except Exception as e:
        Messagebox.show_error(
            f"No se pudo iniciar:\n{mensaje_error(e)}\n\n"
            "Revisa config.txt (usuario, clave, dsn) y que la base de datos esté lista.",
            "Conexión")
        raise SystemExit(1)
    App(db).mainloop()