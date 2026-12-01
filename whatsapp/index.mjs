// Servicio puente de WhatsApp con Baileys para enviar notificaciones y recibir mensajes del agente.
import http from "node:http";
import crypto from "node:crypto";
import fs from "node:fs";
import baileys, {
  DisconnectReason,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} from "@whiskeysockets/baileys";
import pino from "pino";
import QRCode from "qrcode";

const makeWASocket = baileys.default || baileys.makeWASocket || baileys;
const AUTH_DIR = "/app/tsee_auth_info";
const PORT = Number(process.env.PORT || 8080);
const API_KEY = (process.env.WHATSAPP_API_KEY || "").trim();
const ALLOWED_ORIGIN = (process.env.ALLOWED_ORIGIN || "http://localhost:5173").trim();
const BACKEND_WEBHOOK_URL = (
  process.env.BACKEND_WEBHOOK_URL || "http://host.docker.internal:8000/api/v1/agente/whatsapp/entrante"
).trim();
const MAX_BODY_BYTES = 64 * 1024;
const logger = pino({ level: "silent" });

// Compara la clave recibida en la cabecera contra la clave configurada sin revelar su contenido.
function validarApiKey(req) {
  if (!API_KEY) return false;
  const authHeader = String(req.headers["authorization"] || "").replace(/^Bearer\s+/i, "").trim();
  const candidata = String(req.headers["apikey"] || authHeader || "").trim();
  if (!candidata) return false;
  const bufA = Buffer.from(candidata, "utf8");
  const bufB = Buffer.from(API_KEY, "utf8");
  if (bufA.length !== bufB.length) return false;
  return crypto.timingSafeEqual(bufA, bufB);
}

let sock = null;
let estadoConexion = "connecting";
let qrActual = null;
let telefonoConectado = null;
let iniciando = false;

const cacheMensajes = new Map();
const mensajesEnviadosPorBot = new Set();
const mensajesProcesados = new Set();

// Guarda un identificador en el conjunto manteniendo un límite máximo de 500 elementos.
function registrarIdAcotado(conjunto, id) {
  if (!id) return;
  conjunto.add(id);
  if (conjunto.size > 500) {
    const primero = conjunto.values().next().value;
    if (primero) conjunto.delete(primero);
  }
}

// Almacena temporalmente un mensaje enviado por el bot para evitar ecos y permitir reintentos.
function guardarMensajeReintento(msgEnviado, texto) {
  const id = msgEnviado?.key?.id;
  if (!id) return;
  registrarIdAcotado(mensajesEnviadosPorBot, id);
  cacheMensajes.set(id, msgEnviado.message || { conversation: texto });
  if (cacheMensajes.size > 500) {
    const primero = cacheMensajes.keys().next().value;
    if (primero) cacheMensajes.delete(primero);
  }
}

// Obtiene el texto útil de mensajes normales, temporales, de una vista o con pie de foto.
function extraerTextoMensaje(message) {
  if (!message) return "";
  const interno =
    message.ephemeralMessage?.message ||
    message.viewOnceMessage?.message ||
    message.viewOnceMessageV2?.message ||
    message;
  return String(
    interno.conversation ||
      interno.extendedTextMessage?.text ||
      interno.imageMessage?.caption ||
      interno.videoMessage?.caption ||
      ""
  ).trim();
}

// Obtiene el número telefónico real del remitente aunque WhatsApp envíe un identificador interno.
async function resolverRemitenteNumero(msg) {
  const key = msg?.key || {};
  const candidatos = [key.remoteJidAlt, key.participantAlt, key.participant, key.remoteJid].filter(Boolean);
  for (const cand of candidatos) {
    if (typeof cand === "string" && cand.endsWith("@s.whatsapp.net")) {
      return cand.split(":")[0].split("@")[0];
    }
  }
  const jid = key.remoteJid || "";
  if (jid.endsWith("@lid") && sock?.signalRepository?.lidMapping?.getPNForLID) {
    try {
      const pnJid = await sock.signalRepository.lidMapping.getPNForLID(jid);
      if (pnJid) {
        return String(pnJid).split(":")[0].split("@")[0];
      }
    } catch {}
  }
  return String(jid).split(":")[0].split("@")[0];
}

