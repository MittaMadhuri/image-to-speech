from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import os
import cv2
import easyocr
import matplotlib.pyplot as plt
from datetime import datetime
from gtts import gTTS
from googletrans import Translator

# Initialize Flask app
app = Flask(__name__)
app.secret_key = "your_secret_key"
app.config['UPLOAD_FOLDER'] = 'uploads/'
app.config['OUTPUT_FOLDER'] = 'output/'

# Allowed file types
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Ensure folders exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)

# In-memory user database
users_db = {}

# Initialize global OCR reader and translator
reader = easyocr.Reader(['en'])
translator = Translator()

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/output/<filename>')
def output_file(filename):
    return send_from_directory(app.config['OUTPUT_FOLDER'], filename)

def extract_text_from_image(image_path):
    result = reader.readtext(image_path)
    extracted_text = "\n".join([text for _, text, _ in result])
    return extracted_text, result

def overlay_ocr_text(img_path, save_name):
    img = cv2.imread(img_path)
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    result = reader.readtext(img_path)

    for bbox, text, prob in result:
        if prob >= 0.2:
            top_left = tuple(map(int, bbox[0]))
            bottom_right = tuple(map(int, bbox[2]))
            cv2.rectangle(img, top_left, bottom_right, (255, 0, 0), 5)
            cv2.putText(img, text, (top_left[0], top_left[1] - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 0, 0), 3)

    output_path = os.path.join(app.config['OUTPUT_FOLDER'], f'{save_name}_overlay.jpg')
    plt.imsave(output_path, img)
    return output_path

def text_to_speech_multilingual(text, translations, save_name):
    audio_files = {}
    languages = {
        'en': 'English', 'ta': 'Tamil', 'kn': 'Kannada',
        'hi': 'Hindi', 'te': 'Telugu', 'ml': 'Malayalam'
    }
    for lang_code, _ in languages.items():
        try:
            tts_text = text if lang_code == 'en' else translations.get(lang_code, "Translation unavailable")
            tts = gTTS(text=tts_text, lang=lang_code)
            audio_path = os.path.join(app.config['OUTPUT_FOLDER'], f'{save_name}_{lang_code}.mp3')
            tts.save(audio_path)
            audio_files[lang_code] = audio_path
        except Exception as e:
            audio_files[lang_code] = None
            print(f"TTS failed for {lang_code}: {e}")
    return audio_files

def translate_text(text, target_languages):
    translations = {}
    for lang in target_languages:
        try:
            translated = translator.translate(text, dest=lang)
            translations[lang] = translated.text
        except Exception as e:
            translations[lang] = "Translation failed"
            print(f"Translation failed for {lang}: {e}")
    return translations

@app.route('/')
def index():
    return redirect(url_for('login')) if 'username' not in session else redirect(url_for('home'))

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        password = generate_password_hash(request.form['password'])
        if username in users_db:
            flash("Username already exists!")
            return redirect(url_for('signup'))
        users_db[username] = password
        flash("Signup successful! Please log in.")
        return redirect(url_for('login'))
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        hashed_password = users_db.get(username)
        if hashed_password and check_password_hash(hashed_password, password):
            session['username'] = username
            return redirect(url_for('home'))
        flash("Invalid username or password!")
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

@app.route('/home', methods=['GET', 'POST'])
def home():
    if 'username' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        file = request.files.get('file')
        if not file or file.filename == '':
            flash("No file selected!")
            return redirect(url_for('home'))
        if not allowed_file(file.filename):
            flash("Invalid file type!")
            return redirect(url_for('home'))

        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        extracted_text, _ = extract_text_from_image(filepath)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        output_image_path = overlay_ocr_text(filepath, f'processed_{timestamp}')

        target_languages = ['ta', 'kn', 'hi', 'te', 'ml']
        translations = translate_text(extracted_text, target_languages)
        audio_files = text_to_speech_multilingual(extracted_text, translations, f'audio_{timestamp}')

        audio_urls = {
            lang: url_for('output_file', filename=os.path.basename(path))
            for lang, path in audio_files.items() if path
        }

        return render_template('result.html',
                               text=extracted_text,
                               original_image=url_for('uploaded_file', filename=filename),
                               processed_image=url_for('output_file', filename=os.path.basename(output_image_path)),
                               audio_urls=audio_urls,
                               translations=translations)

    return render_template('home.html')

if __name__ == '__main__':
    app.run(debug=True)
