from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, filters
from telegram import Update
from telegram.ext import ContextTypes
import mysql.connector
import datetime
import random

# ====================================
#  CONFIGURACIONES IMPORTANTES
# ====================================
ADMIN_CHAT_ID = 7493522529  # <-- TU CHAT PERSONAL PARA RECIBIR TICKETS


# ====================================
#  GENERAR FOLIO
# ====================================
def generar_folio():
    fecha = datetime.datetime.now().strftime("%Y%m%d")
    num = random.randint(1000, 9999)
    return f"CH-{fecha}-{num}"


# ====================================
#  CONEXIÓN A MYSQL
# ====================================
def conectar_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="hola",
        database="fruta",
        port=3308
    )

# Registrar cliente
def registrar_cliente(nombre):
    db = conectar_db()
    cursor = db.cursor()
    query = "INSERT INTO cliente (nombre) VALUES (%s)"
    cursor.execute(query, (nombre,))
    db.commit()
    cursor.close()
    db.close()

# Guardar tiket
def guardar_tiket(folio, cliente_id, total):
    db = conectar_db()
    cursor = db.cursor()
    query = """
        INSERT INTO tiket (folio, cliente_id, total, fecha)
        VALUES (%s, %s, %s, NOW())
    """
    cursor.execute(query, (folio, cliente_id, total))
    db.commit()
    tiket_id = cursor.lastrowid
    cursor.close()
    db.close()
    return tiket_id

# Guardar detalle
def guardar_detalle(tiket_id, item):
    db = conectar_db()
    cursor = db.cursor()

    # Buscar si es fruta o verdura
    fruta = buscar_fruta(item["producto"])
    verdura = buscar_verdura(item["producto"])

    fruta_id = fruta["id"] if fruta else None
    verdura_id = verdura["id"] if verdura else None

    subtotal = item["precio"] * item["cantidad"]

    query = """
        INSERT INTO detalle_tiket (tiket_id, fruta_id, verdura_id, cantidad, precio, subtotal)
        VALUES (%s, %s, %s, %s, %s, %s)
    """

    cursor.execute(query, (
        tiket_id,
        fruta_id,
        verdura_id,
        item["cantidad"],
        item["precio"],
        subtotal
    ))

    db.commit()
    cursor.close()
    db.close()

# ====================================
#  BUSCAR FRUTA Y VERDURA
# ====================================
def buscar_fruta(nombre):
    db = conectar_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM fruta WHERE nombre LIKE %s", (f"%{nombre}%",))
    resultados = cursor.fetchall()
    cursor.close()
    db.close()
    return resultados[0] if resultados else None

def buscar_verdura(nombre):
    db = conectar_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM verdura WHERE nombre LIKE %s", (f"%{nombre}%",))
    resultados = cursor.fetchall()
    cursor.close()
    db.close()
    return resultados[0] if resultados else None


# ====================================
#  MEMORIA DE USUARIOS
# ====================================
usuarios = {}


# ====================================
#  COMANDO /start
# ====================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.message.chat_id

    usuarios[chat_id] = {
        "estado": "pidiendo_nombre",
        "carrito": [],
        "ultimo_producto": None
    }

    await update.message.reply_text(
        "🍒 Hola, bienvenido a *Frutería Cherry*.\n¿Cómo te llamas?",
        parse_mode="Markdown"
    )


# ====================================
#  FORMAR TEXTO DEL CARRITO
# ====================================
def texto_carrito(lista):
    if not lista:
        return "🛒 Tu carrito está vacío.", 0
    
    total = 0
    texto = "🛒 *Tu carrito:*\n\n"
    
    for item in lista:
        subtotal = item["precio"] * item["cantidad"]
        total += subtotal
        texto += f"- {item['producto']} | {item['cantidad']} {item['unidad']} | ${subtotal:.2f}\n"

    texto += f"\n💵 *TOTAL:* ${total:.2f}"
    return texto, total