// Filtra mensajes entrantes válidos, los envía al backend del agente y responde por WhatsApp.
async function reenviarMensajeAlAgente(msg) {
  const key = msg?.key || {};
  const msgId = key.id || "";
  const remoteJid = key.remoteJid || "";
  if (!remoteJid || remoteJid === "status@broadcast" || remoteJid.endsWith("@g.us")) return;
  if (msgId && (mensajesProcesados.has(msgId) || mensajesEnviadosPorBot.has(msgId))) return;

  const tsSeg = Number(msg.messageTimestamp || 0);
  if (tsSeg > 0 && Math.floor(Date.now() / 1000) - tsSeg > 120) return;

  const texto = extraerTextoMensaje(msg.message);
  if (!texto) return;

  const remitente = await resolverRemitenteNumero(msg);
  if (!remitente) return;

  const conectadoClean = String(telefonoConectado || "").replace(/\D/g, "");
  const remitenteClean = String(remitente).replace(/\D/g, "");
  const esAutoChatPropio = Boolean(conectadoClean && remitenteClean === conectadoClean);

  if (key.fromMe && !esAutoChatPropio) return;

  if (msgId) registrarIdAcotado(mensajesProcesados, msgId);

  try {
    const resp = await fetch(BACKEND_WEBHOOK_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-WhatsApp-Key": API_KEY,
      },
      body: JSON.stringify({
        remitente: remitenteClean || remitente,
        jid: remoteJid,
        mensaje: texto,
        message_id: msgId || null,
      }),
      signal: AbortSignal.timeout(45000),
    });

    if (!resp.ok) {
      if (resp.status !== 401) {
        console.warn(`[TSEE WA] Webhook agente respondió HTTP ${resp.status}`);
      }
      return;
    }

    const data = await resp.json();
    if (data?.autorizado && data?.respuesta && sock) {
      const sent = await sock.sendMessage(remoteJid, { text: String(data.respuesta) });
      guardarMensajeReintento(sent, String(data.respuesta));
    }
  } catch (err) {
    console.error("[TSEE WA] Error reenviando mensaje entrante al agente:", err?.message || err);
  }
}

// Inicia la sesión de WhatsApp, genera el código QR y reconecta automáticamente si se cae.
async function iniciarWhatsApp() {
  if (iniciando) return;
  iniciando = true;
  try {
    fs.mkdirSync(AUTH_DIR, { recursive: true });
    const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);

    let version = [2, 3000, 1015901307];
    try {
      const latest = await fetchLatestBaileysVersion();
      if (latest?.version) version = latest.version;
    } catch {}

    sock = makeWASocket({
      version,
      auth: state,
      logger,
      printQRInTerminal: false,
      browser: ["TecnoService TSEE", "Chrome", "1.0.0"],
      syncFullHistory: false,
      markOnlineOnConnect: false,
      getMessage: async (key) => {
        if (key?.id && cacheMensajes.has(key.id)) {
          return cacheMensajes.get(key.id);
        }
        return { conversation: "" };
      },
    });

    sock.ev.on("creds.update", saveCreds);

    sock.ev.on("messages.upsert", async ({ messages, type }) => {
      if (type !== "notify" || !Array.isArray(messages)) return;
      for (const msg of messages) {
        await reenviarMensajeAlAgente(msg);
      }
    });

    sock.ev.on("connection.update", async (update) => {
      const { connection, lastDisconnect, qr } = update;

      if (qr) {
        estadoConexion = "qr";
        try {
          qrActual = await QRCode.toDataURL(qr, {
            margin: 1,
            width: 280,
            color: { dark: "#0f1d33", light: "#ffffff" },
          });
          console.log("[TSEE WA] Nuevo codigo QR generado.");
        } catch (err) {
          console.error("[TSEE WA] Error generando QR:", err);
        }
      }

      if (connection === "open") {
        estadoConexion = "open";
        qrActual = null;
        const rawId = sock?.user?.id || "";
        telefonoConectado = rawId.split(":")[0].split("@")[0] || "Vinculado";
        console.log(`[TSEE WA] Conectado a WhatsApp (${telefonoConectado})`);
      }

      if (connection === "close") {
        const statusCode = lastDisconnect?.error?.output?.statusCode;
        const sesionCerrada = statusCode === DisconnectReason.loggedOut;
        qrActual = null;
        telefonoConectado = null;
        estadoConexion = "close";

        if (sesionCerrada) {
          try {
            if (fs.existsSync(AUTH_DIR)) {
              for (const item of fs.readdirSync(AUTH_DIR)) {
                fs.rmSync(`${AUTH_DIR}/${item}`, { recursive: true, force: true });
              }
            }
          } catch {}
        }

        setTimeout(() => {
          iniciando = false;
          void iniciarWhatsApp();
        }, 3000);
      }
    });
  } finally {
    iniciando = false;
  }
}

