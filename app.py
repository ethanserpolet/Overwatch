import threading
from flask import Flask, Response
import cv2
import numpy as np
import sounddevice as sd
from PIL import ImageGrab
import time
import queue
import io
import wave
import socket
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import datetime

app = Flask(__name__)

# Configuration vidéo
SCREEN_QUALITY = 85  # Qualité JPEG pour la capture d'écran
WEBCAM_QUALITY = 85  # Qualité JPEG pour la webcam
CAPTURE_SCALE = 1.0  # Échelle de capture d'écran
TARGET_FPS = 30

# Variables globales pour les statistiques
frame_count = 0
start_time = time.time()
audio_queue = queue.Queue()

# Initialisation de la webcam en HD
try:
    webcam = cv2.VideoCapture(0)
    webcam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    webcam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    webcam.set(cv2.CAP_PROP_FPS, TARGET_FPS)
    print("Webcam initialisée en HD")
except:
    webcam = None
    print("Pas de webcam détectée")


def get_fps():
    """Calcule le FPS actuel"""
    global frame_count, start_time
    elapsed_time = time.time() - start_time
    if elapsed_time > 1:
        fps = frame_count / elapsed_time
        frame_count = 0
        start_time = time.time()
        return fps
    return 0


# Configuration audio modifiée
SAMPLE_RATE = 44100
CHANNELS = 1  # Changé à mono pour plus de compatibilité
DTYPE = np.int16
BLOCK_SIZE = 2048  # Réduit pour une meilleure stabilité

# Vérification et configuration du périphérique audio
def get_audio_device():
    devices = sd.query_devices()
    print("\nPériphériques audio disponibles:")
    for i, device in enumerate(devices):
        print(
            f"{i}: {device['name']} (Entrées: {device['max_input_channels']}, Sorties: {device['max_output_channels']})")

    # Trouver le premier périphérique d'entrée valide
    default_input = sd.query_devices(kind='input')
    if default_input is not None:
        print(f"\nPériphérique d'entrée par défaut: {default_input['name']}")
        return default_input['index']
    return None


# Variables globales (inchangées)
frame_count = 0
start_time = time.time()
audio_queue = queue.Queue()

# Initialisation de la webcam (inchangée)
try:
    webcam = cv2.VideoCapture(0)
    webcam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    webcam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    webcam.set(cv2.CAP_PROP_FPS, TARGET_FPS)
    print("Webcam initialisée en HD")
except:
    webcam = None
    print("Pas de webcam détectée")


def audio_callback(indata, frames, time, status):
    """Callback pour la capture audio avec gestion d'erreur"""
    if status:
        print(f"Status audio: {status}")
    try:
        # Normalisation et conversion des données audio
        audio_data = (indata * np.iinfo(np.int16).max).astype(np.int16)
        audio_queue.put(audio_data.tobytes())
    except Exception as e:
        print(f"Erreur dans le callback audio: {e}")


def create_wav_header():
    """Crée l'en-tête WAV pour le streaming audio"""
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as wav:
        wav.setnchannels(CHANNELS)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(b'')
    return buffer.getvalue()


def capture_screen():
    """Capture l'écran avec des performances optimisées"""
    global frame_count
    last_capture_time = time.time()
    frame_interval = 1.0 / TARGET_FPS

    while True:
        current_time = time.time()
        if current_time - last_capture_time < frame_interval:
            time.sleep(0.001)  # Petit délai pour éviter la surcharge CPU
            continue

        try:
            # Capture d'écran
            screen = ImageGrab.grab()
            screen = np.array(screen)

            # Redimensionnement si nécessaire
            if CAPTURE_SCALE != 1.0:
                width = int(screen.shape[1] * CAPTURE_SCALE)
                height = int(screen.shape[0] * CAPTURE_SCALE)
                screen = cv2.resize(screen, (width, height),
                                    interpolation=cv2.INTER_AREA)

            # Conversion et compression
            frame = cv2.cvtColor(screen, cv2.COLOR_RGB2BGR)

            # Ajout des statistiques FPS
            current_fps = get_fps()
            if current_fps > 0:
                fps_text = f"FPS: {current_fps:.1f}"
                cv2.putText(frame, fps_text, (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

            # Compression JPEG optimisée
            encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), SCREEN_QUALITY]
            _, buffer = cv2.imencode('.jpg', frame, encode_param)
            frame_count += 1
            last_capture_time = current_time

            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')

        except Exception as e:
            print(f"Erreur de capture d'écran: {e}")
            time.sleep(0.1)


