#!/usr/bin/env python3

# Importar librerías necesarias
import time
import sys
import wiringpi
import socket
from lcd_components import LCD

# Configuración del servidor
HOST = '0.0.0.0'    # Escucha en todas las interfaces de la Orange Pi
PORT = 65432        # Puerto que se usará para la comunicación

# Configuración de hardware (pines wiringPi)
PWM_PIN = 3         # Pin 3 para control del servo
TRIG_PIN = 2        # Pin 2 para trigger del sensor ultrasónico
ECHO_PIN = 6        # Pin 6 para echo del sensor ultrasónico

# Constantes de tiempo y distancia
MAX_DETECTION_TIME = 10  # Tiempo máximo para el ciclo de detección (segundos)
MIN_DIST = 5             # Distancia mínima de detección (cm)
MAX_DIST = 35            # Distancia máxima de detección (cm)

# Variables de estado del sistema
detectando = False
start_time_detection = 0  # Tiempo de inicio del ciclo de detección

def set_angle(angle):
    """Controla el ángulo del servomotor."""
    pulse = 5 + (angle / 180.0) * 20
    wiringpi.softPwmWrite(PWM_PIN, int(pulse))

def distance():
    """Mide la distancia usando el sensor ultrasónico HC-SR04."""
    # Asegurar que TRIG esté en LOW antes del pulso
    wiringpi.digitalWrite(TRIG_PIN, 0)
    time.sleep(0.000002)

    # Enviar pulso HIGH por 10 microsegundos
    wiringpi.digitalWrite(TRIG_PIN, 1)
    time.sleep(0.00001)
    wiringpi.digitalWrite(TRIG_PIN, 0)

    # Medir tiempo del pulso ECHO con timeout
    start_time = time.time()
    timeout_start_echo = time.time()
    while wiringpi.digitalRead(ECHO_PIN) == 0:
        if time.time() - timeout_start_echo > 0.1:
            return 999  # Error de timeout
        start_time = time.time()

    stop_time = time.time()
    timeout_stop_echo = time.time()
    while wiringpi.digitalRead(ECHO_PIN) == 1:
        if time.time() - timeout_stop_echo > 0.1:
            return 999  # Error de timeout
        stop_time = time.time()

    # Calcular distancia
    time_elapsed = stop_time - start_time
    distancia = (time_elapsed * 34300) / 2  # Convertir a cm
    return distancia

def cleanup_gpio_and_lcd():
    """Función para limpiar GPIO y LCD al salir del programa."""
    print("\nRealizando limpieza de GPIO y LCD...")
    wiringpi.softPwmWrite(PWM_PIN, 0)  # Apagar PWM del servo
    wiringpi.digitalWrite(TRIG_PIN, 0)  # TRIG en LOW
    LCD.update_display(line1="Apagando...", line2="Hasta Pronto!", line3="", line4="")
    time.sleep(1)
    LCD.lcd_byte(0x01, LCD.LCD_CMD)  # Limpiar LCD
    LCD.lcd_byte(0x08, LCD.LCD_CMD)  # Apagar backlight
    sys.exit(0)

# Inicialización del sistema
print("Inicializando sistema...")
wiringpi.wiringPiSetup()
LCD.lcd_init()

# Configurar pines GPIO
wiringpi.pinMode(PWM_PIN, 1)  # PWM para servo
wiringpi.softPwmCreate(PWM_PIN, 0, 200)  # Configurar SoftPWM
wiringpi.pinMode(TRIG_PIN, 1)  # TRIG como salida
wiringpi.pinMode(ECHO_PIN, 0)  # ECHO como entrada
wiringpi.digitalWrite(TRIG_PIN, 0)
time.sleep(0.5)

# Posición inicial del servo
set_angle(0)
print(f"Servidor escuchando en {HOST}:{PORT}...")
LCD.update_display(line1="Iniciando Sistema...", line2="", line3="", line4="")

