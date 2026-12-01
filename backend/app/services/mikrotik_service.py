"""Cliente para operar routers MikroTik (colas, PPPoE, address-list y diagnóstico)."""

from collections import Counter
import ipaddress
import re
import threading
import unicodedata
import librouteros
from librouteros.query import Key
from app.schemas.routers import RouterConexionDTO

_MIKROTIK_MAX_CONEXIONES_POR_ROUTER = 3
_MIKROTIK_SEMAFOROS_LOCK = threading.Lock()
_MIKROTIK_SEMAFOROS: dict[tuple[str, int], threading.BoundedSemaphore] = {}


def _obtener_semaforo_router(host: str, puerto: int) -> threading.BoundedSemaphore:
    """Devuelve el semáforo que limita las conexiones simultáneas a un mismo router."""
    clave = (str(host).strip().lower(), int(puerto or 8728))
    with _MIKROTIK_SEMAFOROS_LOCK:
        sem = _MIKROTIK_SEMAFOROS.get(clave)
        if sem is None:
            sem = threading.BoundedSemaphore(_MIKROTIK_MAX_CONEXIONES_POR_ROUTER)
            _MIKROTIK_SEMAFOROS[clave] = sem
        return sem


class _ConexionMikrotikControlada:
    """Envuelve la sesión del router para liberar su cupo de conexión una sola vez al cerrar."""

    def __init__(self, api, semaforo: threading.BoundedSemaphore):
        self._api = api
        self._semaforo = semaforo
        self._closed = False
        self._lock = threading.Lock()

    def __call__(self, *args, **kwargs):
        return self._api(*args, **kwargs)

    def __getattr__(self, name: str):
        return getattr(self._api, name)

    def close(self) -> None:
        """Cierra la conexión con RouterOS y libera el cupo del semáforo de forma segura."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
        try:
            self._api.close()
        finally:
            try:
                self._semaforo.release()
            except ValueError:
                pass

    def __del__(self):
        if not getattr(self, "_closed", True):
            try:
                self.close()
            except Exception:
                pass


def _limpiar_ascii(texto: str | None) -> str:
    """Quita acentos y caracteres no ASCII para nombres compatibles con RouterOS."""
    if not texto:
        return ""
    normalizado = unicodedata.normalize("NFKD", str(texto))
    return normalizado.encode("ascii", "ignore").decode("ascii")


def _limpiar_tag_ros(texto: str | None, fallback: str = "TSEE") -> str:
    """Genera un identificador corto solo con letras, números, guion y guion bajo."""
    ascii_txt = _limpiar_ascii(texto).strip()
    limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_txt).strip("_")
    return limpio or fallback


def _limpiar_ip(ip: str | None) -> str:
    """Extrae la IP sin máscara CIDR ni espacios."""
    return (str(ip) if ip is not None else "").split("/")[0].strip()


def _lista_morosos(router: RouterConexionDTO | None = None, lista: str | None = None) -> str:
    """Obtiene el nombre de la lista de corte configurada en el router o 'morosos'."""
    explicit = (lista or "").strip()
    if explicit:
        return explicit
    configurada = (getattr(router, "lista_morosos", None) or "").strip()
    return configurada or "morosos"


def _es_disabled_ros(val) -> bool:
    """Interpreta los valores booleanos de RouterOS para saber si un elemento está deshabilitado."""
    return val in (True, "true", "yes")


def _es_ipv4_host(addr: str | None) -> bool:
    """Verifica si una dirección representa un host IPv4 individual (sin subred)."""
    clean = _limpiar_ip(addr)
    if not clean or "/" in (addr or "") and not str(addr).strip().endswith("/32"):
        return False
    try:
        return ipaddress.ip_address(clean).version == 4
    except ValueError:
        return False


def _consultar_path_filtrado(path_obj, keys: tuple[str, ...] | None = None, **where_eq) -> list[dict]:
    """Consulta una tabla RouterOS usando .select().where() con fallback compatible en Python."""
    if hasattr(path_obj, "select") and (keys or where_eq):
        try:
            sel_keys = [Key(k) for k in (keys or (".id",))]
            q = path_obj.select(*sel_keys)
            if where_eq:
                exprs = []
                for field, val in where_eq.items():
                    if isinstance(val, (list, tuple, set)):
                        vals = list(val)
                        if len(vals) == 1:
                            exprs.append(Key(field) == vals[0])
                        elif len(vals) > 1:
                            exprs.append(Key(field).In(vals[0], *vals[1:]))
                    else:
                        exprs.append(Key(field) == val)
                if exprs:
                    q = q.where(*exprs)
            return list(q)
        except Exception:
            pass

    rows = list(path_obj)
    if not where_eq:
        return rows
    return [
        r
        for r in rows
        if all(
            (r.get(k) in v) if isinstance(v, (list, tuple, set)) else (r.get(k) == v)
            for k, v in where_eq.items()
        )
    ]


def _queue_types_disponibles(api) -> set[str]:
    """Obtiene los nombres de tipos de cola configurados en el router."""
    try:
        return {
            str(item.get("name")).strip()
            for item in list(api.path("queue", "type"))
            if item.get("name")
        }
    except Exception:
        return set()


def _asegurar_padres_queue_tree(
    api,
    parent_down: str,
    parent_up: str,
    interfaz_lan: str | None = None,
    interfaz_wan: str | None = None,
) -> list[dict]:
    """Crea colas padre en /queue/tree solo si no existen; nunca modifica padres existentes."""
    tree_path = api.path("queue", "tree")
    items = list(tree_path)
    nombres_existentes = {str(item.get("name") or "").strip() for item in items if item.get("name")}

    target_down = (parent_down or "").strip() or "Download"
    target_up = (parent_up or "").strip() or "Upload"
    lan = (interfaz_lan or "").strip() or "global"
    wan = (interfaz_wan or "").strip() or "global"

    if target_down not in nombres_existentes:
        nuevo = {
            "name": target_down,
            "parent": lan,
            "priority": "1",
            "comment": "TSEE Padre Descarga",
        }
        tree_path.add(**nuevo)
        items.append(nuevo)
        nombres_existentes.add(target_down)

    if target_up not in nombres_existentes:
        nuevo = {
            "name": target_up,
            "parent": wan,
            "priority": "1",
            "comment": "TSEE Padre Subida",
        }
        tree_path.add(**nuevo)
        items.append(nuevo)
        nombres_existentes.add(target_up)

    return items


def obtener_conexion_mikrotik(router: RouterConexionDTO | None = None, timeout: float = 2.0):
    """Abre una conexión controlada a la API de RouterOS respetando el límite por router."""
    if router is None:
        raise ConnectionError(
            "No hay ningún router MikroTik registrado o activo en la base de datos. "
            "Agrega primero tu router en el módulo 'Routers y Antenas'."
        )

    puerto = int(getattr(router, "puerto", 8728) or 8728)
    semaforo = _obtener_semaforo_router(router.host, puerto)
    espera_max = max(float(timeout) * 4.0, 8.0)
    if not semaforo.acquire(timeout=espera_max):
        raise ConnectionError(
            f"El router MikroTik en {router.host}:{puerto} alcanzó el límite de conexiones "
            f"simultáneas ({_MIKROTIK_MAX_CONEXIONES_POR_ROUTER}). Intente nuevamente en unos segundos."
        )

    try:
        api = librouteros.connect(
            host=router.host,
            username=router.usuario,
            password=router.password,
            port=puerto,
            timeout=timeout,
            encoding="utf-8",
        )
        return _ConexionMikrotikControlada(api, semaforo)
    except Exception as e:
        try:
            semaforo.release()
        except ValueError:
            pass
        raise ConnectionError(
            f"No se pudo conectar al MikroTik en {router.host}:{puerto}. "
            f"Verifique que el router esté encendido y con el servicio API habilitado. Detalle: {e}"
        )


def obtener_recursos_router(router: RouterConexionDTO | None = None, timeout: float = 2.0) -> dict:
    """Consulta versión, tiempo activo, uso de CPU, memoria y modelo del router."""
    api = obtener_conexion_mikrotik(router, timeout=timeout)
    try:
        for row in api(cmd="/system/resource/print"):
            return {
                "version": row.get("version"),
                "uptime": row.get("uptime"),
                "cpu_load": f"{row.get('cpu-load')}%",
                "free_memory_mb": round(int(row.get("free-memory", 0)) / (1024 * 1024), 2),
                "total_memory_mb": round(int(row.get("total-memory", 0)) / (1024 * 1024), 2),
                "board_name": row.get("board-name"),
                "architecture": row.get("architecture-name"),
                "platform": row.get("platform"),
            }
        return {}
    finally:
        api.close()


def suspender_cliente_en_red(
    ip: str,
    comentario: str = "Suspendido por mora",
    router: RouterConexionDTO | None = None,
    lista: str | None = None,
) -> dict:
    """Agrega la IP del cliente a la lista de corte del firewall si aún no está en ella."""
    clean_ip = _limpiar_ip(ip)
    lista_obj = _lista_morosos(router, lista)
    api = obtener_conexion_mikrotik(router)
    try:
        address_list = api.path("ip", "firewall", "address-list")
        filas_lista = _consultar_path_filtrado(
            address_list,
            keys=(".id", "list", "address"),
            list=lista_obj,
        )
        existentes = [
            item for item in filas_lista
            if item.get("list") == lista_obj and _limpiar_ip(item.get("address")) == clean_ip
        ]
        if existentes:
            return {
                "resultado": "ya_suspendido",
                "ip": clean_ip,
                "lista": lista_obj,
                "mensaje": f"La IP ya se encontraba en la lista '{lista_obj}'.",
            }

        try:
            address_list.add(list=lista_obj, address=clean_ip, comment=comentario)
        except Exception as exc:
            msg_err = str(exc).lower()
            if "already have such entry" in msg_err or "already exists" in msg_err:
                return {
                    "resultado": "ya_suspendido",
                    "ip": clean_ip,
                    "lista": lista_obj,
                    "mensaje": f"La IP ya se encontraba en la lista '{lista_obj}'.",
                }
            raise

        return {
            "resultado": "suspendido",
            "ip": clean_ip,
            "lista": lista_obj,
            "router": router.host if router else None,
            "mensaje": f"IP {clean_ip} agregada exitosamente a lista '{lista_obj}'.",
        }
    finally:
        api.close()


def suspender_lote_en_red(
    entradas: list[tuple[str, str]],
    router: RouterConexionDTO | None = None,
    lista: str | None = None,
) -> dict:
    """Agrega un lote de IPs a la lista de morosos reutilizando una sola sesión RouterOS."""
    if not entradas:
        return {"suspendidos": 0, "ya_suspendidos": 0, "errores": 0}

    lista_obj = _lista_morosos(router, lista)
    api = obtener_conexion_mikrotik(router)
    resumen = {"suspendidos": 0, "ya_suspendidos": 0, "errores": 0}
    try:
        address_list = api.path("ip", "firewall", "address-list")
        filas_lista = _consultar_path_filtrado(
            address_list,
            keys=(".id", "list", "address"),
            list=lista_obj,
        )
        ips_existentes = {
            _limpiar_ip(item.get("address"))
            for item in filas_lista
            if item.get("list") == lista_obj and _limpiar_ip(item.get("address"))
        }

        for ip_raw, comentario in entradas:
            clean_ip = _limpiar_ip(ip_raw)
            if not clean_ip:
                continue
            if clean_ip in ips_existentes:
                resumen["ya_suspendidos"] += 1
                continue
            try:
                address_list.add(
                    list=lista_obj,
                    address=clean_ip,
                    comment=comentario or "Suspendido por mora",
                )
                ips_existentes.add(clean_ip)
                resumen["suspendidos"] += 1
            except Exception as exc:
                msg_err = str(exc).lower()
                if "already have such entry" in msg_err or "already exists" in msg_err:
                    ips_existentes.add(clean_ip)
                    resumen["ya_suspendidos"] += 1
                else:
                    resumen["errores"] += 1
        return resumen
    finally:
        api.close()


def reactivar_cliente_en_red(
    ip: str,
    router: RouterConexionDTO | None = None,
    lista: str | None = None,
) -> dict:
    """Elimina la IP del cliente de la lista de corte para restaurar su tráfico."""
    clean_ip = _limpiar_ip(ip)
    lista_obj = _lista_morosos(router, lista)
    api = obtener_conexion_mikrotik(router)
    try:
        address_list = api.path("ip", "firewall", "address-list")
        filas_lista = _consultar_path_filtrado(
            address_list,
            keys=(".id", "list", "address"),
            list=lista_obj,
        )
        morosos = [
            item for item in filas_lista
            if item.get("list") == lista_obj and _limpiar_ip(item.get("address")) == clean_ip
        ]
        if not morosos:
            return {
                "resultado": "no_encontrado",
                "ip": clean_ip,
                "lista": lista_obj,
                "mensaje": f"La IP no estaba en la lista '{lista_obj}' (servicio activo).",
            }

        for item in morosos:
            try:
                address_list.remove(item[".id"])
            except Exception as exc:
                if "no such item" in str(exc).lower():
                    continue
                raise

        return {
            "resultado": "reactivado",
            "ip": clean_ip,
            "lista": lista_obj,
            "router": router.host if router else None,
            "mensaje": f"IP {clean_ip} retirada de '{lista_obj}'. Tráfico habilitado inmediatamente.",
        }
    finally:
        api.close()


def listar_clientes_suspendidos_mikrotik(
    router: RouterConexionDTO | None = None,
) -> list:
    """Lista todas las IPs actualmente presentes en la lista de morosos del router."""
    lista_obj = _lista_morosos(router)
    api = obtener_conexion_mikrotik(router)
    try:
        address_list = api.path("ip", "firewall", "address-list")
        return [
            {
                "id": item.get(".id"),
                "ip": item.get("address"),
                "lista": item.get("list", lista_obj),
                "comentario": item.get("comment", ""),
                "creado": item.get("creation-time", ""),
                "disabled": _es_disabled_ros(item.get("disabled")),
            }
            for item in list(address_list)
            if item.get("list") == lista_obj
        ]
    finally:
        api.close()


def listar_address_lists(
    router: RouterConexionDTO | None = None,
    nombre_lista: str | None = None,
) -> dict:
    """Devuelve el resumen y entradas de las listas de direcciones del firewall."""
    api = obtener_conexion_mikrotik(router)
    try:
        todos = list(api.path("ip", "firewall", "address-list"))
        conteo_listas: dict[str, int] = {}
        entradas = []

        for item in todos:
            lname = item.get("list", "sin_nombre")
            conteo_listas[lname] = conteo_listas.get(lname, 0) + 1
            if nombre_lista and lname != nombre_lista:
                continue
            entradas.append({
                "id": item.get(".id"),
                "list": lname,
                "address": item.get("address", ""),
                "comment": item.get("comment", ""),
                "creado": item.get("creation-time", ""),
                "dynamic": item.get("dynamic") == "true",
                "disabled": item.get("disabled") == "true",
            })

        listas_resumen = [
            {"nombre": k, "total": v}
            for k, v in sorted(conteo_listas.items(), key=lambda x: x[0].lower())
        ]
        return {"total_entradas": len(todos), "listas": listas_resumen, "entradas": entradas}
    finally:
        api.close()


def agregar_entrada_address_list(
    ip: str,
    lista: str,
    comentario: str = "",
    router: RouterConexionDTO | None = None,
) -> dict:
    """Agrega una IP a una lista de direcciones o actualiza su comentario si ya existe."""
    clean_ip = ip.strip()
    clean_list = lista.strip()

    api = obtener_conexion_mikrotik(router)
    try:
        address_list = api.path("ip", "firewall", "address-list")
        existentes = [
            item for item in list(address_list)
            if item.get("list") == clean_list and item.get("address") == clean_ip
        ]
        if existentes:
            if comentario:
                address_list.update(**{".id": existentes[0][".id"], "comment": comentario})
            return {
                "resultado": "ya_existia",
                "ip": clean_ip,
                "list": clean_list,
                "mensaje": f"La dirección {clean_ip} ya estaba en la lista '{clean_list}'.",
            }

        address_list.add(list=clean_list, address=clean_ip, comment=comentario)
        return {
            "resultado": "agregado",
            "ip": clean_ip,
            "list": clean_list,
            "router": router.host if router else None,
            "mensaje": f"Dirección {clean_ip} agregada a la lista '{clean_list}'.",
        }
    finally:
        api.close()


def eliminar_entrada_address_list(
    entry_id: str | None = None,
    ip: str | None = None,
    lista: str | None = None,
    router: RouterConexionDTO | None = None,
) -> dict:
    """Elimina una entrada de lista de direcciones por su ID interno o por IP y nombre."""
    api = obtener_conexion_mikrotik(router)
    try:
        address_list = api.path("ip", "firewall", "address-list")
        items = list(address_list)
        removidos = 0

        if entry_id:
            address_list.remove(entry_id)
            removidos = 1
        elif ip:
            clean_ip = ip.strip()
            for item in items:
                if item.get("address") == clean_ip and (not lista or item.get("list") == lista.strip()):
                    address_list.remove(item[".id"])
                    removidos += 1

        if removidos == 0:
            return {
                "resultado": "no_encontrado",
                "mensaje": "No se encontró el registro en la Address List indicada.",
            }
        return {
            "resultado": "eliminado",
            "removidos": removidos,
            "mensaje": "Registro eliminado de la Address List correctamente.",
        }
    finally:
        api.close()


def configurar_simple_queue(
    nombre_cliente: str,
    ip: str,
    bajada_mbps: int,
    subida_mbps: int,
    router: RouterConexionDTO | None = None,
    limit_at_bajada_mbps: int | None = None,
    limit_at_subida_mbps: int | None = None,
    burst_limit_bajada_mbps: int | None = None,
    burst_limit_subida_mbps: int | None = None,
    burst_threshold_mbps: int | None = None,
    burst_time_segundos: int | None = None,
    prioridad: int = 8,
    queue_type_up: str | None = None,
    queue_type_down: str | None = None,
) -> dict:
    """Crea o actualiza la cola simple de velocidad para la IP de un cliente."""
    clean_ip = _limpiar_ip(ip)
    max_limit = f"{subida_mbps}M/{bajada_mbps}M"
    cliente_limpio = _limpiar_ascii(nombre_cliente).replace(" ", "_")
    nombre_queue = f"TSEE_{clean_ip.replace('.', '_')}_{cliente_limpio}"

    params_extra = {}
    if limit_at_bajada_mbps and limit_at_subida_mbps:
        params_extra["limit-at"] = f"{limit_at_subida_mbps}M/{limit_at_bajada_mbps}M"
    if burst_limit_bajada_mbps and burst_limit_subida_mbps:
        params_extra["burst-limit"] = f"{burst_limit_subida_mbps}M/{burst_limit_bajada_mbps}M"
        umbral_down = burst_threshold_mbps or bajada_mbps
        umbral_up = min(umbral_down, subida_mbps)
        tiempo = burst_time_segundos or 16
        params_extra["burst-threshold"] = f"{umbral_up}M/{umbral_down}M"
        params_extra["burst-time"] = f"{tiempo}s/{tiempo}s"
    if prioridad and 1 <= prioridad <= 8:
        params_extra["priority"] = f"{prioridad}/{prioridad}"

    qt_up = (queue_type_up or getattr(router, "queue_type_up", None) or "default-small").strip()
    qt_down = (queue_type_down or getattr(router, "queue_type_down", None) or "default-small").strip()

    api = obtener_conexion_mikrotik(router)
    try:
        if qt_up != "default-small" or qt_down != "default-small":
            tipos_disp = _queue_types_disponibles(api)
            if qt_up in tipos_disp and qt_down in tipos_disp:
                params_extra["queue"] = f"{qt_up}/{qt_down}"

        queues = api.path("queue", "simple")
        existentes = [
            item
            for item in _consultar_path_filtrado(
                queues,
                keys=(".id", "name", "target"),
                target=(f"{clean_ip}/32", clean_ip),
            )
            if item.get("target") in (f"{clean_ip}/32", clean_ip)
        ]
        comentario = f"TSEE Suscriptor - Plan {bajada_mbps}M/{subida_mbps}M"
        if existentes:
            queues.update(**{
                ".id": existentes[0][".id"],
                "name": nombre_queue,
                "max-limit": max_limit,
                "comment": comentario,
                "disabled": "false",
                **params_extra,
            })
            return {"resultado": "vinculada_y_actualizada", "nombre": nombre_queue, "ip": clean_ip, "max_limit": max_limit}

        queues.add(**{
            "name": nombre_queue,
            "target": f"{clean_ip}/32",
            "max-limit": max_limit,
            "comment": comentario,
            **params_extra,
        })
        return {"resultado": "creada", "nombre": nombre_queue, "ip": clean_ip, "max_limit": max_limit}
    finally:
        api.close()


def listar_simple_queues(router: RouterConexionDTO | None = None) -> list:
    """Obtiene todas las colas simples configuradas en el router."""
    api = obtener_conexion_mikrotik(router)
    try:
        return [
            {
                "id": item.get(".id"),
                "name": item.get("name"),
                "target": item.get("target"),
                "max_limit": item.get("max-limit"),
                "comment": item.get("comment", ""),
                "bytes": item.get("bytes", ""),
                "disabled": item.get("disabled") == "true",
            }
            for item in list(api.path("queue", "simple"))
        ]
    finally:
        api.close()


def listar_arbol_colas(router: RouterConexionDTO | None = None) -> list:
    """Obtiene todas las reglas del árbol de colas del router."""
    api = obtener_conexion_mikrotik(router)
    try:
        return [
            {
                "id": item.get(".id"),
                "name": item.get("name"),
                "parent": item.get("parent", "global"),
                "packet_mark": item.get("packet-mark", ""),
                "queue": item.get("queue", "default"),
                "limit_at": item.get("limit-at", ""),
                "max_limit": item.get("max-limit", ""),
                "priority": item.get("priority", "8"),
                "bytes": item.get("bytes", ""),
                "comment": item.get("comment", ""),
                "disabled": item.get("disabled") == "true",
            }
            for item in list(api.path("queue", "tree"))
        ]
    finally:
        api.close()


def listar_interfaces_wireless(router: RouterConexionDTO | None = None) -> list:
    """Lista las interfaces inalámbricas del router si cuenta con radio integrado."""
    api = obtener_conexion_mikrotik(router)
    try:
        return [
            {
                "id": item.get(".id"),
                "name": item.get("name"),
                "mode": item.get("mode"),
                "ssid": item.get("ssid"),
                "frequency": item.get("frequency"),
                "band": item.get("band"),
                "disabled": item.get("disabled") == "true",
            }
            for item in list(api.path("interface", "wireless"))
        ]
    except Exception:
        return []
    finally:
        api.close()


def aprovisionar_walled_garden(
    ip_servidor_aviso: str,
    puerto_servidor_aviso: int = 5174,
    router: RouterConexionDTO | None = None,
) -> dict:
    """Configura el proxy, NAT y firewall para redirigir a clientes morosos al aviso de corte."""
    lista_m = _lista_morosos(router)
    api = obtener_conexion_mikrotik(router)
    resultados = {"reglas_creadas": 0, "reglas_existentes": 0, "detalles": []}

    try:
        # 1. Habilitar Web Proxy interno de RouterOS en puerto 8080 para redirigir HTTP a /aviso-corte
        try:
            tuple(api("/ip/proxy/set", **{
                "enabled": "yes",
                "port": "8080",
                "cache-on-disk": "no",
                "max-cache-size": "none",
            }))
            proxy_acc = api.path("ip", "proxy", "access")
            for item in list(proxy_acc):
                if item.get("comment") == "TSEE-WALLED-GARDEN-PROXY":
                    proxy_acc.remove(item[".id"])
            destino_aviso = (
                f"{ip_servidor_aviso}/aviso-corte"
                if int(puerto_servidor_aviso) == 80
                else f"{ip_servidor_aviso}:{puerto_servidor_aviso}/aviso-corte"
            )
            proxy_acc.add(**{
                "action": "redirect",
                "action-data": destino_aviso,
                "comment": "TSEE-WALLED-GARDEN-PROXY",
            })
            resultados["reglas_creadas"] += 1
            resultados["detalles"].append(f"Web Proxy configurado hacia http://{destino_aviso}")
        except Exception as e:
            resultados["detalles"].append(f"Advertencia en Web Proxy: {e}")

        nat_path = api.path("ip", "firewall", "nat")
        filter_path = api.path("ip", "firewall", "filter")

        comentario_nat = "TSEE-WALLED-GARDEN-REDIRECT-HTTP"
        for r in list(nat_path):
            if r.get("comment") == comentario_nat:
                nat_path.remove(r[".id"])

        nat_path.add(**{
            "chain": "dstnat",
            "protocol": "tcp",
            "dst-port": "80",
            "src-address-list": lista_m,
            "action": "dst-nat",
            "to-addresses": router.host if router else ip_servidor_aviso,
            "to-ports": "8080",
            "disabled": False,
            "comment": comentario_nat,
        })
        resultados["reglas_creadas"] += 1
        resultados["detalles"].append(f"Regla DST-NAT de redirección HTTP ({lista_m}) hacia Proxy 8080 configurada.")

        reglas_filter = list(filter_path)
        reglas_deseadas = [
            (
                "TSEE-WALLED-GARDEN-ALLOW-SERVER",
                {
                    "chain": "forward",
                    "src-address-list": lista_m,
                    "dst-address": ip_servidor_aviso,
                    "action": "accept",
                },
                "Regla FILTER permitiendo acceso al servidor de cobro agregada.",
                "Regla FILTER de acceso al servidor ya existía.",
            ),
            (
                "TSEE-WALLED-GARDEN-ALLOW-DNS",
                {
                    "chain": "forward",
                    "protocol": "udp",
                    "dst-port": "53",
                    "src-address-list": lista_m,
                    "action": "accept",
                },
                f"Regla FILTER permitiendo DNS para '{lista_m}' agregada.",
                "Regla FILTER de DNS ya existía.",
            ),
            (
                "TSEE-WALLED-GARDEN-DROP-REST",
                {
                    "chain": "forward",
                    "src-address-list": lista_m,
                    "action": "drop",
                },
                f"Regla FILTER de bloqueo general para '{lista_m}' agregada.",
                "Regla FILTER de bloqueo ya existía.",
            ),
        ]

        for comentario, payload, msg_nueva, msg_existe in reglas_deseadas:
            if not any(r.get("comment") == comentario for r in reglas_filter):
                filter_path.add(**payload, comment=comentario)
                resultados["reglas_creadas"] += 1
                resultados["detalles"].append(msg_nueva)
            else:
                resultados["reglas_existentes"] += 1
                resultados["detalles"].append(msg_existe)

        return resultados
    finally:
        api.close()


def sincronizar_pppoe_profile(
    nombre_plan: str,
    bajada_mbps: int,
    subida_mbps: int,
    router: RouterConexionDTO | None = None,
) -> str:
    """Crea o actualiza el perfil PPPoE con la velocidad contratada del plan."""
    plan_limpio = _limpiar_ascii(nombre_plan).replace(" ", "_")
    profile_nombre = f"TSEE_{plan_limpio}_{bajada_mbps}M_{subida_mbps}M"
    rate_limit = f"{subida_mbps}M/{bajada_mbps}M"
    comentario = f"Perfil IFT {nombre_plan} {bajada_mbps}M/{subida_mbps}M"

    api = obtener_conexion_mikrotik(router)
    try:
        profiles_path = api.path("ppp", "profile")
        existentes = [p for p in list(profiles_path) if p.get("name") == profile_nombre]
        if existentes:
            profiles_path.update(**{
                ".id": existentes[0][".id"],
                "rate-limit": rate_limit,
                "comment": comentario,
            })
        else:
            profiles_path.add(**{
                "name": profile_nombre,
                "rate-limit": rate_limit,
                "comment": comentario,
            })
        return profile_nombre
    finally:
        api.close()


def crear_o_actualizar_pppoe_secret(
    usuario: str,
    password: str,
    profile_nombre: str,
    remote_ip: str | None = None,
    comentario: str = "Suscriptor FTTH TSEE",
    router: RouterConexionDTO | None = None,
) -> dict:
    """Crea o actualiza las credenciales y el perfil de un usuario PPPoE en el router."""
    api = obtener_conexion_mikrotik(router)
    try:
        secrets_path = api.path("ppp", "secret")
        existentes = [s for s in list(secrets_path) if s.get("name") == usuario]

        datos = {
            "name": usuario,
            "password": password,
            "profile": profile_nombre,
            "service": "pppoe",
            "comment": comentario,
            "disabled": "false",
        }
        if remote_ip:
            datos["remote-address"] = remote_ip

        if existentes:
            datos[".id"] = existentes[0][".id"]
            secrets_path.update(**datos)
            return {"resultado": "actualizado", "usuario": usuario, "profile": profile_nombre}

        secrets_path.add(**datos)
        return {"resultado": "creado", "usuario": usuario, "profile": profile_nombre}
    finally:
        api.close()


def suspender_pppoe_secret(
    usuario: str,
    router: RouterConexionDTO | None = None,
    usar_address_list: bool = False,
    remote_ip: str | None = None,
) -> dict:
    """Suspende un usuario PPPoE deshabilitándolo o moviéndolo al perfil de aviso de corte."""
    api = obtener_conexion_mikrotik(router)
    try:
        secrets_path = api.path("ppp", "secret")
        active_path = api.path("ppp", "active")

        secrets = [s for s in list(secrets_path) if s.get("name") == usuario]
        activas = [a for a in list(active_path) if a.get("name") == usuario]

        if usar_address_list:
            lista = _lista_morosos(router)
            perfil_morosos = (
                "TSEE_MOROSOS"
                if lista == "morosos"
                else f"TSEE_MOROSOS_{_limpiar_tag_ros(lista, 'LISTA')}"
            )
            profiles_path = api.path("ppp", "profile")
            perfiles = list(profiles_path)
            perfil_previo_nom = secrets[0].get("profile") if secrets else None
            perfil_previo = next(
                (p for p in perfiles if p.get("name") == perfil_previo_nom),
                None,
            )
            existente_morosos = next(
                (p for p in perfiles if p.get("name") == perfil_morosos),
                None,
            )

            datos_perfil = {
                "address-list": lista,
                "comment": f"TSEE Walled Garden ({lista})",
            }
            if existente_morosos:
                if perfil_previo and not str(perfil_previo_nom or "").startswith("TSEE_MOROSOS"):
                    if not existente_morosos.get("local-address") and perfil_previo.get("local-address"):
                        datos_perfil["local-address"] = perfil_previo["local-address"]
                    if not existente_morosos.get("remote-address") and perfil_previo.get("remote-address"):
                        datos_perfil["remote-address"] = perfil_previo["remote-address"]
                profiles_path.update(**{".id": existente_morosos[".id"], **datos_perfil})
            else:
                datos_perfil["name"] = perfil_morosos
                if perfil_previo:
                    if perfil_previo.get("local-address"):
                        datos_perfil["local-address"] = perfil_previo["local-address"]
                    if perfil_previo.get("remote-address"):
                        datos_perfil["remote-address"] = perfil_previo["remote-address"]
                profiles_path.add(**datos_perfil)

            ip_activa = (
                (activas[0].get("address") if activas else None)
                or (secrets[0].get("remote-address") if secrets else None)
                or remote_ip
            )
            clean_ip_ppp = _limpiar_ip(ip_activa)
            if clean_ip_ppp:
                addr_path = api.path("ip", "firewall", "address-list")
                ya_en_lista = any(
                    item.get("list") == lista and _limpiar_ip(item.get("address")) == clean_ip_ppp
                    for item in list(addr_path)
                )
                if not ya_en_lista:
                    addr_path.add(
                        list=lista,
                        address=clean_ip_ppp,
                        comment=f"PPPoE moroso: {usuario}",
                    )

            if secrets:
                prev_comment = secrets[0].get("comment", "") or ""
                comment_upd = (
                    prev_comment
                    if prev_comment.startswith("SUSPENDIDO POR MORA")
                    else f"SUSPENDIDO POR MORA - {prev_comment}".strip(" -")
                )
                secrets_path.update(**{
                    ".id": secrets[0][".id"],
                    "disabled": "false",
                    "profile": perfil_morosos,
                    "comment": comment_upd,
                })

            for a in activas:
                active_path.remove(a[".id"])

            return {
                "resultado": "suspendido_address_list",
                "usuario": usuario,
                "perfil_morosos": perfil_morosos,
                "lista": lista,
                "sesiones_desconectadas": len(activas),
                "mensaje": f"Usuario PPPoE '{usuario}' movido a perfil '{perfil_morosos}' (lista '{lista}').",
            }

        if secrets:
            prev_comment = secrets[0].get("comment", "") or ""
            comment_upd = (
                prev_comment
                if prev_comment.startswith("SUSPENDIDO POR MORA")
                else f"SUSPENDIDO POR MORA - {prev_comment}".strip(" -")
            )
            secrets_path.update(**{
                ".id": secrets[0][".id"],
                "disabled": "true",
                "comment": comment_upd,
            })

        for a in activas:
            active_path.remove(a[".id"])

        return {
            "resultado": "suspendido",
            "usuario": usuario,
            "sesiones_desconectadas": len(activas),
            "mensaje": f"Usuario PPPoE '{usuario}' deshabilitado y desconectado de la red.",
        }
    finally:
        api.close()


def reactivar_pppoe_secret(
    usuario: str,
    profile_nombre: str | None = None,
    router: RouterConexionDTO | None = None,
    limpiar_address_list: bool = False,
    remote_ip: str | None = None,
) -> dict:
    """Reactiva un usuario PPPoE restaurando su perfil y limpiando bloqueos previos."""
    api = obtener_conexion_mikrotik(router)
    try:
        secrets_path = api.path("ppp", "secret")
        secrets = [s for s in list(secrets_path) if s.get("name") == usuario]
        if not secrets:
            return {
                "resultado": "no_encontrado",
                "usuario": usuario,
                "mensaje": f"El usuario PPPoE '{usuario}' no fue encontrado en RouterOS.",
            }

        prev_profile = str(secrets[0].get("profile") or "")
        era_perfil_morosos = prev_profile.startswith("TSEE_MOROSOS")

        datos_update = {
            ".id": secrets[0][".id"],
            "disabled": "false",
        }
        if profile_nombre is not None:
            datos_update["profile"] = profile_nombre
        prev_comment = secrets[0].get("comment", "") or ""
        if prev_comment.startswith("SUSPENDIDO POR MORA - "):
            datos_update["comment"] = prev_comment.replace("SUSPENDIDO POR MORA - ", "", 1)

        secrets_path.update(**datos_update)

        if limpiar_address_list or era_perfil_morosos:
            lista = _lista_morosos(router)
            active_path = api.path("ppp", "active")
            activas = [a for a in list(active_path) if a.get("name") == usuario]
            ips_objetivo = {
                _limpiar_ip(ip_val)
                for ip_val in (
                    [remote_ip, secrets[0].get("remote-address")]
                    + [a.get("address") for a in activas]
                )
                if _limpiar_ip(ip_val)
            }
            if ips_objetivo or usuario:
                addr_path = api.path("ip", "firewall", "address-list")
                tag_comment = f"PPPoE moroso: {usuario}"
                for item in list(addr_path):
                    if item.get("list") != lista:
                        continue
                    c_ip = _limpiar_ip(item.get("address"))
                    c_com = (item.get("comment") or "").strip()
                    if (c_ip and c_ip in ips_objetivo) or c_com == tag_comment:
                        addr_path.remove(item[".id"])
            if era_perfil_morosos:
                for a in activas:
                    active_path.remove(a[".id"])

        return {
            "resultado": "reactivado",
            "usuario": usuario,
            "profile": profile_nombre or secrets[0].get("profile"),
            "mensaje": f"Usuario PPPoE '{usuario}' reactivado exitosamente.",
        }
    finally:
        api.close()


def _slug_plan_pcq(
    prefijo: str | None,
    plan_id: int | None,
    bajada_mbps: int,
    subida_mbps: int,
) -> tuple[str, str]:
    """Genera el prefijo limpio y el nombre único de lista/cola PCQ para un plan."""
    prefijo_raw = (prefijo or "TSEE_PLAN_").strip()
    prefijo_limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", _limpiar_ascii(prefijo_raw)) or "TSEE_PLAN_"
    sufijo_plan = f"_P{plan_id}" if plan_id is not None else ""
    return prefijo_limpio, f"{prefijo_limpio}{bajada_mbps}M_{subida_mbps}M{sufijo_plan}"


def _formatear_limites_unidireccional(
    rate_mbps: int,
    limit_at_mbps: int | None = None,
    burst_limit_mbps: int | None = None,
    burst_threshold_mbps: int | None = None,
    burst_time_segundos: int | None = None,
    prioridad: int = 8,
) -> dict:
    """Construye los parámetros de límite, ráfaga y prioridad para una cola de subida o bajada."""
    datos: dict[str, str] = {"max-limit": f"{rate_mbps}M"}
    if limit_at_mbps and limit_at_mbps > 0:
        datos["limit-at"] = f"{limit_at_mbps}M"
    if burst_limit_mbps and burst_limit_mbps > 0:
        datos["burst-limit"] = f"{burst_limit_mbps}M"
        umbral = burst_threshold_mbps if (burst_threshold_mbps and burst_threshold_mbps > 0) else rate_mbps
        if umbral > burst_limit_mbps:
            umbral = rate_mbps
        tiempo = burst_time_segundos or 16
        datos["burst-threshold"] = f"{umbral}M"
        datos["burst-time"] = f"{tiempo}s"
    if prioridad and 1 <= prioridad <= 8:
        datos["priority"] = str(prioridad)
    return datos


def _buscar_packet_marks_por_ip(mangles: list[dict], ip: str) -> dict:
    """Inspecciona /ip/firewall/mangle soportando mark-connection+mark-packet y mark-packet directo."""
    clean = _limpiar_ip(ip)
    if not clean:
        return {"down": None, "up": None, "shared": None, "comment": "", "disabled": False}

    conn_marks: list[tuple[str, bool, str]] = []
    direct_down: list[tuple[str, bool, str]] = []
    direct_up: list[tuple[str, bool, str]] = []

    for m in mangles:
        action = str(m.get("action") or "").strip().lower()
        dis = _es_disabled_ros(m.get("disabled"))
        comment = (m.get("comment") or "").strip()
        src = _limpiar_ip(m.get("src-address"))
        dst = _limpiar_ip(m.get("dst-address"))

        if action == "mark-connection" and (src == clean or dst == clean):
            cmark = m.get("new-connection-mark")
            if cmark:
                conn_marks.append((cmark, dis, comment))
        elif action == "mark-packet" and not m.get("connection-mark"):
            pmark = m.get("new-packet-mark")
            if pmark:
                if dst == clean:
                    direct_down.append((pmark, dis, comment))
                elif src == clean:
                    direct_up.append((pmark, dis, comment))

    shared_marks: list[tuple[str, bool, str]] = []
    conn_names = {c[0] for c in conn_marks}
    if conn_names:
        for m in mangles:
            action = str(m.get("action") or "").strip().lower()
            cmark = m.get("connection-mark")
            if action == "mark-packet" and cmark in conn_names:
                pmark = m.get("new-packet-mark")
                if pmark:
                    dis = _es_disabled_ros(m.get("disabled"))
                    comment = (m.get("comment") or "").strip()
                    shared_marks.append((pmark, dis, comment))

    def _elegir(lista_tuplas):
        if not lista_tuplas:
            return None
        activas = [t for t in lista_tuplas if not t[1]]
        return activas[0] if activas else lista_tuplas[0]

    sel_shared = _elegir(shared_marks)
    sel_down = _elegir(direct_down)
    sel_up = _elegir(direct_up)

    pm_down = sel_down[0] if sel_down else (sel_shared[0] if sel_shared else None)
    pm_up = sel_up[0] if sel_up else (sel_shared[0] if sel_shared else None)

    relevantes = [t for t in (conn_marks + shared_marks + direct_down + direct_up)]
    comment_final = next((t[2] for t in relevantes if t[2]), "")
    todas_disabled = bool(relevantes) and all(t[1] for t in relevantes)

    return {
        "down": pm_down,
        "up": pm_up,
        "shared": sel_shared[0] if sel_shared else None,
        "comment": comment_final,
        "disabled": todas_disabled,
    }


def _encontrar_colas_tree_por_marcas(
    tree_queues: list[dict],
    pm_down: str | None,
    pm_up: str | None,
    parent_down: str | None = None,
    parent_up: str | None = None,
) -> tuple[dict | None, dict | None]:
    """Encuentra las colas de bajada y subida del árbol que corresponden a las marcas de paquetes."""
    p_down_l = (parent_down or "").strip().lower()
    p_up_l = (parent_up or "").strip().lower()

    def _match_sentido(q: dict, parent_pref: str, keywords: tuple[str, ...]) -> int:
        parent = str(q.get("parent") or "").strip().lower()
        name = str(q.get("name") or "").strip().lower()
        dis = _es_disabled_ros(q.get("disabled"))
        score = 0 if not dis else -10
        if parent_pref and parent == parent_pref:
            score += 5
        if any(k in parent or k in name for k in keywords):
            score += 2
        return score

    q_down = None
    if pm_down:
        cands_down = [q for q in tree_queues if q.get("packet-mark") == pm_down]
        if cands_down:
            cands_down.sort(
                key=lambda q: _match_sentido(q, p_down_l, ("down", "descarg", "baj")),
                reverse=True,
            )
            q_down = cands_down[0]

    q_up = None
    if pm_up:
        cands_up = [q for q in tree_queues if q.get("packet-mark") == pm_up]
        if pm_up == pm_down and q_down is not None and len(cands_up) > 1:
            cands_up = [q for q in cands_up if q is not q_down]
        if cands_up:
            cands_up.sort(
                key=lambda q: _match_sentido(q, p_up_l, ("up", "sub")),
                reverse=True,
            )
            q_up = cands_up[0]
            if q_up is q_down and pm_up == pm_down:
                # Solo había una cola para esa marca: ubicarla según su parent/nombre
                score_up = _match_sentido(q_up, p_up_l, ("up", "sub"))
                score_down = _match_sentido(q_up, p_down_l, ("down", "descarg", "baj"))
                if score_up > score_down:
                    q_down = None
                else:
                    q_up = None

    return q_down, q_up


def _upsert_pcq_queue_type(
    qtypes_path,
    tipos_existentes: dict[str, dict],
    nombre: str,
    classifier: str,
    rate_mbps: int,
    burst_limit_mbps: int | None = None,
    burst_threshold_mbps: int | None = None,
    burst_time_segundos: int | None = None,
) -> None:
    """Crea o actualiza un tipo de cola PCQ en RouterOS con la velocidad del plan."""
    payload: dict[str, str] = {
        "kind": "pcq",
        "pcq-classifier": classifier,
        "pcq-rate": f"{rate_mbps}M",
    }
    if burst_limit_mbps and burst_limit_mbps > 0:
        umbral = burst_threshold_mbps if (burst_threshold_mbps and burst_threshold_mbps > 0) else rate_mbps
        if umbral > burst_limit_mbps:
            umbral = rate_mbps
        tiempo = burst_time_segundos or 15
        payload["pcq-burst-rate"] = f"{burst_limit_mbps}M"
        payload["pcq-burst-threshold"] = f"{umbral}M"
        payload["pcq-burst-time"] = f"{tiempo}s"

    existente = tipos_existentes.get(nombre)
    if existente:
        qtypes_path.update(**{".id": existente[".id"], **payload})
    else:
        payload["name"] = nombre
        qtypes_path.add(**payload)
        tipos_existentes[nombre] = payload


def _upsert_queue_tree_entry(
    tree_path,
    existentes: list[dict],
    nombre: str,
    parent: str,
    packet_mark: str,
    limites: dict[str, str],
    queue_type: str | None = None,
    comment: str = "",
) -> str:
    """Crea o actualiza una entrada en el árbol de colas para una marca de paquetes."""
    match = next(
        (
            q for q in existentes
            if q.get("packet-mark") == packet_mark and q.get("parent") == parent
        ),
        None,
    )
    if not match:
        match = next((q for q in existentes if q.get("name") == nombre), None)

    datos: dict[str, str] = {
        "parent": parent,
        "packet-mark": packet_mark,
        "disabled": "false",
        **limites,
    }
    if comment:
        datos["comment"] = comment
    if match:
        if queue_type:
            datos["queue"] = queue_type
        tree_path.update(**{".id": match[".id"], **datos})
        return "actualizada"

    datos["name"] = nombre
    datos["queue"] = queue_type or "default-small"
    tree_path.add(**datos)
    existentes.append(datos)
    return "creada"


def configurar_pcq_address_list_cliente(
    nombre_cliente: str,
    ip: str,
    bajada_mbps: int,
    subida_mbps: int,
    plan_id: int | None = None,
    nombre_plan: str = "",
    router: RouterConexionDTO | None = None,
    burst_limit_bajada_mbps: int | None = None,
    burst_limit_subida_mbps: int | None = None,
    burst_threshold_mbps: int | None = None,
    burst_time_segundos: int | None = None,
    prioridad: int = 8,
    cliente_id: int | None = None,
) -> dict:
    """Asigna al cliente a la lista de direcciones PCQ de su plan y crea las reglas si faltan."""
    clean_ip = _limpiar_ip(ip)
    prefijo_raw = getattr(router, "prefijo_address_list", None) or "TSEE_PLAN_"
    prefijo_limpio, slug = _slug_plan_pcq(prefijo_raw, plan_id, bajada_mbps, subida_mbps)
    parent_down = (getattr(router, "queue_parent_down", None) or "Download").strip()
    parent_up = (getattr(router, "queue_parent_up", None) or "Upload").strip()
    interfaz_lan = getattr(router, "interfaz_lan", None)
    interfaz_wan = getattr(router, "interfaz_wan", None)
    lista_morosos = _lista_morosos(router)

    pm_down = f"pm_{slug}_DOWN"
    pm_up = f"pm_{slug}_UP"
    qt_down = f"{slug}_DOWN"
    qt_up = f"{slug}_UP"
    cliente_ascii = _limpiar_ascii(nombre_cliente).strip() or clean_ip
    tag_plan = _limpiar_ascii(nombre_plan).strip() or slug

    api = obtener_conexion_mikrotik(router)
    try:
        tree_items = _asegurar_padres_queue_tree(
            api,
            parent_down=parent_down,
            parent_up=parent_up,
            interfaz_lan=interfaz_lan,
            interfaz_wan=interfaz_wan,
        )

        # 1. Tipos de cola PCQ por plan
        qtypes_path = api.path("queue", "type")
        tipos_map = {str(t.get("name") or ""): t for t in list(qtypes_path) if t.get("name")}
        _upsert_pcq_queue_type(
            qtypes_path,
            tipos_map,
            qt_down,
            "dst-address",
            bajada_mbps,
            burst_limit_mbps=burst_limit_bajada_mbps,
            burst_threshold_mbps=burst_threshold_mbps,
            burst_time_segundos=burst_time_segundos,
        )
        _upsert_pcq_queue_type(
            qtypes_path,
            tipos_map,
            qt_up,
            "src-address",
            subida_mbps,
            burst_limit_mbps=burst_limit_subida_mbps,
            burst_threshold_mbps=burst_threshold_mbps,
            burst_time_segundos=burst_time_segundos,
        )

        # 2. Reglas Mangle por Address List (idempotentes por new-packet-mark)
        mangle_path = api.path("ip", "firewall", "mangle")
        mangles = list(mangle_path)
        for chain, list_key, pm, dir_lbl in (
            ("postrouting", "dst-address-list", pm_down, "Down"),
            ("prerouting", "src-address-list", pm_up, "Up"),
        ):
            payload_m = {
                "chain": chain,
                list_key: slug,
                "action": "mark-packet",
                "new-packet-mark": pm,
                "passthrough": "no",
                "disabled": "false",
                "comment": f"TSEE PCQ {tag_plan} {dir_lbl}",
            }
            ex = next((m for m in mangles if m.get("new-packet-mark") == pm), None)
            if ex:
                mangle_path.update(**{".id": ex[".id"], **payload_m})
            else:
                mangle_path.add(**payload_m)

        # 3. Colas PCQ en Queue Tree
        tree_path = api.path("queue", "tree")
        lim_pcq_down = {"priority": str(prioridad if 1 <= prioridad <= 8 else 8)}
        lim_pcq_up = {"priority": str(prioridad if 1 <= prioridad <= 8 else 8)}
        _upsert_queue_tree_entry(
            tree_path,
            tree_items,
            f"{slug}_Down",
            parent_down,
            pm_down,
            lim_pcq_down,
            queue_type=qt_down,
            comment=f"TSEE Plan {tag_plan} Descarga",
        )
        _upsert_queue_tree_entry(
            tree_path,
            tree_items,
            f"{slug}_Up",
            parent_up,
            pm_up,
            lim_pcq_up,
            queue_type=qt_up,
            comment=f"TSEE Plan {tag_plan} Subida",
        )

        # 4. Address List del cliente: sacar de planes previos y agregar al plan actual
        addr_path = api.path("ip", "firewall", "address-list")
        actual_en_slug = None
        for item in list(addr_path):
            if _limpiar_ip(item.get("address")) != clean_ip:
                continue
            lname = str(item.get("list") or "")
            if lname == slug:
                actual_en_slug = item
            elif lname.startswith(prefijo_limpio) and lname != lista_morosos:
                addr_path.remove(item[".id"])

        comentario_cli = (
            f"TSEE #{cliente_id} {cliente_ascii}" if cliente_id is not None else f"TSEE {cliente_ascii}"
        )
        if actual_en_slug:
            addr_path.update(**{
                ".id": actual_en_slug[".id"],
                "comment": comentario_cli,
                "disabled": "false",
            })
            resultado = "actualizada"
        else:
            addr_path.add(list=slug, address=clean_ip, comment=comentario_cli)
            resultado = "creada"

        return {
            "resultado": resultado,
            "modo": "pcq_address_list",
            "address_list": slug,
            "ip": clean_ip,
            "max_limit": f"{subida_mbps}M/{bajada_mbps}M",
        }
    finally:
        api.close()


def configurar_queue_tree_cliente(
    nombre_cliente: str,
    ip: str,
    bajada_mbps: int,
    subida_mbps: int,
    router: RouterConexionDTO | None = None,
    limit_at_bajada_mbps: int | None = None,
    limit_at_subida_mbps: int | None = None,
    burst_limit_bajada_mbps: int | None = None,
    burst_limit_subida_mbps: int | None = None,
    burst_threshold_mbps: int | None = None,
    burst_time_segundos: int | None = None,
    prioridad: int = 8,
    cliente_id: int | None = None,
) -> dict:
    """Configura reglas Mangle y colas de bajada/subida en Queue Tree para un cliente."""
    clean_ip = _limpiar_ip(ip)
    parent_down = (getattr(router, "queue_parent_down", None) or "Download").strip()
    parent_up = (getattr(router, "queue_parent_up", None) or "Upload").strip()
    interfaz_lan = getattr(router, "interfaz_lan", None)
    interfaz_wan = getattr(router, "interfaz_wan", None)
    cfg_qt_down = (getattr(router, "queue_type_down", None) or "default-small").strip()
    cfg_qt_up = (getattr(router, "queue_type_up", None) or "default-small").strip()

    cliente_limpio = _limpiar_tag_ros(nombre_cliente, "Suscriptor")[:28]
    tag = _limpiar_tag_ros(f"TSEE_{clean_ip.replace('.', '_')}_{cliente_limpio}")[:48]
    comentario = f"TSEE Suscriptor - Plan {bajada_mbps}M/{subida_mbps}M"

    api = obtener_conexion_mikrotik(router)
    try:
        tree_items = _asegurar_padres_queue_tree(
            api,
            parent_down=parent_down,
            parent_up=parent_up,
            interfaz_lan=interfaz_lan,
            interfaz_wan=interfaz_wan,
        )
        tipos_disp = _queue_types_disponibles(api)
        qt_down_aplica = cfg_qt_down if (cfg_qt_down != "default-small" and cfg_qt_down in tipos_disp) else None
        qt_up_aplica = cfg_qt_up if (cfg_qt_up != "default-small" and cfg_qt_up in tipos_disp) else None

        mangle_path = api.path("ip", "firewall", "mangle")
        mangles = list(mangle_path)
        marcas = _buscar_packet_marks_por_ip(mangles, clean_ip)
        pm_down = marcas["down"]
        pm_up = marcas["up"]

        if not pm_down and not pm_up:
            cmark = f"conn_{tag}"
            pmark = f"pack_{tag}"
            mangle_path.add(**{
                "chain": "prerouting",
                "src-address": clean_ip,
                "action": "mark-connection",
                "new-connection-mark": cmark,
                "passthrough": "yes",
                "comment": comentario,
            })
            mangle_path.add(**{
                "chain": "prerouting",
                "connection-mark": cmark,
                "action": "mark-packet",
                "new-packet-mark": pmark,
                "passthrough": "no",
                "comment": comentario,
            })
            pm_down = pmark
            pm_up = pmark
        elif not pm_down:
            pm_down = f"pack_{tag}_DOWN"
            mangle_path.add(**{
                "chain": "postrouting",
                "dst-address": clean_ip,
                "action": "mark-packet",
                "new-packet-mark": pm_down,
                "passthrough": "no",
                "comment": comentario,
            })
        elif not pm_up:
            pm_up = f"pack_{tag}_UP"
            mangle_path.add(**{
                "chain": "prerouting",
                "src-address": clean_ip,
                "action": "mark-packet",
                "new-packet-mark": pm_up,
                "passthrough": "no",
                "comment": comentario,
            })

        lim_down = _formatear_limites_unidireccional(
            bajada_mbps,
            limit_at_mbps=limit_at_bajada_mbps,
            burst_limit_mbps=burst_limit_bajada_mbps,
            burst_threshold_mbps=burst_threshold_mbps,
            burst_time_segundos=burst_time_segundos,
            prioridad=prioridad,
        )
        lim_up = _formatear_limites_unidireccional(
            subida_mbps,
            limit_at_mbps=limit_at_subida_mbps,
            burst_limit_mbps=burst_limit_subida_mbps,
            burst_threshold_mbps=min(burst_threshold_mbps, subida_mbps) if burst_threshold_mbps else None,
            burst_time_segundos=burst_time_segundos,
            prioridad=prioridad,
        )

        tree_path = api.path("queue", "tree")
        q_down_ex, q_up_ex = _encontrar_colas_tree_por_marcas(
            tree_items,
            pm_down,
            pm_up,
            parent_down=parent_down,
            parent_up=parent_up,
        )

        if q_down_ex:
            upd_d = {".id": q_down_ex[".id"], "disabled": "false", "comment": comentario, **lim_down}
            if qt_down_aplica:
                upd_d["queue"] = qt_down_aplica
            tree_path.update(**upd_d)
            res_down = "actualizada"
        else:
            tree_path.add(**{
                "name": f"{tag}_Down",
                "parent": parent_down,
                "packet-mark": pm_down,
                "queue": qt_down_aplica or (cfg_qt_down if cfg_qt_down in tipos_disp else "default-small"),
                "comment": comentario,
                **lim_down,
            })
            res_down = "creada"

        if q_up_ex:
            upd_u = {".id": q_up_ex[".id"], "disabled": "false", "comment": comentario, **lim_up}
            if qt_up_aplica:
                upd_u["queue"] = qt_up_aplica
            tree_path.update(**upd_u)
            res_up = "actualizada"
        else:
            tree_path.add(**{
                "name": f"{tag}_UP",
                "parent": parent_up,
                "packet-mark": pm_up,
                "queue": qt_up_aplica or (cfg_qt_up if cfg_qt_up in tipos_disp else "default-small"),
                "comment": comentario,
                **lim_up,
            })
            res_up = "creada"

        return {
            "resultado": "creada" if (res_down == "creada" and res_up == "creada") else "actualizada",
            "modo": "queue_tree_cliente",
            "packet_mark": pm_down,
            "ip": clean_ip,
            "max_limit": f"{subida_mbps}M/{bajada_mbps}M",
        }
    finally:
        api.close()


def _parsear_bps_unico(valor) -> int:
    """Convierte a entero un valor de velocidad o bytes entregado por RouterOS."""
    s = str(valor or "0").strip()
    if "/" in s:
        s = s.split("/")[0].strip()
    try:
        return int(float(s))
    except (ValueError, TypeError):
        return 0


def _extraer_trafico_queue_tree(
    mangles: list[dict],
    tree_queues: list[dict],
    clean_ip: str,
    parent_down: str | None = None,
    parent_up: str | None = None,
) -> dict | None:
    """Obtiene el consumo actual y límites de un cliente controlado por Queue Tree."""
    marcas = _buscar_packet_marks_por_ip(mangles, clean_ip)
    if not marcas["down"] and not marcas["up"]:
        return None
    q_down, q_up = _encontrar_colas_tree_por_marcas(
        tree_queues,
        marcas["down"],
        marcas["up"],
        parent_down=parent_down,
        parent_up=parent_up,
    )
    if not q_down and not q_up:
        return None

    down_bps = _parsear_bps_unico(q_down.get("rate")) if q_down else 0
    up_bps = _parsear_bps_unico(q_up.get("rate")) if q_up else 0
    down_bytes = _parsear_bps_unico(q_down.get("bytes")) if q_down else 0
    up_bytes = _parsear_bps_unico(q_up.get("bytes")) if q_up else 0
    down_max = (q_down.get("max-limit") if q_down else None) or "0"
    up_max = (q_up.get("max-limit") if q_up else None) or "0"

    return {
        "bajada_bps": down_bps,
        "subida_bps": up_bps,
        "bytes_total": f"{up_bytes}/{down_bytes}",
        "limite_max": f"{up_max}/{down_max}",
        "cola_nombre": (q_down or q_up).get("name"),
        "packet_mark": marcas["down"] or marcas["up"],
    }


def diagnosticar_conexion_cliente(
    ip: str | None = None,
    pppoe_usuario: str | None = None,
    router: RouterConexionDTO | None = None,
) -> dict:
    """Verifica en RouterOS estado de morosidad, ARP, ping, PPPoE y cola activa del cliente."""
    resultado = {
        "ip": ip,
        "pppoe_usuario": pppoe_usuario,
        "router_conectado": False,
        "en_linea": False,
        "latencia_ms": None,
        "uptime": None,
        "mac_detectada": None,
        "cola_nombre": None,
        "velocidad_actual": None,
        "bytes_transmitidos": None,
        "moroso": False,
        "detalle": "Sin datos de conexión",
    }

    if not router:
        return resultado

    lista_m = _lista_morosos(router)
    prefijo_limpio, _ = _slug_plan_pcq(getattr(router, "prefijo_address_list", None), None, 10, 5)
    parent_down = getattr(router, "queue_parent_down", None) or "Download"
    parent_up = getattr(router, "queue_parent_up", None) or "Upload"

    api = obtener_conexion_mikrotik(router, timeout=2.5)
    resultado["router_conectado"] = True
    try:
        clean_ip = _limpiar_ip(ip) or None
        addr_items: list[dict] = []

        if clean_ip:
            try:
                addr_items = list(api.path("ip", "firewall", "address-list"))
                resultado["moroso"] = any(
                    item.get("list") == lista_m
                    and _limpiar_ip(item.get("address")) == clean_ip
                    and not _es_disabled_ros(item.get("disabled"))
                    for item in addr_items
                )
            except Exception:
                pass

        if pppoe_usuario:
            try:
                activas = [a for a in list(api.path("ppp", "active")) if a.get("name") == pppoe_usuario]
                if activas:
                    act = activas[0]
                    resultado["en_linea"] = True
                    resultado["uptime"] = act.get("uptime")
                    resultado["mac_detectada"] = act.get("caller-id")
                    resultado["detalle"] = f"Sesión PPPoE activa (Uptime: {act.get('uptime', 'N/A')})"
                    if not resultado["ip"] and act.get("address"):
                        resultado["ip"] = act.get("address")
            except Exception:
                pass

        if clean_ip:
            try:
                arps = [
                    a for a in list(api.path("ip", "arp"))
                    if _limpiar_ip(a.get("address")) == clean_ip and not _es_disabled_ros(a.get("disabled")) and not a.get("invalid")
                ]
                if arps:
                    mac = (arps[0].get("mac-address") or "").strip()
                    iface = (arps[0].get("interface") or "").strip()
                    if mac:
                        resultado["mac_detectada"] = mac
                    resultado["en_linea"] = True
                    if iface and mac:
                        resultado["detalle"] = f"En línea en {iface} (MAC: {mac})"
                    elif mac:
                        resultado["detalle"] = f"En línea (MAC: {mac})"
                    elif iface:
                        resultado["detalle"] = f"En línea en {iface}"
                    else:
                        resultado["detalle"] = "En línea"
            except Exception:
                pass

            try:
                for p in list(api("/ping", **{"address": clean_ip, "count": "2"})):
                    if "time" in p:
                        resultado["en_linea"] = True
                        try:
                            resultado["latencia_ms"] = float(str(p["time"]).replace("ms", "").strip())
                        except Exception:
                            pass
                        break
            except Exception:
                pass

            encontro_cola = False
            try:
                queues = [
                    q for q in list(api.path("queue", "simple"))
                    if q.get("target") in (f"{clean_ip}/32", clean_ip)
                    or str(q.get("target", "")).startswith(f"{clean_ip}/")
                ]
                if queues and getattr(router, "modo_control", "simple_queue") != "queue_tree_cliente":
                    q = queues[0]
                    encontro_cola = True
                    resultado["cola_nombre"] = q.get("name")
                    resultado["velocidad_actual"] = q.get("max-limit")
                    resultado["bytes_transmitidos"] = q.get("bytes")

                    bytes_str = str(q.get("bytes", "0/0"))
                    if bytes_str != "0/0":
                        partes_b = bytes_str.split("/")
                        if len(partes_b) == 2 and (int(partes_b[0] or 0) > 0 or int(partes_b[1] or 0) > 0):
                            resultado["en_linea"] = True

                    if not resultado["detalle"] or resultado["detalle"] == "Sin datos de conexión":
                        resultado["detalle"] = f"Cola Simple activa ({q.get('max-limit', 'N/A')})"
            except Exception:
                pass

            if not encontro_cola:
                try:
                    mangles = list(api.path("ip", "firewall", "mangle"))
                    tree_queues = list(api.path("queue", "tree"))
                    qt_info = _extraer_trafico_queue_tree(
                        mangles,
                        tree_queues,
                        clean_ip,
                        parent_down=parent_down,
                        parent_up=parent_up,
                    )
                    if qt_info:
                        encontro_cola = True
                        resultado["cola_nombre"] = qt_info["cola_nombre"]
                        resultado["velocidad_actual"] = qt_info["limite_max"]
                        resultado["bytes_transmitidos"] = qt_info["bytes_total"]
                        if qt_info["bytes_total"] != "0/0":
                            partes_b = qt_info["bytes_total"].split("/")
                            if len(partes_b) == 2 and (int(partes_b[0] or 0) > 0 or int(partes_b[1] or 0) > 0):
                                resultado["en_linea"] = True
                        if not resultado["detalle"] or resultado["detalle"] == "Sin datos de conexión":
                            resultado["detalle"] = f"Árbol de Colas activo ({qt_info['limite_max']})"
                except Exception:
                    pass

            if not encontro_cola and addr_items:
                lista_plan = next(
                    (
                        item.get("list")
                        for item in addr_items
                        if _limpiar_ip(item.get("address")) == clean_ip
                        and str(item.get("list") or "").startswith(prefijo_limpio)
                        and item.get("list") != lista_m
                        and not _es_disabled_ros(item.get("disabled"))
                    ),
                    None,
                )
                if lista_plan:
                    resultado["cola_nombre"] = lista_plan
                    resultado["velocidad_actual"] = f"PCQ ({lista_plan})"
                    if not resultado["detalle"] or resultado["detalle"] == "Sin datos de conexión":
                        resultado["detalle"] = f"Plan PCQ asignado ({lista_plan})"

        return resultado
    finally:
        api.close()


def vincular_arp_mac(
    ip: str,
    mac: str,
    interfaz: str | None = None,
    comentario: str = "",
    router: RouterConexionDTO | None = None,
) -> dict:
    """Crea o actualiza un amarre estático IP-MAC en la tabla ARP del router."""
    clean_ip = ip.strip()
    clean_mac = mac.strip().upper()

    api = obtener_conexion_mikrotik(router, timeout=3.0)
    try:
        arp_path = api.path("ip", "arp")
        existentes = [item for item in list(arp_path) if item.get("address") == clean_ip]

        iface_resuelta = interfaz
        if not iface_resuelta:
            try:
                target_ip_obj = ipaddress.ip_address(clean_ip)
                ip_addrs = list(api.path("ip", "address"))
                for addr_row in ip_addrs:
                    cidr = addr_row.get("address", "")
                    if "/" in cidr and not addr_row.get("disabled"):
                        if target_ip_obj in ipaddress.ip_network(cidr, strict=False):
                            iface_resuelta = addr_row.get("interface")
                            break
                if not iface_resuelta:
                    bridges = [b.get("name") for b in list(api.path("interface", "bridge")) if not b.get("disabled")]
                    if "LAN" in bridges:
                        iface_resuelta = "LAN"
                    elif bridges:
                        iface_resuelta = bridges[0]
                    elif ip_addrs:
                        iface_resuelta = ip_addrs[0].get("interface", "ether2")
                    else:
                        iface_resuelta = "ether2"
            except Exception:
                iface_resuelta = "LAN"

        datos = {
            "address": clean_ip,
            "mac-address": clean_mac,
            "interface": iface_resuelta,
            "comment": comentario or f"TSEE Amarre MAC - {clean_ip}",
        }

        if existentes:
            datos[".id"] = existentes[0][".id"]
            arp_path.update(**datos)
            estado_res, verbo = "actualizado", "actualizada"
        else:
            arp_path.add(**datos)
            estado_res, verbo = "creado", "estática creada"
        return {
            "resultado": estado_res,
            "ip": clean_ip,
            "mac": clean_mac,
            "interfaz": iface_resuelta,
            "mensaje": f"Vinculación ARP {verbo} para {clean_ip} -> {clean_mac} ({iface_resuelta})",
        }
    finally:
        api.close()


def reiniciar_sesion_cliente(
    ip: str | None = None,
    pppoe_usuario: str | None = None,
    router: RouterConexionDTO | None = None,
) -> dict:
    """Desconecta la sesión PPPoE o reinicia la entrada ARP del cliente y envía un ping."""
    api = obtener_conexion_mikrotik(router, timeout=3.0)
    removidos = []
    try:
        if pppoe_usuario:
            ppp_active = api.path("ppp", "active")
            for item in list(ppp_active):
                if item.get("name") == pppoe_usuario.strip():
                    ppp_active.remove(item[".id"])
                    removidos.append(f"Sesión PPPoE '{pppoe_usuario}' desconectada")
        if ip:
            clean_ip = ip.split("/")[0].strip()
            arp_path = api.path("ip", "arp")
            for item in list(arp_path):
                if item.get("address") == clean_ip:
                    if item.get("dynamic") in (True, "true", "yes"):
                        arp_path.remove(item[".id"])
                        removidos.append(f"Entrada ARP dinámica {clean_ip} liberada")
                    else:
                        arp_path.update(**{".id": item[".id"], "disabled": True})
                        arp_path.update(**{".id": item[".id"], "disabled": False})
                        removidos.append(f"Amarre ARP estático {clean_ip} reiniciado")
            try:
                list(api("/ping", **{"address": clean_ip, "count": "2"}))
                removidos.append(f"Sondeo ICMP enviado a {clean_ip}")
            except Exception:
                pass
        return {
            "ok": True,
            "status": "ok",
            "detalles": removidos if removidos else ["Tabla ARP consultada sin sesiones colgadas."],
            "mensaje": "Sesión reiniciada en RouterOS.",
        }
    finally:
        api.close()


def _parsear_rate_bps(rate_str: str) -> tuple[int, int]:
    """Separa el campo 'subida/bajada' de una cola simple en dos enteros en bps."""
    partes = (rate_str or "0/0").split("/")
    if len(partes) == 2:
        try:
            return int(partes[0]), int(partes[1])
        except (ValueError, TypeError):
            pass
    return 0, 0


def _aplicar_metricas_trafico(resultado: dict, down_bps: int, up_bps: int, bytes_total: str, limite_max: str) -> dict:
    """Llena las métricas de subida y bajada en bps, kbps y Mbps dentro del diccionario de salida."""
    resultado["limite_max"] = limite_max or "N/A"
    resultado["bytes_total"] = bytes_total or "0/0"
    resultado["subida_bps"] = up_bps
    resultado["bajada_bps"] = down_bps
    resultado["subida_kbps"] = round(up_bps / 1000, 1)
    resultado["bajada_kbps"] = round(down_bps / 1000, 1)
    resultado["subida_mbps"] = round(up_bps / 1_000_000, 2)
    resultado["bajada_mbps"] = round(down_bps / 1_000_000, 2)
    return resultado


def _buscar_simple_queue(queues: list[dict], clean_ip: str | None, queue_name: str | None, pppoe_usuario: str | None) -> dict | None:
    """Busca la cola simple de un cliente por IP, nombre de cola o usuario PPPoE."""
    if clean_ip:
        for q in queues:
            t = q.get("target", "")
            if t in (f"{clean_ip}/32", clean_ip) or t.startswith(f"{clean_ip}/"):
                return q
    if queue_name:
        for q in queues:
            if q.get("name") == queue_name:
                return q
    if pppoe_usuario:
        p_user = pppoe_usuario.strip().lower()
        for q in queues:
            q_name = (q.get("name") or "").lower()
            if p_user in q_name or q_name == f"<{p_user}>":
                return q
    return None


def obtener_trafico_cola_cliente(
    target_ip: str | None = None,
    queue_name: str | None = None,
    router: RouterConexionDTO | None = None,
    pppoe_usuario: str | None = None,
) -> dict:
    """Consulta el tráfico instantáneo de subida y bajada de un cliente en el router."""
    resultado = {
        "bajada_bps": 0,
        "subida_bps": 0,
        "bajada_kbps": 0.0,
        "subida_kbps": 0.0,
        "bajada_mbps": 0.0,
        "subida_mbps": 0.0,
        "bytes_total": "0/0",
        "limite_max": "N/A",
        "timestamp": None,
    }

    if not router or (not target_ip and not queue_name and not pppoe_usuario):
        return resultado

    clean_ip = _limpiar_ip(target_ip) or None
    modo = getattr(router, "modo_control", "simple_queue") or "simple_queue"
    parent_down = getattr(router, "queue_parent_down", None) or "Download"
    parent_up = getattr(router, "queue_parent_up", None) or "Upload"

    api = obtener_conexion_mikrotik(router, timeout=2.0)

    def _intentar_queue_tree() -> dict | None:
        if not clean_ip:
            return None
        try:
            qt_info = _extraer_trafico_queue_tree(
                list(api.path("ip", "firewall", "mangle")),
                list(api.path("queue", "tree")),
                clean_ip,
                parent_down=parent_down,
                parent_up=parent_up,
            )
            if qt_info:
                return _aplicar_metricas_trafico(
                    resultado,
                    qt_info["bajada_bps"],
                    qt_info["subida_bps"],
                    qt_info["bytes_total"],
                    qt_info["limite_max"],
                )
        except Exception:
            pass
        return None

    try:
        if modo == "queue_tree_cliente":
            qt_res = _intentar_queue_tree()
            if qt_res:
                return qt_res

        simple_path = api.path("queue", "simple")
        encontrada = None
        if clean_ip:
            queues_ip = _consultar_path_filtrado(
                simple_path,
                keys=(".id", "name", "target", "rate", "bytes", "max-limit"),
                target=(f"{clean_ip}/32", clean_ip),
            )
            encontrada = _buscar_simple_queue(queues_ip, clean_ip, None, None)
        if not encontrada and (queue_name or pppoe_usuario):
            encontrada = _buscar_simple_queue(list(simple_path), clean_ip, queue_name, pppoe_usuario)
        if encontrada:
            up_bps, down_bps = _parsear_rate_bps(encontrada.get("rate", "0/0"))
            return _aplicar_metricas_trafico(
                resultado,
                down_bps,
                up_bps,
                encontrada.get("bytes", "0/0"),
                encontrada.get("max-limit", "N/A"),
            )

        if modo != "queue_tree_cliente":
            qt_res = _intentar_queue_tree()
            if qt_res:
                return qt_res

        if clean_ip and modo == "pcq_address_list":
            try:
                prefijo_limpio, _ = _slug_plan_pcq(getattr(router, "prefijo_address_list", None), None, 10, 5)
                lista_m = _lista_morosos(router)
                for item in list(api.path("ip", "firewall", "address-list")):
                    lname = str(item.get("list") or "")
                    if (
                        _limpiar_ip(item.get("address")) == clean_ip
                        and lname.startswith(prefijo_limpio)
                        and lname != lista_m
                        and not _es_disabled_ros(item.get("disabled"))
                    ):
                        resultado["limite_max"] = f"PCQ ({lname})"
                        break
            except Exception:
                pass

        return resultado
    finally:
        api.close()


def obtener_trafico_lote_queues(
    targets: list[dict],
    router: RouterConexionDTO | None = None,
) -> dict:
    """Lee el tráfico en tiempo real de varios clientes en una sola conexión al router."""
    resultado = {
        t["cliente_id"]: {
            "bajada_bps": 0,
            "subida_bps": 0,
            "bajada_kbps": 0.0,
            "subida_kbps": 0.0,
            "bajada_mbps": 0.0,
            "subida_mbps": 0.0,
            "porcentaje_bajada": 0,
            "porcentaje_subida": 0,
            "bytes_total": "0/0",
            "limite_max": "N/A",
            "online": False,
        }
        for t in targets
    }

    if not router or not targets:
        return resultado

    try:
        api = obtener_conexion_mikrotik(router, timeout=2.0)
    except Exception:
        return resultado

    modo = getattr(router, "modo_control", "simple_queue") or "simple_queue"
    parent_down = getattr(router, "queue_parent_down", None) or "Download"
    parent_up = getattr(router, "queue_parent_up", None) or "Upload"

    try:
        all_queues = list(api.path("queue", "simple"))
        mangles: list[dict] | None = None
        tree_queues: list[dict] | None = None

        def _cargar_qt():
            nonlocal mangles, tree_queues
            if mangles is None:
                try:
                    mangles = list(api.path("ip", "firewall", "mangle"))
                    tree_queues = list(api.path("queue", "tree"))
                except Exception:
                    mangles, tree_queues = [], []

        if modo == "queue_tree_cliente":
            _cargar_qt()

        for t in targets:
            cid = t["cliente_id"]
            clean_ip = _limpiar_ip(t.get("ip"))
            pppoe_user = (t.get("pppoe_usuario") or "").strip().lower()
            plan_down = t.get("bajada_mbps") or 10
            plan_up = t.get("subida_mbps") or 3
            plan_down_bps = max(1, plan_down * 1_000_000)
            plan_up_bps = max(1, plan_up * 1_000_000)

            qt_info = None
            if modo == "queue_tree_cliente" and clean_ip:
                _cargar_qt()
                qt_info = _extraer_trafico_queue_tree(
                    mangles or [],
                    tree_queues or [],
                    clean_ip,
                    parent_down=parent_down,
                    parent_up=parent_up,
                )

            encontrada = None
            if not qt_info:
                for q in all_queues:
                    q_target = q.get("target", "")
                    q_name = q.get("name", "").lower()

                    if clean_ip and (q_target in (f"{clean_ip}/32", clean_ip) or clean_ip in q_target):
                        encontrada = q
                        break
                    if clean_ip and clean_ip.replace(".", "_") in q_name:
                        encontrada = q
                        break
                    if pppoe_user and (pppoe_user in q_name or q_name == f"<{pppoe_user}>"):
                        encontrada = q
                        break

            if not qt_info and not encontrada and modo != "queue_tree_cliente" and clean_ip:
                _cargar_qt()
                qt_info = _extraer_trafico_queue_tree(
                    mangles or [],
                    tree_queues or [],
                    clean_ip,
                    parent_down=parent_down,
                    parent_up=parent_up,
                )

            if qt_info:
                down_bps = qt_info["bajada_bps"]
                up_bps = qt_info["subida_bps"]
                bytes_tot = qt_info["bytes_total"]
                lim_max = qt_info["limite_max"]
            elif encontrada:
                up_bps, down_bps = _parsear_rate_bps(encontrada.get("rate", "0/0"))
                bytes_tot = encontrada.get("bytes", "0/0")
                lim_max = encontrada.get("max-limit", f"{plan_up}M/{plan_down}M")
            else:
                continue

            resultado[cid] = {
                "bajada_bps": down_bps,
                "subida_bps": up_bps,
                "bajada_kbps": round(down_bps / 1000, 1),
                "subida_kbps": round(up_bps / 1000, 1),
                "bajada_mbps": round(down_bps / 1_000_000, 2),
                "subida_mbps": round(up_bps / 1_000_000, 2),
                "porcentaje_bajada": min(100, int((down_bps / plan_down_bps) * 100)),
                "porcentaje_subida": min(100, int((up_bps / plan_up_bps) * 100)),
                "bytes_total": bytes_tot,
                "limite_max": lim_max,
                "online": (down_bps > 200 or up_bps > 200),
            }

        return resultado
    except Exception:
        return resultado
    finally:
        try:
            api.close()
        except Exception:
            pass


def _parsear_limite_mbps(valor: str, por_defecto: int = 5) -> int:
    """Convierte cadenas de límite de RouterOS (ej. '10M', '512K', '1G') a Mbps enteros."""
    v = str(valor or "").strip().upper()
    if not v or v == "0":
        return por_defecto
    if v.endswith("G"):
        return max(1, int(float(v[:-1]) * 1000))
    if v.endswith("M"):
        return max(1, int(float(v[:-1])))
    if v.endswith("K"):
        return max(1, int(float(v[:-1]) / 1000))
    return max(1, int(float(v) / 1_000_000)) if v.isdigit() else por_defecto


def escanear_clientes_en_router(
    router: RouterConexionDTO | None = None,
) -> dict:
    """Escanea colas simples, PPPoE, listas de direcciones y Queue Tree para importar clientes."""
    parent_down = getattr(router, "queue_parent_down", None) or "Download"
    parent_up = getattr(router, "queue_parent_up", None) or "Upload"

    api = obtener_conexion_mikrotik(router, timeout=5.0)
    try:
        queues_path = api.path("queue", "simple")
        secrets_path = api.path("ppp", "secret")
        addr_path = api.path("ip", "firewall", "address-list")

        queues_encontradas = []
        for q in list(queues_path):
            target = q.get("target", "")
            ip_limpia = target.split("/")[0] if "/" in target else target
            max_limit = q.get("max-limit", "0/0")
            subida_mbps, bajada_mbps = 5, 10
            if "/" in max_limit:
                parts = max_limit.split("/")
                try:
                    subida_mbps = _parsear_limite_mbps(parts[0], 5)
                    bajada_mbps = _parsear_limite_mbps(parts[1], 10)
                except Exception:
                    pass

            queues_encontradas.append({
                "id_remoto": q.get(".id"),
                "nombre": q.get("name"),
                "ip": ip_limpia,
                "max_limit": max_limit,
                "bajada_mbps": bajada_mbps,
                "subida_mbps": subida_mbps,
                "comentario": q.get("comment", ""),
                "disabled": _es_disabled_ros(q.get("disabled")),
                "tipo": "simple_queue",
            })

        secrets_encontrados = [
            {
                "id_remoto": s.get(".id"),
                "usuario": s.get("name"),
                "password": s.get("password", ""),
                "profile": s.get("profile", ""),
                "remote_ip": s.get("remote-address") or None,
                "comentario": s.get("comment", ""),
                "disabled": _es_disabled_ros(s.get("disabled")),
                "tipo": "pppoe",
            }
            for s in list(secrets_path)
        ]

        address_list_encontradas = []
        for a in list(addr_path):
            raw_addr = (a.get("address") or "").strip()
            ip_limpia = raw_addr.split("/")[0] if "/" in raw_addr else raw_addr
            if not ip_limpia or "." not in ip_limpia:
                continue
            lista_nombre = a.get("list", "address_list")
            comentario = a.get("comment", "")
            address_list_encontradas.append({
                "id_remoto": a.get(".id"),
                "nombre": comentario or f"{lista_nombre} ({ip_limpia})",
                "ip": ip_limpia,
                "lista": lista_nombre,
                "comentario": comentario,
                "disabled": _es_disabled_ros(a.get("disabled")),
                "tipo": "address_list",
            })

        # Escanear clientes en Queue Tree + Mangle
        queue_tree_encontradas = []
        try:
            mangles = list(api.path("ip", "firewall", "mangle"))
            tree_queues = list(api.path("queue", "tree"))
        except Exception:
            mangles, tree_queues = [], []

        ips_mangle: list[str] = []
        ips_vistas: set[str] = set()
        for m in mangles:
            action = str(m.get("action") or "").strip().lower()
            if action not in ("mark-connection", "mark-packet"):
                continue
            for campo in ("src-address", "dst-address"):
                raw = m.get(campo)
                if raw and _es_ipv4_host(raw):
                    c_ip = _limpiar_ip(raw)
                    if c_ip not in ips_vistas:
                        ips_vistas.add(c_ip)
                        ips_mangle.append(c_ip)

        for c_ip in ips_mangle:
            marcas = _buscar_packet_marks_por_ip(mangles, c_ip)
            if not marcas["down"] and not marcas["up"]:
                continue
            q_down, q_up = _encontrar_colas_tree_por_marcas(
                tree_queues,
                marcas["down"],
                marcas["up"],
                parent_down=parent_down,
                parent_up=parent_up,
            )
            if not q_down and not q_up:
                continue

            bajada_raw = (q_down.get("max-limit") if q_down else None) or (q_up.get("max-limit") if q_up else None)
            subida_raw = (q_up.get("max-limit") if q_up else None) or (q_down.get("max-limit") if q_down else None)
            bajada_mbps = _parsear_limite_mbps(bajada_raw, 10)
            subida_mbps = _parsear_limite_mbps(subida_raw, bajada_mbps)

            q_ref = q_down or q_up
            nombre_raw = marcas["comment"] or (q_ref.get("name") or f"Cliente {c_ip}")
            nombre_limpio = re.sub(r"(_Down|_DOWN|_UP|_Up|_down|_up)$", "", str(nombre_raw)).strip()

            colas_dis = [
                _es_disabled_ros(q.get("disabled"))
                for q in (q_down, q_up)
                if q is not None
            ]
            esta_disabled = bool(marcas["disabled"] or (colas_dis and all(colas_dis)))

            queue_tree_encontradas.append({
                "id_remoto": q_ref.get(".id"),
                "nombre": nombre_limpio or f"Cliente {c_ip}",
                "ip": c_ip,
                "max_limit": f"{subida_mbps}M/{bajada_mbps}M",
                "bajada_mbps": bajada_mbps,
                "subida_mbps": subida_mbps,
                "packet_mark": marcas["down"] or marcas["up"],
                "comentario": q_ref.get("comment") or marcas["comment"] or "",
                "disabled": esta_disabled,
                "tipo": "queue_tree_cliente",
            })

        return {
            "total_queues": len(queues_encontradas),
            "total_secrets": len(secrets_encontrados),
            "total_address_lists": len(address_list_encontradas),
            "total_queue_tree": len(queue_tree_encontradas),
            "queues": queues_encontradas,
            "secrets": secrets_encontrados,
            "address_lists": address_list_encontradas,
            "queue_tree": queue_tree_encontradas,
        }
    finally:
        api.close()


def _detectar_padres_y_tipos_queue_tree(
    tree_queues: list[dict],
    interfaces_conocidas: set[str],
) -> tuple[str, str, str | None, str | None, str, str, list[str]]:
    """Identifica las colas padre de descarga/subida, interfaces y tipos de cola usados."""
    activos = [q for q in tree_queues if not _es_disabled_ros(q.get("disabled"))]
    nombres_cola = {str(q.get("name") or "").strip() for q in activos if q.get("name")}
    parents_referenciados = {
        str(q.get("parent") or "").strip()
        for q in activos
        if q.get("parent") in nombres_cola
    }

    padres = [
        q for q in activos
        if q.get("name") in parents_referenciados
        or (not q.get("packet-mark") and q.get("parent") not in nombres_cola)
    ]
    nombres_padres = [str(p.get("name")).strip() for p in padres if p.get("name")]

    def _buscar_padre(keywords: tuple[str, ...], fallback_idx: int) -> dict | None:
        for p in padres:
            txt = f"{p.get('name', '')} {p.get('comment', '')}".lower()
            if any(k in txt for k in keywords):
                return p
        return padres[fallback_idx] if len(padres) > fallback_idx else None

    p_down_obj = _buscar_padre(("down", "descarg", "baj"), 0)
    p_up_obj = _buscar_padre(("up", "sub"), 1)
    if p_up_obj is p_down_obj and len(padres) > 1:
        p_up_obj = next((p for p in padres if p is not p_down_obj), p_up_obj)

    parent_down = str(p_down_obj.get("name")).strip() if p_down_obj and p_down_obj.get("name") else "Download"
    parent_up = str(p_up_obj.get("name")).strip() if p_up_obj and p_up_obj.get("name") else "Upload"

    iface_lan = None
    if p_down_obj and p_down_obj.get("parent") in interfaces_conocidas:
        iface_lan = str(p_down_obj.get("parent")).strip()
    iface_wan = None
    if p_up_obj and p_up_obj.get("parent") in interfaces_conocidas:
        iface_wan = str(p_up_obj.get("parent")).strip()

    hijos_down = Counter(
        str(q.get("queue")).strip()
        for q in activos
        if q.get("parent") == parent_down and q.get("queue")
    )
    hijos_up = Counter(
        str(q.get("queue")).strip()
        for q in activos
        if q.get("parent") == parent_up and q.get("queue")
    )
    if not hijos_down or not hijos_up:
        for q in activos:
            qt = str(q.get("queue") or "").strip()
            if not qt or not q.get("packet-mark"):
                continue
            ql = (q.get("name") or "").lower()
            if "down" in ql:
                hijos_down[qt] += 1
            elif "up" in ql:
                hijos_up[qt] += 1

    qt_down = hijos_down.most_common(1)[0][0] if hijos_down else "default-small"
    qt_up = hijos_up.most_common(1)[0][0] if hijos_up else "default-small"

    return parent_down, parent_up, iface_lan, iface_wan, qt_down, qt_up, nombres_padres


def detectar_configuracion_router(router: RouterConexionDTO | None = None) -> dict:
    """Inspecciona en solo lectura la configuración real del MikroTik y sugiere perfil TSEE."""
    api = obtener_conexion_mikrotik(router, timeout=4.0)
    try:
        def _leer(*path) -> list[dict]:
            try:
                return list(api.path(*path))
            except Exception:
                return []

        simple_queues = _leer("queue", "simple")
        tree_queues = _leer("queue", "tree")
        mangles = _leer("ip", "firewall", "mangle")
        ppp_secrets = _leer("ppp", "secret")
        addr_lists = _leer("ip", "firewall", "address-list")
        queue_types = _leer("queue", "type")
        bridges = _leer("interface", "bridge")
        interfaces = _leer("interface")

        simple_act = [q for q in simple_queues if not _es_disabled_ros(q.get("disabled"))]
        simple_dis = len(simple_queues) - len(simple_act)
        tree_hijos_act = [
            q for q in tree_queues
            if not _es_disabled_ros(q.get("disabled")) and q.get("packet-mark")
        ]
        ppp_act = [s for s in ppp_secrets if not _es_disabled_ros(s.get("disabled"))]

        mangles_act = [m for m in mangles if not _es_disabled_ros(m.get("disabled"))]
        mangle_por_ip = sum(
            1 for m in mangles_act
            if str(m.get("action") or "").lower() in ("mark-connection", "mark-packet")
            and (m.get("src-address") or m.get("dst-address"))
        )
        mangle_por_lista = sum(
            1 for m in mangles_act
            if str(m.get("action") or "").lower() in ("mark-connection", "mark-packet")
            and (m.get("src-address-list") or m.get("dst-address-list"))
        )

        listas_unicas = sorted({str(a.get("list")).strip() for a in addr_lists if a.get("list")})
        lista_morosos = next(
            (l for l in listas_unicas if l.lower() == "morosos"),
            next((l for l in listas_unicas if any(k in l.lower() for k in ("moros", "corte", "suspend"))), "morosos"),
        )

        nombres_ifaces = {
            str(i.get("name")).strip()
            for i in (bridges + interfaces)
            if i.get("name") and not _es_disabled_ros(i.get("disabled"))
        }
        (
            parent_down,
            parent_up,
            iface_lan,
            iface_wan,
            qt_down,
            qt_up,
            nombres_padres,
        ) = _detectar_padres_y_tipos_queue_tree(tree_queues, nombres_ifaces)

        if not iface_lan:
            bridges_act = [str(b.get("name")).strip() for b in bridges if b.get("name") and not _es_disabled_ros(b.get("disabled"))]
            if "LAN" in bridges_act:
                iface_lan = "LAN"
            elif bridges_act:
                iface_lan = bridges_act[0]

        if not iface_wan and "ether1" in nombres_ifaces:
            iface_wan = "ether1"

        amarre_arp = any(
            str(item.get("arp") or "").lower() == "reply-only" and not _es_disabled_ros(item.get("disabled"))
            for item in (bridges + interfaces)
        )

        # Decisión de modo_control dominante
        clientes_tree_est = len({str(q.get("packet-mark")).strip() for q in tree_hijos_act})
        clientes_simple_est = len(simple_act)
        clientes_ppp_est = len(ppp_act)

        if clientes_ppp_est > max(clientes_simple_est, clientes_tree_est):
            modo_control = "pppoe"
        elif len(tree_hijos_act) > clientes_simple_est:
            modo_control = "pcq_address_list" if mangle_por_lista >= mangle_por_ip else "queue_tree_cliente"
        else:
            modo_control = "simple_queue"

        if modo_control == "simple_queue" and simple_act:
            c_sq_types = Counter()
            for q in simple_act:
                qt = str(q.get("queue") or "").strip()
                if "/" in qt:
                    parts = qt.split("/", 1)
                    if parts[0]:
                        c_sq_types[("up", parts[0])] += 1
                    if parts[1]:
                        c_sq_types[("down", parts[1])] += 1
            downs = [(k[1], v) for k, v in c_sq_types.items() if k[0] == "down"]
            ups = [(k[1], v) for k, v in c_sq_types.items() if k[0] == "up"]
            if downs:
                qt_down = max(downs, key=lambda x: x[1])[0]
            if ups:
                qt_up = max(ups, key=lambda x: x[1])[0]

        if modo_control == "pppoe":
            modo_corte = "pppoe_address_list" if any(l.lower() == "morosos" for l in listas_unicas) else "pppoe_disable"
        else:
            modo_corte = "address_list"

        conteos = {
            "simple_queues_activas": len(simple_act),
            "simple_queues_deshabilitadas": simple_dis,
            "queue_tree_activas": len(tree_hijos_act),
            "mangle_por_ip": mangle_por_ip,
            "mangle_por_lista": mangle_por_lista,
            "pppoe_secrets_activos": len(ppp_act),
            "address_lists_distintas": len(listas_unicas),
        }

        etiquetas = {
            "simple_queue": "Colas Simples (/queue/simple)",
            "pppoe": "PPPoE Secrets (/ppp/secret)",
            "pcq_address_list": "PCQ + Address List por Plan",
            "queue_tree_cliente": "Árbol de Colas + Mangle por cliente",
        }
        partes_resumen = [f"Detectado: {etiquetas.get(modo_control, modo_control)}."]
        if len(tree_hijos_act) > 0:
            partes_resumen.append(f"{len(tree_hijos_act)} colas activas en Árbol de Colas ({parent_down}/{parent_up}).")
        if len(simple_act) > 0 or simple_dis > 0:
            partes_resumen.append(f"{len(simple_act)} colas simples activas ({simple_dis} deshabilitadas).")
        if len(ppp_act) > 0:
            partes_resumen.append(f"{len(ppp_act)} secrets PPPoE activos.")
        if amarre_arp:
            partes_resumen.append("Amarre ARP reply-only activo.")

        return {
            "sugerencia": {
                "modo_control": modo_control,
                "modo_corte": modo_corte,
                "lista_morosos": lista_morosos,
                "queue_parent_down": parent_down,
                "queue_parent_up": parent_up,
                "queue_type_down": qt_down,
                "queue_type_up": qt_up,
                "interfaz_lan": iface_lan,
                "interfaz_wan": iface_wan,
                "amarre_arp": amarre_arp,
            },
            "conteos": conteos,
            "opciones_router": {
                "queue_parents": nombres_padres,
                "queue_types": sorted({str(t.get("name")).strip() for t in queue_types if t.get("name")}),
                "interfaces": sorted(nombres_ifaces),
                "address_lists": listas_unicas,
            },
            "resumen": " ".join(partes_resumen),
        }
    finally:
        api.close()


def escanear_vecinos_en_router(
    router: RouterConexionDTO | None = None,
) -> list[dict]:
    """Consulta los vecinos descubiertos por el router para detectar otros routers y antenas."""
    api = obtener_conexion_mikrotik(router, timeout=4.0)
    try:
        neighbors_path = api.path("ip", "neighbor")
        vecinos = []
        vistos = set()

        for n in list(neighbors_path):
            raw_ip = (n.get("address") or n.get("address4") or "").strip()
            ip_limpia = raw_ip.split("/")[0] if "/" in raw_ip else raw_ip
            mac = (n.get("mac-address") or "").strip() or None
            identidad = (n.get("identity") or n.get("system-description") or "").strip()
            interfaz = (n.get("interface-name") or n.get("interface") or "").strip()
            plataforma = (n.get("platform") or "").strip()
            board = (n.get("board") or "").strip()
            version = (n.get("version") or "").strip()

            clave = (ip_limpia or "", mac or "", interfaz)
            if clave in vistos:
                continue
            vistos.add(clave)

            texto_hw = f"{plataforma} {board}".lower()
            es_router_mk = (
                "mikrotik" in plataforma.lower()
                and any(k in board.lower() for k in ("rb", "ccr", "hex", "hap", "chr", "crs", "router"))
            )

            vecinos.append({
                "identity": identidad or (f"Equipo {ip_limpia or mac or interfaz}".strip()),
                "ip": ip_limpia or None,
                "mac": mac,
                "interfaz": interfaz,
                "plataforma": plataforma or "Desconocida",
                "modelo": board or version or None,
                "version": version or None,
                "tipo_sugerido": "router" if es_router_mk else "sector",
                "es_mikrotik": "mikrotik" in texto_hw,
            })

        return vecinos
    finally:
        api.close()