def capture_webcam():
    """Capture la webcam en HD"""
    while True:
        if webcam and webcam.isOpened():
            ret, frame = webcam.read()
            if ret:
                # Compression JPEG optimisée
                encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), WEBCAM_QUALITY]
                _, buffer = cv2.imencode('.jpg', frame, encode_param)
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        time.sleep(1.0 / TARGET_FPS)


def generate_audio():
    """Générateur pour le streaming audio"""
    yield create_wav_header()
    while True:
        try:
            data = audio_queue.get(timeout=0.1)
            yield data
        except queue.Empty:
            continue


@app.route('/')
def index():
    return """
    <html>
        <head>
            <title>Streaming Multi-Sources</title>
            <style>
                body { 
                    margin: 0; 
                    padding: 20px; 
                    background: #1a1a1a; 
                    color: white; 
                    font-family: Arial, sans-serif;
                }
                .controls { 
                    margin: 20px 0; 
                    padding: 15px;
                    background: #333;
                    border-radius: 8px;
                }
                .screen-container { 
                    position: relative; 
                    margin-top: 20px;
                }
                .screen { 
                    width: 100%; 
                    height: auto; 
                    border-radius: 8px;
                }
                .webcam {
                    position: fixed;
                    bottom: 20px;
                    right: 20px;
                    width: 480px;  /* Plus grande fenêtre webcam */
                    height: 360px;
                    border: 2px solid #444;
                    border-radius: 8px;
                    z-index: 1000;
                    overflow: hidden;
                    background: black;
                }
                .webcam img {
                    width: 100%;
                    height: 100%;
                    object-fit: cover;
                }
                .status {
                    position: fixed;
                    top: 20px;
                    right: 20px;
                    background: #28a745;
                    padding: 5px 10px;
                    border-radius: 4px;
                }
                .audio-controls {
                    margin: 20px 0;
                    padding: 15px;
                    background: #333;
                    border-radius: 8px;
                }
                input[type="range"] {
                    width: 200px;
                    margin: 10px 0;
                }
                label {
                    display: inline-block;
                    width: 150px;
                }
            </style>
            <script>
                function updateQuality(type, value) {
                    fetch(`/set_quality/${type}/${value}`);
                }

                function updateScale(value) {
                    fetch('/set_scale/' + value);
                }

                window.onload = function() {
                    const audio = document.getElementById('audioStream');

                    // Gestion des erreurs audio
                    audio.onerror = function() {
                        console.log('Erreur audio, reconnexion...');
                        audio.src = '/audio_feed?' + new Date().getTime();
                        audio.load();
                        audio.play();
                    };

                    // Reconnexion automatique
                    audio.onended = function() {
                        audio.src = '/audio_feed?' + new Date().getTime();
                        audio.load();
                        audio.play();
                    };
                };
            </script>
        </head>
        <body>
            <h1>Streaming Multi-Sources</h1>

            <div class="status">En ligne</div>

            <div class="audio-controls">
                <h3>Audio</h3>
                <audio id="audioStream" autoplay controls>
                    <source src="/audio_feed" type="audio/wav">
                    Votre navigateur ne supporte pas l'audio.
                </audio>
            </div>

            <div class="controls">
                <h3>Paramètres de qualité</h3>
                <div>
                    <label>Qualité écran (1-100): </label>
                    <input type="range" min="1" max="100" value="85" 
                           onchange="updateQuality('screen', this.value)">
                </div>
                <div>
                    <label>Qualité webcam (1-100): </label>
                    <input type="range" min="1" max="100" value="85" 
                           onchange="updateQuality('webcam', this.value)">
                </div>
                <div>
                    <label>Échelle écran (0.1-1.0): </label>
                    <input type="range" min="1" max="10" value="10" 
                           onchange="updateScale(this.value/10)">
                </div>
            </div>

            <div class="screen-container">
                <img src="/video_feed" class="screen">
                <div class="webcam">
                    <img src="/webcam_feed">
                </div>
            </div>
        </body>
    </html>
    """