# Bucle principal del servidor
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as Server:
    Server.bind((HOST, PORT))
    Server.listen()
    Server.settimeout(0.1)  # Timeout para accept() y recv()

    connection = None
    address = None

    try:
        while True:  # Bucle infinito del servidor
            # Manejar conexión/desconexión del cliente
            if connection is None:
                try:
                    connection, address = Server.accept()
                    connection.settimeout(0.1)
                    print(f"Conexión establecida con {address}")
                    LCD.update_display(line1="    Funcionando", line2="", line3=" Estado: Iniciado", line4="")
                    set_angle(0)  # Servo en posición inicial
                except socket.timeout:
                    print(f"Esperando Cliente en {HOST}:{PORT}...")
                    time.sleep(5)
                    continue
                except OSError as e:
                    print(f"Error al aceptar conexión: {e}")
                    time.sleep(1)
                    continue

            # Leer comandos del cliente
            try:
                data = connection.recv(1024)
                if not data:  # Cliente cerró la conexión
                    print(f"Cliente {address} ha cerrado la conexión.")
                    connection.close()
                    connection = None
                    address = None
                    detectando = False
                    LCD.update_display(line1="Cliente Desconectado", line2="", line3="Esperando Cliente", line4="")
                    set_angle(0)
                    continue

                message = data.decode().strip()
                print(f"Mensaje recibido de {address}: {message}")

                # Procesar comando "activar"
                if message.lower() == "activar":
                    if not detectando:
                        print("Recibido 'Activar'. Iniciando ciclo de detección.")
                        detectando = True
                        start_time_detection = time.time()
                        set_angle(90)  # Abrir compuerta (servo a 90°)
                        LCD.update_display(line1=" Detectando", line2="", line3=" Estado: Detectando", line4="")
                        connection.sendall(b"Servidor: Deteccion iniciada.")
                    else:
                        connection.sendall(b"Servidor: Deteccion ya activa.")
                else:
                    connection.sendall(b"Servidor: Comando no reconocido. Solo 'activar'.")

            except socket.timeout:
                pass  # No hay mensajes del cliente
            except ConnectionResetError:
                print(f"Cliente {address} ha desconectado abruptamente.")
                connection.close()
                connection = None
                address = None
                detectando = False
                LCD.update_display(line1="Cliente Desconectado", line2="", line3="Esperando Cliente", line4="")
                set_angle(0)
                continue
            except Exception as e:
                print(f"Error en la comunicación con el cliente: {e}")
                connection.close()
                connection = None
                address = None
                detectando = False
                LCD.update_display(line1="Error de Conexion", line2="", line3=str(e)[:LCD.LCD_WIDTH], line4="")
                time.sleep(2)
                continue

            # Lógica del sensor ultrasónico (solo si está detectando)
            if detectando:
                current_time = time.time()
                elapsed_time = current_time - start_time_detection
                dist = distance()

                # Objeto detectado en rango válido antes del tiempo límite
                if MIN_DIST <= dist <= MAX_DIST and elapsed_time < MAX_DETECTION_TIME:
                    print(f"Detección exitosa a {dist:.2f} cm. Cerrando compuerta.")
                    LCD.update_display(line1="Cerrando Compuerta", line2="", line3="Estado: Inicial", line4="")
                    set_angle(0)  # Cerrar compuerta
                    detectando = False
                    if connection:
                        try:
                            connection.sendall(f"Servidor: Objeto detectado a {dist:.2f}cm. Compuerta cerrada.".encode())
                        except Exception as e:
                            print(f"Error al enviar confirmacion de deteccion: {e}")

                # Tiempo límite alcanzado
                elif elapsed_time >= MAX_DETECTION_TIME:
                    if MIN_DIST <= dist <= MAX_DIST:
                        # Objeto persistente después del tiempo límite
                        print(f"Sin Capacidad: Objeto presente por demasiado tiempo a {dist:.2f} cm.")
                        LCD.update_display(line1="Sin Capacidad", line2="", line3="Estado: Finalizado", line4="")
                        set_angle(0)
                        detectando = False
                        if connection:
                            try:
                                connection.sendall(b"Servidor: Estado 'Sin Capacidad'. Objeto persistente.")
                            except Exception as e:
                                print(f"Error al enviar mensaje de 'Sin Capacidad': {e}")
                    else:
                        # No se detectó objeto en el tiempo límite
                        print("Cerrando Compuerta (Sin detección temprana). Volviendo a En espera.")
                        LCD.update_display(line1="Cerrando Compuerta", line2="", line3="Estado: En espera", line4="")
                        set_angle(0)
                        detectando = False
                        if connection:
                            try:
                                connection.sendall(b"Servidor: No se detecto objeto. Compuerta cerrada.")
                            except Exception as e:
                                print(f"Error al enviar mensaje de no deteccion: {e}")

            time.sleep(0.05)  # Pausa para no sobrecargar la CPU

    except KeyboardInterrupt:
        print("Programa detenido por el usuario (Ctrl+C).")
    except Exception as e:
        print(f"Ocurrió un error inesperado en el bucle principal: {e}")
    finally:
        cleanup_gpio_and_lcd()  # Limpiar recursos al salir