// Cierra la conexión actual, borra las credenciales guardadas y solicita un nuevo QR.
async function cerrarSesionYReiniciar() {
  console.log("[TSEE WA] Desvinculando cuenta de WhatsApp y eliminando sesion...");
  if (sock) {
    try {
      sock.ev.removeAllListeners();
      sock.end(undefined);
    } catch (e) {
      console.error("[TSEE WA] Error al detener socket:", e);
    }
    sock = null;
  }

  try {
    if (fs.existsSync(AUTH_DIR)) {
      for (const item of fs.readdirSync(AUTH_DIR)) {
        fs.rmSync(`${AUTH_DIR}/${item}`, { recursive: true, force: true });
      }
    }
  } catch (err) {
    console.error("[TSEE WA] Error al limpiar directorio auth:", err);
  }

  estadoConexion = "connecting";
  qrActual = null;
  telefonoConectado = null;
  iniciando = false;

  await new Promise((r) => setTimeout(r, 600));
  void iniciarWhatsApp();
}

// Espera brevemente hasta que exista un código QR disponible o la sesión quede abierta.
async function esperarQrOConexion(timeoutMs = 7000) {
  const inicio = Date.now();
  while (Date.now() - inicio < timeoutMs) {
    if (estadoConexion === "open" || qrActual) return;
    await new Promise((r) => setTimeout(r, 250));
  }
}

// Normaliza un número mexicano y busca su identificador real en WhatsApp antes de enviar.
async function resolverJid(numeroRaw) {
  const digitos = String(numeroRaw || "").replace(/\D/g, "");
  if (!digitos) throw new Error("Numero vacio");

  const candidatos = [digitos];
  if (digitos.length === 10) {
    candidatos.unshift(`521${digitos}`, `52${digitos}`);
  } else if (digitos.length === 12 && digitos.startsWith("52")) {
    candidatos.unshift(`521${digitos.slice(2)}`, digitos);
  } else if (digitos.length === 13 && digitos.startsWith("521")) {
    candidatos.unshift(digitos, `52${digitos.slice(3)}`);
  }

  for (const cand of candidatos) {
    try {
      const res = await sock.onWhatsApp(cand);
      if (Array.isArray(res) && res[0]?.exists && res[0]?.jid) {
        return res[0].jid;
      }
    } catch {}
  }
  const fallback = digitos.length === 10 ? `521${digitos}` : digitos;
  return `${fallback}@s.whatsapp.net`;
}

// Envía una respuesta HTTP en formato JSON con el código de estado indicado.
function responderJson(res, status, data) {
  res.writeHead(status);
  res.end(JSON.stringify(data));
}