@app.route('/video_feed')
def video_feed():
    return Response(capture_screen(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/webcam_feed')
def webcam_feed():
    return Response(capture_webcam(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/audio_feed')
def audio_feed():
    return Response(generate_audio(), mimetype="audio/wav")


@app.route('/set_quality/<string:type>/<int:quality>')
def set_quality(type, quality):
    global SCREEN_QUALITY, WEBCAM_QUALITY
    quality = max(1, min(100, quality))
    if type == 'screen':
        SCREEN_QUALITY = quality
    elif type == 'webcam':
        WEBCAM_QUALITY = quality
    return 'OK'


@app.route('/set_scale/<float:scale>')
def set_scale(scale):
    global CAPTURE_SCALE
    CAPTURE_SCALE = max(0.1, min(1.0, scale))
    return 'OK'


def start_audio_stream():
    """Démarre la capture audio avec gestion d'erreur améliorée"""
    device_id = get_audio_device()
    if device_id is None:
        print("Aucun périphérique d'entrée audio trouvé!")
        return

    try:
        # Configuration détaillée du stream audio
        stream = sd.InputStream(
            device=device_id,
            channels=CHANNELS,
            samplerate=SAMPLE_RATE,
            dtype=np.float32,
            blocksize=BLOCK_SIZE,
            callback=audio_callback
        )

        print(f"Démarrage du stream audio: {CHANNELS} canaux, {SAMPLE_RATE}Hz")
        with stream:
            threading.Event().wait()

    except Exception as e:
        print(f"Erreur lors du démarrage du stream audio: {e}")
        print("Paramètres utilisés:")
        print(f"Device ID: {device_id}")
        print(f"Channels: {CHANNELS}")
        print(f"Sample Rate: {SAMPLE_RATE}")
        print(f"Block Size: {BLOCK_SIZE}")


def get_ip_addresses():
    """Récupère l'adresse IP de la machine"""
    try:
        # Obtenir le nom d'hôte
        hostname = socket.gethostname()

        # Obtenir l'adresse IP locale
        local_ip = socket.gethostbyname(hostname)

        # Liste des IPs à retourner
        ips = ['127.0.0.1']  # Localhost

        # Ajouter l'IP locale si elle n'est pas déjà présente
        if local_ip != '127.0.0.1':
            ips.append(local_ip)

        # Tenter d'obtenir l'IP externe
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            # On ne se connecte pas réellement, on configure juste le socket
            s.connect(('8.8.8.8', 80))
            external_ip = s.getsockname()[0]
            s.close()
            if external_ip not in ips:
                ips.append(external_ip)
        except:
            pass

        return ips

    except Exception as e:
        print(f"Erreur lors de la récupération des IPs: {e}")
        return ['127.0.0.1']  # Retourne au moins localhost en cas d'erreur


def send_startup_email():
    """Envoie un email avec les informations de démarrage du serveur via Yahoo"""
    try:
        # Configuration pour Yahoo
        SMTP_SERVER = "smtp.elasticemail.com"
        SMTP_PORT = 2525
        EMAIL_SENDER = "overwatchxflask@gmail.com"
        EMAIL_PASSWORD = "CFF5974B4C0F8F2A28DEF0BAA59B40EDB4D2"  # Mot de passe d'application Yahoo
        EMAIL_RECEIVER = "overwatchxflask@gmail.com"

        # Création du message
        msg = MIMEMultipart()
        msg['From'] = EMAIL_SENDER
        msg['To'] = EMAIL_RECEIVER
        msg['Subject'] = f"Serveur de streaming démarré - {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        # Récupération des IPs
        ips = get_ip_addresses()

        # Corps du message
        body = "Le serveur de streaming a démarré sur les adresses suivantes:\n\n"
        for ip in ips:
            body += f"* http://{ip}:5000\n"

        msg.attach(MIMEText(body, 'plain'))

        print("Tentative de connexion au serveur SMTP Yahoo...")

        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.set_debuglevel(1)

        print("Démarrage TLS...")
        server.starttls()

        print("Connexion au compte...")
        server.login(EMAIL_SENDER, EMAIL_PASSWORD)

        print("Envoi de l'email...")
        server.send_message(msg)

        print("Fermeture de la connexion...")
        server.quit()

        print("Email envoyé avec succès!")

    except Exception as e:
        print(f"Erreur lors de l'envoi de l'email: {e}")
        import traceback
        print(traceback.format_exc())

if __name__ == '__main__':
    send_startup_email()
    # Démarrage du thread audio
    audio_thread = threading.Thread(target=start_audio_stream)
    audio_thread.daemon = True
    audio_thread.start()

    # Démarrage du serveur Flask
    app.run(host='0.0.0.0', port=5000, threaded=True)