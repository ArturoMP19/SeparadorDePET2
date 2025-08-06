# Importar librerías necesarias
import cv2
import threading
import sqlite3
from datetime import datetime
from ultralytics import YOLO
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
import requests
import time
import socket
import sys
import numpy as np

# Cargar modelo YOLO
model = YOLO('best.pt')

# Configuración del servidor de la Orange Pi Zero 3
HOST = '192.168.1.93'  # Dirección IP de tu Orange Pi Zero 3
PORT_CONTROL = 65432  # Puerto para comandos de control
PORT_CAMERA = 65433   # Puerto para transmisión de cámara

# Variables globales para control del sistema
running = False
frame_count = 0
detection_thread = None

# Variables globales para los sockets
client_control_socket = None  # Socket para enviar comandos
client_camera_socket = None   # Socket para recibir video

# Crear base de datos SQLite
conn_sql = sqlite3.connect('detecciones.db')
cursor = conn_sql.cursor()
cursor.execute('''CREATE TABLE IF NOT EXISTS detecciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    clase TEXT,
    confianza REAL,
    fecha TEXT
)''')
conn_sql.commit()
conn_sql.close()

def connect_to_servers():
    """Conecta ambos sockets al servidor (control y cámara)."""
    global client_control_socket, client_camera_socket

    # Conexión al socket de control
    try:
        client_control_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client_control_socket.settimeout(5)
        client_control_socket.connect((HOST, PORT_CONTROL))
        print(f"Conectado al servidor de control en {HOST}:{PORT_CONTROL}.")
    except Exception as e:
        print(f"Error al conectar al servidor de control: {e}")
        close_sockets()
        return False

    # Conexión al socket de la cámara
    try:
        client_camera_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client_camera_socket.settimeout(5)
        client_camera_socket.connect((HOST, PORT_CAMERA))
        print(f"Conectado al servidor de cámara en {HOST}:{PORT_CAMERA}.")
        client_camera_socket.settimeout(None)  # Sin timeout para recibir frames
    except Exception as e:
        print(f"Error al conectar al servidor de cámara: {e}")
        close_sockets()
        return False

    return True

def send_command(command):
    """Envía un comando al servidor a través del socket de control."""
    global client_control_socket
    if client_control_socket:
        try:
            client_control_socket.sendall(command.encode())
            data = client_control_socket.recv(1024)
            server_response = data.decode()
            print(f"Respuesta del servidor de control: {server_response}")
        except socket.error as e:
            print(f"Error de socket al enviar/recibir comando: {e}")
            close_sockets()
        except Exception as e:
            print(f"Error inesperado al enviar comando: {e}")
            close_sockets()
    else:
        print("El socket de control no está conectado.")

def close_sockets():
    """Cierra ambas conexiones de socket."""
    global client_control_socket, client_camera_socket
    if client_control_socket:
        print("Cerrando conexión del socket de control.")
        client_control_socket.close()
        client_control_socket = None
    if client_camera_socket:
        print("Cerrando conexión del socket de la cámara.")
        client_camera_socket.close()
        client_camera_socket = None