// Servidor HTTP local que expone rutas de estado, QR, desvinculación y envío de mensajes.
const server = http.createServer(async (req, res) => {
  const urlObj = new URL(req.url || "/", `http://localhost:${PORT}`);
  const pathname = urlObj.pathname;

  res.setHeader("Access-Control-Allow-Origin", ALLOWED_ORIGIN);
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type, apikey, Authorization");
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("X-Frame-Options", "DENY");
  res.setHeader("Referrer-Policy", "no-referrer");
  res.setHeader("Cache-Control", "no-store");
  if (req.method === "OPTIONS") {
    res.writeHead(204);
    res.end();
    return;
  }

  if (!validarApiKey(req, urlObj)) {
    res.setHeader("Content-Type", "application/json");
    return responderJson(res, 401, { error: "No autorizado: API key invalida o ausente." });
  }

  if (req.method === "GET" && (pathname === "/" || pathname === "/qr")) {
    await esperarQrOConexion(3000);
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    res.writeHead(200);
    if (estadoConexion === "open") {
      res.end(`<!doctype html><html><head><meta charset="utf-8"><title>WhatsApp TSEE</title></head>
      <body style="font-family:Inter,sans-serif;background:#f6f6f7;display:flex;align-items:center;justify-content:center;height:100vh;margin:0">
        <div style="background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:32px;text-align:center;max-width:400px">
          <h2 style="color:#0f1d33;margin-top:0">WhatsApp Vinculado</h2>
          <p style="color:#15803d;font-weight:600">Estado: EN LÍNEA (${telefonoConectado || "Activo"})</p>
          <p style="color:#64748b;font-size:14px">Ya puedes enviar notificaciones y usar el Agente Operativo de TSEE.</p>
        </div>
      </body></html>`);
      return;
    }
    res.end(`<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="5"><title>Escanear QR WhatsApp — TSEE</title></head>
    <body style="font-family:Inter,sans-serif;background:#f6f6f7;display:flex;align-items:center;justify-content:center;height:100vh;margin:0">
      <div style="background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:32px;text-align:center;max-width:400px">
        <h2 style="color:#0f1d33;margin-top:0">Vincular WhatsApp TSEE</h2>
        ${
          qrActual
            ? `<img src="${qrActual}" style="width:260px;height:260px;border:1px solid #e2e8f0;border-radius:8px" />`
            : `<p style="color:#64748b">Generando código QR, espera unos segundos...</p>`
        }
        <p style="color:#475569;font-size:13px;margin-top:16px">Abre WhatsApp en tu teléfono &rarr; Dispositivos vinculados &rarr; Vincular un dispositivo.</p>
      </div>
    </body></html>`);
    return;
  }

  res.setHeader("Content-Type", "application/json");

  // Estado de la conexión
  if (req.method === "GET" && pathname.startsWith("/instance/connectionState/")) {
    const instance = pathname.split("/").pop() || "tsee_instance";
    return responderJson(res, 200, {
      instance: {
        instanceName: instance,
        state: estadoConexion === "open" ? "open" : estadoConexion,
        phone: telefonoConectado,
      },
    });
  }

  // Desvincular / Cerrar sesión (Logout)
  if (
    (req.method === "DELETE" || req.method === "POST") &&
    (pathname.startsWith("/instance/logout/") || pathname.startsWith("/instance/delete/"))
  ) {
    try {
      await cerrarSesionYReiniciar();
      await esperarQrOConexion(7000);
      return responderJson(res, 200, {
        status: "SUCCESS",
        message: "Instancia desvinculada exitosamente",
        base64: qrActual,
        qrcode: { base64: qrActual },
      });
    } catch (err) {
      console.error("[TSEE WA] Error al desvincular:", err);
      return responderJson(res, 500, { error: "Error al desvincular instancia" });
    }
  }

  // Obtener QR o estado de conexión
  if (req.method === "GET" && pathname.startsWith("/instance/connect/")) {
    const instance = pathname.split("/").pop() || "tsee_instance";
    await esperarQrOConexion(6000);
    if (estadoConexion === "open") {
      return responderJson(res, 200, {
        instance: { instanceName: instance, state: "open", phone: telefonoConectado },
      });
    }
    return responderJson(res, 200, {
      instance: { instanceName: instance, state: estadoConexion },
      base64: qrActual,
      qrcode: { base64: qrActual },
    });
  }

  if (req.method === "POST" && pathname === "/instance/create") {
    await esperarQrOConexion(5000);
    return responderJson(res, 201, {
      instance: { instanceName: "tsee_instance", state: estadoConexion },
      base64: qrActual,
      qrcode: { base64: qrActual },
    });
  }

  if (req.method === "POST" && pathname.startsWith("/message/sendText/")) {
    let body = "";
    let excedido = false;
    req.on("data", (chunk) => {
      if (body.length + chunk.length > MAX_BODY_BYTES) {
        excedido = true;
        req.destroy();
        return;
      }
      body += chunk;
    });
    req.on("end", async () => {
      if (excedido) return;
      try {
        if (estadoConexion !== "open" || !sock) {
          return responderJson(res, 503, {
            error: "WhatsApp no está vinculado aún. Escanea el código QR primero.",
          });
        }
        const payload = JSON.parse(body || "{}");
        const number = payload.number || "";
        const text = payload.text || payload?.textMessage?.text || "";
        if (!number || !text) {
          return responderJson(res, 400, { error: "Faltan parámetros 'number' o 'text'." });
        }
        const jid = await resolverJid(number);
        const sent = await sock.sendMessage(jid, { text });
        guardarMensajeReintento(sent, text);
        return responderJson(res, 201, {
          key: sent?.key || { remoteJid: jid },
          message: { conversation: text },
          status: "PENDING",
        });
      } catch (err) {
        console.error("[TSEE WA] Error al enviar mensaje:", err);
        return responderJson(res, 500, { error: "Error interno al enviar mensaje WhatsApp" });
      }
    });
    return;
  }

  responderJson(res, 404, { error: "Ruta no encontrada" });
});

server.listen(PORT, "0.0.0.0", () => {
  console.log(`[TSEE WA] Servidor escuchando en puerto ${PORT}`);
  if (!API_KEY) {
    console.warn("[TSEE WA] ADVERTENCIA: WHATSAPP_API_KEY no definida; toda petición HTTP será rechazada con 401.");
  }
  void iniciarWhatsApp();
});