# ====================================
#  PROCESAR MENSAJES
# ====================================
async def responder(update: Update, context: ContextTypes.DEFAULT_TYPE):

    chat_id = update.message.chat_id
    mensaje = update.message.text.strip().lower()

    # Si el usuario no existe aún → inicializarlo
    if chat_id not in usuarios:
        usuarios[chat_id] = {
            "estado": "pidiendo_nombre",
            "carrito": [],
            "ultimo_producto": None
        }

    # -----------------------------
    #  SI PIDE NOMBRE
    # -----------------------------
    if usuarios[chat_id]["estado"] == "pidiendo_nombre":

        nombre = update.message.text.strip()
        usuarios[chat_id]["nombre"] = nombre
        usuarios[chat_id]["estado"] = "esperando_busqueda"

        # Registrar cliente
        registrar_cliente(nombre)

        # Guardar cliente_id
        db = conectar_db()
        cursor = db.cursor()
        cursor.execute("SELECT id FROM cliente WHERE nombre=%s ORDER BY id DESC LIMIT 1", (nombre,))
        usuarios[chat_id]["cliente_id"] = cursor.fetchone()[0]
        cursor.close()
        db.close()

        await update.message.reply_text(
            (
                f"🍒 Bienvenido a Cherry, *{nombre}*.\n"
                f"👉 Dime qué producto buscas.\n"
                f"🍎🥬 Tenemos Frutas y Verduras.\n"
                f"Estamos a tus órdenes."
            ),
            parse_mode="Markdown"
        )
        return
    

    # ===================================
    #  VER CARRITO
    # ===================================
    if mensaje in ["ver carrito", "mi carrito", "carrito"]:
        texto, total = texto_carrito(usuarios[chat_id]["carrito"])
        await update.message.reply_text(texto, parse_mode="Markdown")
        return


    # ===================================
    #  QUITAR PRODUCTO
    # ===================================
    if mensaje.startswith("quitar "):
        nombre_quitar = mensaje.replace("quitar ", "").strip()
        carrito = usuarios[chat_id]["carrito"]

        nuevo = [p for p in carrito if p["producto"].lower() != nombre_quitar]

        if len(nuevo) == len(carrito):
            await update.message.reply_text("❌ Ese producto no está en tu carrito.")
        else:
            usuarios[chat_id]["carrito"] = nuevo
            await update.message.reply_text("✔ Producto eliminado del carrito.")

        return


    # ===================================
    #  CONFIRMAR AGREGAR
    # ===================================
    if usuarios[chat_id]["estado"] == "confirmar_agregar":
        
        if mensaje in ["si", "sí"]:
            prod = usuarios[chat_id]["ultimo_producto"]
            usuarios[chat_id]["carrito"].append(prod)

            await update.message.reply_text("✔ Producto agregado al carrito.")
        
        else:
            await update.message.reply_text("Entendido, dime otro producto.")

        usuarios[chat_id]["estado"] = "esperando_busqueda"
        return


    # ===================================
    #  PAGAR
    # ===================================
    if mensaje == "pagar":
        
        carrito = usuarios[chat_id]["carrito"]

        if not carrito:
            await update.message.reply_text("🛒 Tu carrito está vacío.")
            return
        
        texto_ticket, total = texto_carrito(carrito)
        folio = generar_folio()

        # GUARDAR TIKET EN BD
        tiket_id = guardar_tiket(folio, usuarios[chat_id]["cliente_id"], total)

        # GUARDAR DETALLES
        for item in carrito:
            guardar_detalle(tiket_id, item)

        # Enviar al cliente
        await update.message.reply_text(
            f"🧾 *TU TICKET*\nFOLIO: `{folio}`\n\n" + texto_ticket,
            parse_mode="Markdown"
        )

        # Enviar al admin
        await context.bot.send_message(
            chat_id=ADMIN_CHAT_ID,
            text=(
                f"🧾 *NUEVO PEDIDO RECIBIDO*\n"
                f"FOLIO: `{folio}`\n"
                f"Cliente: {usuarios[chat_id]['nombre']}\n\n"
                + texto_ticket
            ),
            parse_mode="Markdown"
        )

        usuarios[chat_id]["carrito"] = []
        return


    # ===================================
    #  BUSCAR FRUTA
    # ===================================
    fruta = buscar_fruta(mensaje)
    if fruta:
        usuarios[chat_id]["ultimo_producto"] = {
            "producto": fruta["nombre"],
            "precio": float(fruta["precio"]),
            "unidad": fruta["unidad"],
            "cantidad": 1
        }

        usuarios[chat_id]["estado"] = "confirmar_agregar"

        await update.message.reply_text(
            f"🍎 *{fruta['nombre']}*\n"
            f"💲 {fruta['precio']} por {fruta['unidad']}\n\n"
            f"¿Deseas agregarlo al carrito? (Sí/No)",
            parse_mode="Markdown"
        )
        return


    # ===================================
    #  BUSCAR VERDURA
    # ===================================
    verdura = buscar_verdura(mensaje)
    if verdura:
        usuarios[chat_id]["ultimo_producto"] = {
            "producto": verdura["nombre"],
            "precio": float(verdura["precio"]),
            "unidad": verdura["unidad"],
            "cantidad": 1
        }

        usuarios[chat_id]["estado"] = "confirmar_agregar"

        await update.message.reply_text(
            f"🥦 *{verdura['nombre']}*\n"
            f"💲 {verdura['precio']} por {verdura['unidad']}\n\n"
            f"¿Deseas agregarlo al carrito? (Sí/No)",
            parse_mode="Markdown"
        )
        return

    # Si no existe
    await update.message.reply_text("❌ Ese producto no está disponible.")


# ====================================
#  INICIO DEL BOT
# ====================================
def main():
    app = ApplicationBuilder().token("8328293124:AAF7VkKCKL7ZmH9qxVrNFsxRstzfjhaUPII").build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT, responder))

    print("Bot encendido...")
    app.run_polling()

if __name__ == "__main__":
    main()