def detectar():
    """Función principal de detección que recibe video por socket."""
    global running, client_camera_socket

    last_detection_time = 0
    detection_interval = 2  # Intervalo entre detecciones en segundos

    while running:
        try:
            # Recibir tamaño del frame (4 bytes)
            raw_frame_size = client_camera_socket.recv(4)
            if not raw_frame_size:
                print("Servidor de cámara desconectado o no se recibió el tamaño del frame.")
                break
            frame_size = int.from_bytes(raw_frame_size, 'big')

            # Recibir los datos del frame completo
            frame_data = b''
            while len(frame_data) < frame_size:
                packet = client_camera_socket.recv(frame_size - len(frame_data))
                if not packet:
                    print("No se recibieron más datos. ¿Servidor de cámara desconectado?")
                    break
                frame_data += packet

            # Verificar si el frame está completo
            if len(frame_data) < frame_size:
                print(f"Frame incompleto recibido. Se esperaban {frame_size} bytes, se obtuvieron {len(frame_data)}.")
                continue

            # Decodificar el frame recibido
            frame = cv2.imdecode(np.frombuffer(frame_data, np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                print("Error: No se pudo decodificar el frame.")
                continue

            current_time = time.time()
            # Solo realizar detección cada cierto intervalo
            if current_time - last_detection_time < detection_interval:
                # Actualizar imagen en interfaz sin detección
                img_tk = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
                cam_label.config(image=img_tk)
                cam_label.image = img_tk
                root.update_idletasks()
                time.sleep(0.01)
                continue

            # Redimensionar frame para detección
            frame_resized = cv2.resize(frame, (640, 480))

            # Realizar predicción con YOLO
            results = model.predict(frame_resized, verbose=False)
            for result in results:
                boxes = result.boxes
                if boxes is None:
                    continue
                    
                for box in boxes:
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])

                    # Solo procesar detecciones con alta confianza
                    if conf >= 0.8:
                        clase = model.names[cls]
                        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                        # Guardar detección en base de datos
                        conn = sqlite3.connect('detecciones.db')
                        cursor = conn.cursor()
                        cursor.execute("INSERT INTO detecciones (clase, confianza, fecha) VALUES (?, ?, ?)",
                                       (clase, conf, fecha))
                        conn.commit()
                        conn.close()

                        print(f"[{fecha}] Detectado: {clase} ({conf:.2f})")

                        # Enviar comando "activar" al Orange Pi Zero 3
                        send_command("activar")

            last_detection_time = current_time

            # Actualizar imagen en interfaz
            img_tk = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
            cam_label.config(image=img_tk)
            cam_label.image = img_tk
            root.update_idletasks()

        except socket.error as e:
            print(f"Error de socket durante la detección de cámara: {e}. Reconectando...")
            break
        except Exception as e:
            print(f"Ocurrió un error inesperado durante la detección: {e}")
            break

    print("Detección detenida.")
    close_sockets()

def cargar_datos():
    """Cargar últimas detecciones en la tabla."""
    # Limpiar tabla actual
    for row in tabla.get_children():
        tabla.delete(row)

    # Obtener últimas 10 detecciones de la base de datos
    conn = sqlite3.connect('detecciones.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM detecciones ORDER BY id DESC LIMIT 10")
    rows = cursor.fetchall()
    conn.close()

    # Insertar datos en la tabla
    for row in rows:
        tabla.insert("", tk.END, values=row)

def iniciar():
    """Iniciar el sistema de detección."""
    global running, detection_thread
    if not running:
        # Intentar conectar a ambos servidores
        if connect_to_servers():
            running = True
            detection_thread = threading.Thread(target=detectar, daemon=True)
            detection_thread.start()
        else:
            print("No se pudo iniciar la detección debido a un problema de conexión con los servidores.")

def detener():
    """Detener el sistema de detección."""
    global running, detection_thread
    running = False
    # Esperar a que termine el hilo de detección
    if detection_thread and detection_thread.is_alive():
        detection_thread.join(timeout=2)
        if detection_thread.is_alive():
            print("El hilo de detección no se detuvo a tiempo.")
    close_sockets()

# Crear interfaz principal
root = tk.Tk()
root.title("Sistema de Detección de Botellas")
root.geometry("800x600")

# Crear pestañas
notebook = ttk.Notebook(root)
notebook.pack(fill='both', expand=True)

# Pestaña de cámara
pestaña_cam = ttk.Frame(notebook)
notebook.add(pestaña_cam, text='Cámara')
cam_label = tk.Label(pestaña_cam)
cam_label.pack()
# Botones de control
btn_iniciar = tk.Button(pestaña_cam, text="Iniciar Detección", command=iniciar)
btn_iniciar.pack(side=tk.LEFT, padx=10)
btn_detener = tk.Button(pestaña_cam, text="Detener", command=detener)
btn_detener.pack(side=tk.LEFT)

# Pestaña de base de datos
pestaña_db = ttk.Frame(notebook)
notebook.add(pestaña_db, text='Base de Datos')

# Configurar tabla para mostrar detecciones
cols = ('ID', 'Clase', 'Confianza', 'Fecha')
tabla = ttk.Treeview(pestaña_db, columns=cols, show='headings')
for col in cols:
    tabla.heading(col, text=col)
    tabla.column(col, width=100)
tabla.pack(fill='both', expand=True)
# Botón para actualizar datos
btn_cargar = tk.Button(pestaña_db, text="Actualizar Datos", command=cargar_datos)
btn_cargar.pack(pady=10)

def on_closing():
    """Función para manejar el cierre de la aplicación."""
    detener()
    root.destroy()

# Configurar evento de cierre de ventana
root.protocol("WM_DELETE_WINDOW", on_closing)
# Ejecutar aplicación
root.mainloop()